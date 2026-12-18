# GitHub Issue Insight

GitHub'daki herkese açık bir yazılım deposunun açık issue kayıtlarını canlı API çağrısıyla çeker; Pandas ile düzenler, etiket dağılımını filigranlı grafikle gösterir, Gemini ile Türkçe rapor üretir ve Telegram'a rapor ile grafiği gönderir.

## Veri akışı

```text
GitHub REST API → JSON → Pandas DataFrame → CSV + Matplotlib grafiği
                                      ↓
                                  Gemini API
                                      ↓
                         Telegram mesajı + grafik
```

## Gereksinimler

- Python 3.10 veya üzeri
- Google AI Studio Gemini API anahtarı
- Telegram bot tokenı ve hedef sohbet/kanal kimliği
- İnternet bağlantısı

## Kurulum (Windows PowerShell)

Proje klasöründe PowerShell açın:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

`.env` dosyasındaki `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` alanlarını kendi bilgilerinizle doldurun. Bu dosyayı GitHub'a yüklemeyin; `.gitignore` içinde tutulur. Anahtarları kimseyle paylaşmayın.

## Çalıştırma

```powershell
python main.py
```

İlk çalıştırmada `output` klasörüne canlı veriden üretilen `issues.csv`, `issue_labels.png`, `analysis.txt` ve `run.log` dosyaları yazılır. Analiz ve grafik ayarlanan Telegram sohbetine gönderilir.

## Depo seçimi

Varsayılan örnek `python/cpython` deposudur. Başka bir herkese açık depo için `.env` içindeki `GITHUB_OWNER` ve `GITHUB_REPO` değerlerini değiştirin. GitHub issue uç noktası pull request kayıtlarını da döndürebilir; uygulama bunları issue analizinden çıkarır.

## Telegram kurulumu

1. Telegram'da `@BotFather` üzerinden `/newbot` komutuyla bot oluşturun ve tokenı alın.
2. Botla özel sohbet başlatıp `/start` gönderin. Grup/kanal kullanacaksanız botu hedefe ekleyin ve gönderim yetkisi verin.
3. Proje klasöründe `python get_telegram_chat_id.py` komutunu çalıştırın. Bulunan `chat_id` değerini `.env` içine yazın. Tokenı rapora, ekran görüntüsüne veya GitHub'a koymayın.

## Çıktılar ve sistem sınırları

- Kaynak: GitHub REST API'den çalışma anında çekilen canlı JSON verisi.
- İşleme: Pandas ile kayıt temizleme, etiketleri ayırma ve sayma.
- Yapay zekâ: Gemini API; prompt'ta yalnızca API'den alınan issue alanları kullanılır.
- Bildirim: Telegram Bot API üzerinden metin ve PNG grafiği.
- GitHub kimlik doğrulaması olmadan API kullanım sınırları uygulanır. Hata olursa terminal ve `output/run.log` dosyası nedeni gösterir.
- LLM analizi issue örneklemine dayanır; küçük örneklem tüm deponun durumunu temsil etmeyebilir.

## Güvenlik

`.env` kişisel sırlar içerir ve `.gitignore` ile hariç tutulmuştur. Anahtarları GitHub'a commit etmeyin. Yanlışlıkla yayımlanan anahtarı ilgili servis üzerinden iptal edip yenisini oluşturun.

## Proje raporu

Rapor PDF olarak hazırlanırken kodun gerçek çalışmasına ait terminal ekran görüntüsü, Telegram bildirimi ve üretilen grafik eklenmelidir. Öğretmen yönergesindeki 10 sayfa ve 15–25 dakikalık anlatım videosu şartlarını teslimden önce ayrıca tamamlayın.
