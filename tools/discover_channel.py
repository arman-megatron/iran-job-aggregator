import os

from clients.telegram_api import telegram_request


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Bot token is missing.")

    updates = telegram_request(token, "getUpdates", {
        "allowed_updates": ["channel_post"]
    })

    print("Updates received:", len(updates))
    for update in updates:
        if "channel_post" in update:
            chat = update["channel_post"]["chat"]
            print("Channel:", chat["title"])
            print("Chat ID:", chat["id"])


if __name__ == "__main__":
    main()
