"""Generate an offline Persian RTL preview from the public card renderer.

No database, credentials, Bot API, link navigation, or publication decisions.
The default preview contains synthetic examples only.
"""
import argparse
from html import escape
from html.parser import HTMLParser
from pathlib import Path

from collectors.editorial_quality import EditorialRecord, load_items, utc_today
from publishers.cards import public_message, render


LIMIT = 4000  # Existing production guard; counts raw HTML UTF-16 code units.
MAX_BATCH_BYTES = 512_000
STATUS = {
    "current_review": "تاریخ بررسی امروز است؛ تأیید انتشار جداگانه لازم است",
    "stale_verification": "تاریخ بررسی قدیمی است؛ نیاز به بررسی دوباره",
    "future_verification": "تاریخ بررسی نامعتبر است؛ آینده",
    "expired": "اعتبار ثبت‌شده پایان یافته است",
    "synthetic": "نمونه ساختگی؛ قابل انتشار نیست",
}


class PreviewMarkup(HTMLParser):
    """Retain supported formatting but make every renderer link inert."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.stack = []
        self.routes = []

    def handle_starttag(self, tag, attrs):
        if tag in ("b", "code") and not attrs:
            mapped = tag
            self.parts.append(f"<{tag}>")
        elif tag == "a" and len(attrs) == 1 and attrs[0][0] == "href":
            # Never include href, external resource attributes, or executable markup.
            self.routes.append(attrs[0][1] or "")
            mapped = "span"
            self.parts.append('<span class="message-link">')
        else:
            raise ValueError("Unsupported renderer markup")
        self.stack.append((tag, mapped))

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            raise ValueError("Malformed renderer markup")
        _, mapped = self.stack.pop()
        self.parts.append(f"</{mapped}>")

    def handle_data(self, text):
        self.parts.append(escape(text))

    def handle_startendtag(self, tag, attrs):
        raise ValueError("Unsupported renderer markup")

    def handle_comment(self, data):
        raise ValueError("Unsupported renderer markup")

    def handle_decl(self, decl):
        raise ValueError("Unsupported renderer markup")

    def close(self):
        super().close()
        if self.stack:
            raise ValueError("Malformed renderer markup")


def preview_message(message):
    parser = PreviewMarkup()
    parser.feed(message)
    parser.close()
    return "".join(parser.parts), parser.routes


def demo_entries():
    base = {
        "title": "کارشناس تحلیل داده | نمونه ساختگی",
        "company": "شرکت خیالی برای تست",
        "location": "تهران",
        "work": "تمام‌وقت، حضوری",
        "salary": "اعلام نشده",
        "experience": "۲ سال",
        "skills": ["SQL و Power BI", "توانایی تحلیل داده‌های عملیاتی"],
        "duties": ["تهیه گزارش دوره‌ای", "بررسی مغایرت داده‌ها"],
        "tags": ["تحلیل_داده", "تهران"],
    }
    sparse = {
        "title": "کارآموز توسعه نرم‌افزار | نمونه ساختگی",
        "company": "تیم خیالی برای تست",
        "work": "کارآموزی؛ مدل حضور اعلام نشده",
        "skills": ["آشنایی با Python"],
        "contact": "مسیر درخواست در این نمونه ساختگی صرفاً برای بررسی چیدمان آمده است.",
        "tags": ["کارآموزی"],
    }
    return [
        (render(card, "https://example.invalid/preview", "منبع فرضی",
                action_first=True, show_transparency=True), "synthetic",
         "contact" in card)
        for card in (base, sparse)
    ]


def batch_entries(path):
    if path.stat().st_size > MAX_BATCH_BYTES:
        raise ValueError("Preview input too large")
    seen = set()
    entries = []
    today = utc_today()
    for item in load_items(path):
        record = EditorialRecord.from_item(item)
        if record.source_key in seen:
            raise ValueError("Duplicate preview record")
        seen.add(record.source_key)
        card = record.card
        row = (0, card["title"], card["company"], card.get("location"),
               record.verified.isoformat(), "curated-link", None, record.url, card)
        entries.append((public_message(row), record.effective_status(today), "contact" in card))
    return entries


def card_panel(message, status, has_contact, number):
    body, routes = preview_message(message)
    units = len(message.encode("utf-16-le")) // 2
    length_style = "over-limit" if units > LIMIT else ""
    length_label = ("از سقف فعلی متن بیشتر است؛ نیاز به کوتاه‌سازی" if units > LIMIT
                    else "در سقف فعلی متن")
    route_html = "".join(f'<li dir="ltr"><code>{escape(url)}</code></li>' for url in routes)
    route_html = f'<ul class="routes">{route_html}</ul>' if routes else "<p>لینکی در متن نیست.</p>"
    proposal = ("این آگهی دستور درخواست جداگانه دارد. دستور را حفظ کنید؛ دکمه ارسال رزومه بدون "
                "مسیر مستقیم تأییدشده مناسب نیست." if has_contact else
                "پیشنهاد طراحی: در صورت تأیید مسیر درخواست، دکمه پایین کارت را جایگزین "
                "فراخوان اصلی در متن کنید. این پیش‌نمایش دکمه را فعال نمی‌کند.")
    proposed_button = ("" if has_contact else
                       '<button type="button" disabled>مشاهده آگهی و اقدام</button>')
    return f"""
    <article class="card" aria-labelledby="job-{number}">
      <header class="card-head">
        <h2 id="job-{number}">آگهی {number}</h2>
        <p class="review-state">{escape(STATUS[status])}</p>
        <p class="length {length_style}"><bdi>{units} / {LIMIT}</bdi> · {length_label}</p>
      </header>
      <section class="message" aria-label="متن تولیدشده برای انتشار">{body}</section>
      <details>
        <summary>مقصد لینک‌ها و بررسی فراخوان درخواست</summary>
        <p>لینک‌ها غیرفعال هستند؛ برای بررسی، مقصدها را با منبع اصلی تطبیق دهید.</p>
        {route_html}
        <p class="proposal">{proposal}</p>
        {proposed_button}
      </details>
    </article>"""


PAGE_HEAD = """<!doctype html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
  <title>پیش‌نمایش آگهی · Iran Job Aggregator</title>
  <style>
    :root {
      color-scheme: light;
      --background: #f0f3f5;
      --surface: #fff;
      --ink: #1b2b35;
      --muted: #465a67;
      --border: #d7e0e5;
      --accent: #006c64;
      --accent-soft: #e7f2ef;
      --warning: #8b3c23;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--background);
      color: var(--ink);
      font-family: Tahoma, Arial, sans-serif;
      font-size: 15px;
      line-height: 1.8;
    }
    main { max-width: 1152px; margin: auto; padding: 28px 20px 60px; }
    .masthead { border-block-start: 4px solid var(--accent); padding-block-start: 16px; }
    .masthead h1 { margin: 0 0 8px; font-size: clamp(24px, 4vw, 36px); }
    .notice { margin: 0; max-width: 75ch; color: var(--muted); line-height: 1.9; }
    .notice + .notice { margin-block-start: 5px; }
    .grid {
      margin-block-start: 24px;
      display: grid;
      gap: 20px;
      grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr));
      align-items: start;
    }
    .card {
      min-width: 0;
      border: 1px solid var(--border);
      border-radius: 16px;
      background: var(--surface);
      box-shadow: 0 12px 30px #233a4a0b;
      overflow: hidden;
    }
    .card-head { padding: 16px 20px; background: var(--accent-soft); }
    .card-head h2 { margin: 0; font-size: 16px; }
    .review-state { font-size: 13px; font-weight: bold; margin: 3px 0; }
    .length { color: var(--muted); font-size: 12px; margin: 0; }
    .over-limit { color: var(--warning); font-weight: bold; }
    .message {
      margin: 0;
      padding: 20px;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
      unicode-bidi: plaintext;
      font-size: 15px;
      line-height: 1.9;
    }
    .message b:first-child { font-size: 17px; }
    code { font-family: ui-monospace, Consolas, monospace; overflow-wrap: anywhere; }
    .message-link { color: var(--accent); text-decoration: underline; font-weight: bold; }
    details { border-block-start: 1px solid var(--border); padding: 0 20px 16px; }
    summary { cursor: pointer; font-weight: bold; color: var(--accent); padding: 12px 0; min-height: 44px; }
    details p { font-size: 13px; margin: 6px 0; color: var(--muted); }
    .routes { padding-inline-start: 18px; font-size: 12px; margin: 10px 0; }
    .routes li { overflow-wrap: anywhere; text-align: left; }
    button {
      font: inherit; width: 100%; margin-top: 10px; min-height: 44px; border-radius: 9px;
      background: var(--accent-soft); border: 1px solid var(--accent); color: var(--accent);
      font-weight: bold;
    }
    button:disabled { cursor: not-allowed; }
    summary:focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; }
    @media (max-width: 480px) {
      main { padding: 16px 12px 32px; }
      .grid { gap: 14px; margin-block-start: 18px; }
      .card-head, .message { padding: 14px 16px; }
      details { padding-inline: 16px; }
    }
  </style>
