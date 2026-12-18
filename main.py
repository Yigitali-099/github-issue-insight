"""GitHub issue verilerini analiz edip Gemini ve Telegram ile raporlayan uygulama."""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests
from dotenv import load_dotenv
from google import genai


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output"
GITHUB_API = "https://api.github.com"
TIMEOUT = 30


def setup_logging() -> None:
    """Çalışma adımlarını terminalde ve log dosyasında gösterir."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    OUTPUT_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(OUTPUT_DIR / "run.log", encoding="utf-8"),
        ],
    )


def read_settings() -> dict[str, str | int]:
    """.env ayarlarını yükler ve temel değerleri doğrular."""
    load_dotenv(ROOT / ".env")
    owner = os.getenv("GITHUB_OWNER", "python").strip()
    repo = os.getenv("GITHUB_REPO", "cpython").strip()
    count = int(os.getenv("ISSUE_COUNT", "30"))
    if not owner or not repo:
        raise ValueError("GITHUB_OWNER ve GITHUB_REPO boş olamaz.")
    if not 1 <= count <= 100:
        raise ValueError("ISSUE_COUNT 1 ile 100 arasında olmalı.")
    return {
        "owner": owner,
        "repo": repo,
        "count": count,
        "gemini_api_key": os.getenv("GEMINI_API_KEY", "").strip(),
        "gemini_model": os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip(),
        "telegram_bot_token": os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        "telegram_chat_id": os.getenv("TELEGRAM_CHAT_ID", "").strip(),
    }


def fetch_issues(owner: str, repo: str, count: int) -> list[dict]:
    """GitHub REST API'den açık issue'ları canlı olarak çeker.

    GitHub issue uç noktası pull request kayıtlarını da içerebildiği için
    yanıtta pull_request alanı bulunan kayıtlar analiz dışında tutulur.
    """
    url = f"{GITHUB_API}/repos/{owner}/{repo}/issues"
    # Büyük sayfalar, ilk kayıtlarda çok sayıda PR olduğunda da istenen sayıda
    # gerçek issue toplayabilmemizi sağlar. Gerekirse sonraki sayfalara geçilir.
    page = 1
    page_size = 100
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "github-issue-insight-student-project"}
    logging.info("GitHub API'den %s/%s deposunun açık kayıtları çekiliyor...", owner, repo)
    records: list[dict] = []
    while len(records) < count:
        params = {
            "state": "open", "per_page": page_size, "page": page,
            "sort": "created", "direction": "desc",
        }
        response = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
        if response.status_code == 404:
            raise RuntimeError(f"{owner}/{repo} deposu bulunamadı veya herkese açık değil.")
        if response.status_code == 403:
            raise RuntimeError("GitHub API sınırına ulaşıldı. Bir süre bekleyip tekrar deneyin.")
        response.raise_for_status()
        batch = response.json()
        records.extend(item for item in batch if "pull_request" not in item)
        if len(batch) < page_size:
            break
        page += 1
    records = records[:count]
    if not records:
        raise RuntimeError("Bu depoda analiz edilecek açık issue bulunamadı.")
    logging.info("%d açık issue alındı (çekme istekleri hariç).", len(records))
    return records


def make_dataframe(records: list[dict]) -> pd.DataFrame:
    """Ham JSON kayıtlarını temizleyip Pandas DataFrame'e dönüştürür."""
    rows = []
    for item in records:
        labels = [label.get("name", "") for label in item.get("labels", []) if label.get("name")]
        rows.append(
            {
                "number": item.get("number"),
                "title": item.get("title", "").replace("\n", " ").strip(),
                "body": (item.get("body") or "").replace("\r", " ").replace("\n", " ").strip()[:1200],
                "labels": ", ".join(labels) if labels else "Etiketsiz",
                "created_at": item.get("created_at"),
                "updated_at": item.get("updated_at"),
                "user": (item.get("user") or {}).get("login", "Bilinmiyor"),
                "url": item.get("html_url", ""),
                "comment_count": item.get("comments", 0),
            }
        )
    df = pd.DataFrame(rows)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True, errors="coerce")
    df["updated_at"] = pd.to_datetime(df["updated_at"], utc=True, errors="coerce")
    df = df.dropna(subset=["number", "title"]).drop_duplicates(subset="number")
    return df


def save_chart(df: pd.DataFrame, owner: str, repo: str) -> Path:
    """Issue etiket dağılımını filigranlı PNG grafik olarak kaydeder."""
    label_counts = (
        df.assign(label=df["labels"].str.split(", "))
        .explode("label")["label"]
        .value_counts()
        .head(10)
        .sort_values()
    )
    fig, ax = plt.subplots(figsize=(10, 6), constrained_layout=True)
    label_counts.plot(kind="barh", ax=ax, color="#3973ac")
    ax.set_title(f"{owner}/{repo} — Açık Issue Etiket Dağılımı", fontsize=15, pad=14)
    ax.set_xlabel("Issue sayısı")
    ax.set_ylabel("Etiket")
    ax.grid(axis="x", linestyle="--", alpha=0.3)
    ax.text(
        0.99, 0.015, "GitHub Issue Insight | Python & Pandas",
        transform=ax.transAxes, ha="right", va="bottom", fontsize=8,
        color="#555555", alpha=0.8,
    )
    path = OUTPUT_DIR / "issue_labels.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    logging.info("Grafik kaydedildi: %s", path)
    return path


