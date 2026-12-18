"""Bot ile konuşmayı başlatan kullanıcının/grubun Telegram chat_id değerini bulur."""

from pathlib import Path

import requests
from dotenv import load_dotenv
import os


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

if not token or "BURAYA_" in token:
    raise SystemExit("Önce .env dosyasına TELEGRAM_BOT_TOKEN değerini yazın.")

response = requests.get(
    f"https://api.telegram.org/bot{token}/getUpdates",
    timeout=20,
)
if response.status_code != 200:
    raise SystemExit("Telegram isteği başarısız. Bot tokenını ve internet bağlantısını kontrol edin.")

payload = response.json()
if not payload.get("ok"):
    raise SystemExit("Telegram botu yanıt vermedi. Tokenı BotFather üzerinden kontrol edin.")

chats = {}
for update in payload.get("result", []):
    message = update.get("message") or update.get("channel_post") or update.get("my_chat_member")
    if message:
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        if chat_id is not None:
            chats[chat_id] = chat.get("title") or chat.get("username") or chat.get("first_name") or "Sohbet"

if not chats:
    raise SystemExit(
        "Sohbet bulunamadı. Telegram'da botu açıp /start gönderin, sonra bu komutu tekrar çalıştırın."
    )

print("Bulunan sohbetler:")
for chat_id, name in chats.items():
    print(f"  Ad: {name} | TELEGRAM_CHAT_ID={chat_id}")
print("İstediğiniz chat_id değerini .env dosyasındaki TELEGRAM_CHAT_ID alanına kopyalayın.")
