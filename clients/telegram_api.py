import requests


def telegram_request(token, method, payload):
    url = f"https://api.telegram.org/bot{token}/{method}"

    try:
        response = requests.post(url, json=payload, timeout=20)
        data = response.json()
    except (requests.RequestException, ValueError):
        raise SystemExit("Telegram connection failed.") from None

    if not data.get("ok"):
        raise SystemExit(
            f"Telegram API error: {data.get('error_code')}"
        )

    return data["result"]
