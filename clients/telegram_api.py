"""One Telegram request with bounded, redacted failure diagnostics."""

import json

import requests


_METHODS = frozenset({
    "getMe", "getChat", "getChatMember", "getWebhookInfo", "getUpdates",
    "sendMessage", "editMessageText",
})
_MAX_RETRY_AFTER_SECONDS = 86_400


def _numeric_status(value):
    # Reject bools, strings and arbitrary objects before formatting a field.
    return value if type(value) is int and 100 <= value <= 599 else None


def _report_failure(method, failure, *, http_status=None, api_code=None,
                    retry_after=None):
    operation = method if type(method) is str and method in _METHODS else "other"
    report = {
        "event": "telegram_api_failure",
        "operation": operation,
        "failure": failure,
    }
    if _numeric_status(http_status) is not None:
        report["http_status"] = http_status
    if _numeric_status(api_code) is not None:
        report["api_error_code"] = api_code
        if (api_code == 429 and type(retry_after) is int
                and 0 <= retry_after <= _MAX_RETRY_AFTER_SECONDS):
            report["retry_after_seconds"] = retry_after
    if operation in ("sendMessage", "editMessageText"):
        # Never treat a server hint as proof of the external delivery outcome.
        report["delivery_review_required"] = True
    print(json.dumps(report, separators=(",", ":")), flush=True)


def telegram_request(token, method, payload):
    url = f"https://api.telegram.org/bot{token}/{method}"
    try:
        response = requests.post(url, json=payload, timeout=20)
    except requests.RequestException:
        _report_failure(method, "request_failed")
        raise SystemExit("Telegram connection failed.") from None

    http_status = getattr(response, "status_code", None)
    try:
        data = response.json()
    except (requests.RequestException, ValueError):
        _report_failure(method, "invalid_json", http_status=http_status)
        raise SystemExit("Telegram connection failed.") from None

    if not isinstance(data, dict) or type(data.get("ok")) is not bool:
        _report_failure(method, "invalid_response", http_status=http_status)
        raise SystemExit("Telegram connection failed.") from None

    if not data["ok"]:
        code = _numeric_status(data.get("error_code"))
        params = data.get("parameters")
        retry_after = params.get("retry_after") if isinstance(params, dict) else None
        _report_failure(method, "rate_limited" if code == 429 else "api_rejected",
                        http_status=http_status, api_code=code,
                        retry_after=retry_after)
        # Preserve numeric API exception messages used by the preflight parser;
        # never interpolate an untrusted code or response description.
        if code is not None:
            raise SystemExit(f"Telegram API error: {code}") from None
        raise SystemExit("Telegram API error: None") from None

    if "result" not in data:
        _report_failure(method, "invalid_response", http_status=http_status)
        raise SystemExit("Telegram connection failed.") from None

    return data["result"]