def make_prompt(df: pd.DataFrame, owner: str, repo: str) -> str:
    """LLM'e sınırlı ve kaynak veriye dayalı analiz istemi hazırlar."""
    rows = df[["number", "title", "body", "labels", "comment_count"]].to_dict("records")
    # Prompt içeriğini sınırlı tutarak modele yalnızca özet için gereken alanlar gönderilir.
    issue_text = "\n".join(
        f"#{row['number']} | {row['title']} | Etiket: {row['labels']} | Yorum: {row['comment_count']}\n"
        f"Açıklama: {row['body'][:500]}"
        for row in rows
    )
    return f"""Sen yazılım ekiplerine yardımcı olan dikkatli bir proje analistisin.
{owner}/{repo} deposundan GitHub API ile çekilen açık issue kayıtlarını analiz et.
Yalnızca verilen kayıtlara dayan; veri yetmiyorsa bunu açıkça belirt, kesin olmayan çıkarımı gerçek gibi sunma.
Türkçe, kısa ve anlaşılır bir günlük geliştirici raporu hazırla:
1. En sık görülen konu veya sorun alanları (en fazla 3 madde)
2. Etiket dağılımından çıkan kısa gözlem
3. Ekibin inceleyebileceği 2 somut takip önerisi
4. Bu küçük örneklemin sınırlılığına dair bir cümle

İncelenen kayıtlar ({len(rows)} adet):
{issue_text}
"""


def analyze_with_gemini(prompt: str, api_key: str, model: str) -> str:
    """Gemini API ile issue başlıklarını ve etiketlerini analiz eder."""
    if not api_key or "BURAYA_" in api_key:
        raise ValueError("GEMINI_API_KEY eksik. README'deki .env kurulumunu tamamlayın.")
    logging.info("Gemini ile issue analizi yapılıyor...")
    client = genai.Client(api_key=api_key)
    try:
        result = client.interactions.create(model=model, input=prompt)
        report = (result.output_text or "").strip()
    finally:
        client.close()
    if not report:
        raise RuntimeError("Gemini boş bir analiz yanıtı verdi.")
    return report


def send_telegram(report: str, chart_path: Path, token: str, chat_id: str, owner: str, repo: str) -> None:
    """Analiz metnini ve grafiği Telegram botuyla gönderir."""
    if not token or not chat_id:
        raise ValueError("TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_ID eksik.")
    base_url = f"https://api.telegram.org/bot{token}"
    heading = f"📊 Günlük Geliştirici Raporu\nDepo: {owner}/{repo}\n\n"
    # Telegram metin mesajı boyut sınırına yaklaşmamak için yanıtı güvenli uzunlukta böler.
    message = heading + report
    chunks = [message[i : i + 3900] for i in range(0, len(message), 3900)]
    for chunk in chunks:
        response = requests.post(
            f"{base_url}/sendMessage",
            json={"chat_id": chat_id, "text": chunk, "disable_web_page_preview": True},
            timeout=TIMEOUT,
        )
        if response.status_code >= 400:
            # Bot tokenı URL'nin parçasıdır; HTTP hata metni URL'yi gösterebilir.
            raise RuntimeError(f"Telegram mesaj gönderiminde HTTP {response.status_code} hatası.")
        if not response.json().get("ok"):
            raise RuntimeError(f"Telegram mesajı gönderilemedi: {response.text}")
    with chart_path.open("rb") as image_file:
        response = requests.post(
            f"{base_url}/sendPhoto",
            data={"chat_id": chat_id, "caption": f"{owner}/{repo} açık issue etiket grafiği"},
            files={"photo": (chart_path.name, image_file, "image/png")},
            timeout=TIMEOUT,
        )
    if response.status_code >= 400:
        raise RuntimeError(f"Telegram grafik gönderiminde HTTP {response.status_code} hatası.")
    if not response.json().get("ok"):
        raise RuntimeError(f"Telegram grafiği gönderilemedi: {response.text}")
    logging.info("Analiz ve grafik Telegram'a gönderildi.")


def main() -> int:
    """Tam veri hattını sırasıyla çalıştırır."""
    setup_logging()
    try:
        settings = read_settings()
        owner, repo = str(settings["owner"]), str(settings["repo"])
        records = fetch_issues(owner, repo, int(settings["count"]))
        df = make_dataframe(records)
        if df.empty:
            raise RuntimeError("Temizleme sonrasında analiz edilecek kayıt kalmadı.")

        csv_path = OUTPUT_DIR / "issues.csv"
        df.to_csv(csv_path, index=False, encoding="utf-8-sig")
        logging.info("Temizlenmiş veri CSV olarak kaydedildi: %s", csv_path)
        chart_path = save_chart(df, owner, repo)

        prompt = make_prompt(df, owner, repo)
        report = analyze_with_gemini(prompt, str(settings["gemini_api_key"]), str(settings["gemini_model"]))
        (OUTPUT_DIR / "analysis.txt").write_text(report, encoding="utf-8")
        logging.info("Gemini analizi hazır.\n%s", report)

        send_telegram(
            report, chart_path, str(settings["telegram_bot_token"]),
            str(settings["telegram_chat_id"]), owner, repo,
        )
        (OUTPUT_DIR / "last_run.txt").write_text(
            f"Çalıştırma zamanı (UTC): {datetime.now(timezone.utc).isoformat()}\n"
            f"Depo: {owner}/{repo}\nAnaliz edilen issue: {len(df)}\n",
            encoding="utf-8",
        )
        logging.info("Pipeline başarıyla tamamlandı.")
        return 0
    except (requests.RequestException, ValueError, RuntimeError, KeyError) as exc:
        logging.exception("Pipeline tamamlanamadı: %s", exc)
        return 1
    except Exception as exc:
        # Google SDK gibi dış servis istemcilerinin farklı hata türlerini loglayıp
        # kullanıcıya kontrolsüz bir traceback yerine hata koduyla çıkış verir.
        logging.exception("Harici servis hatası: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
