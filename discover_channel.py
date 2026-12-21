import os
import requests

token = os.getenv("TELEGRAM_BOT_TOKEN")

if not token:
    raise SystemExit("Bot token is missing.")

url = f"https://api.telegram.org/bot{token}/getUpdates"

try:
    response = requests.post(
        url,
        json={"allowed_updates": ["channel_post"]},
        timeout=20
    )
    data = response.json()

except (requests.RequestException, ValueError):
    raise SystemExit("Telegram connection failed.") from None

if not data.get("ok"):
    raise SystemExit(
        f"Telegram API error: {data.get('error_code')}"
    )

print("Updates received:", len(data["result"]))
for update in data["result"]:
    if "channel_post" in update:
        chat = update["channel_post"]["chat"]

        print("Channel:", chat["title"])
        print("Chat ID:", chat["id"])