</head>
<body>
<main>
<header class="masthead">
  <h1>پیش‌نمایش آگهی‌ها</h1>
  <p class="notice">نمایش آفلاین متن کارت‌ها برای بررسی قبل از انتشار. این صفحه رابط تلگرام را شبیه‌سازی نمی‌کند و هیچ پیامی ارسال نمی‌کند.</p>
  <p class="notice">تاریخ، طول متن و مسیر درخواست را بررسی کنید. نتیجه پیش‌نمایش به معنای تأیید اعتبار یا اجازه انتشار نیست.</p>
</header>
<section class="grid" aria-label="کارت‌های آگهی">
"""


def build_page(entries):
    panels = "".join(card_panel(*entry, number) for number, entry in enumerate(entries, 1))
    if not panels:
        panels = "<p>فایل ورودی آگهی ندارد.</p>"
    return PAGE_HEAD + panels + "</section></main></body></html>\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--batch", type=Path, help="Local batch JSON (omit for synthetic demo)")
    parser.add_argument("--output", required=True, type=Path,
                        help="New local HTML file, e.g. data/card-preview.html")
    args = parser.parse_args()
    try:
        # Validate before exclusive file creation; previews never overwrite a file.
        entries = batch_entries(args.batch) if args.batch else demo_entries()
        page = build_page(entries)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(page)
    except (OSError, ValueError, TypeError, KeyError):
        parser.exit(1, "Could not generate the local card preview. Check input and output paths.\n")
    print(f"Offline preview generated: {len(entries)} cards. No publication performed.")


if __name__ == "__main__":
    main()
