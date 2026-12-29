"""Persian vacancy cards with verified facts and one application section."""
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from collectors.listing_links import listing_link

CARDS = json.loads(Path(__file__).with_name("vacancies.json").read_text(encoding="utf-8"))
HTML_OPTIONS = {"parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}


def reviewed(url):
    key, _, _ = listing_link(url)
    card = CARDS.get(key)
    if not card or not all(card.get(k) for k in ("title", "company")):
        return None
    if not (card.get("location") or card.get("work")):
        return None
    if not any(card.get(k) for k in ("skills", "duties", "experience")):
        return None
    return card


def anchor(url, label):
    return f'<a href="{escape(url)}">{escape(label)}</a>'


def application_lines(card, url, label, apply=None):
    lines = [""]
    if card.get("deadline"):
        lines.append("⏳ مهلت ارسال رزومه: " + escape(card["deadline"]))
    if card.get("contact"):
        lines.append("📨 " + escape(card["contact"]))
        if card.get("subject"):
            lines.append("موضوع ایمیل: <code>" + escape(card["subject"]) + "</code>")
        if card.get("phone"):
            phone = card["phone"]
            if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
                raise ValueError("Invalid business contact")
            lines.append(f'<code>{phone}</code>  ·  ' + anchor("https://wa.me/" + phone[1:], "واتس‌اپ"))
        lines.append(anchor(url, "آگهی در " + label))
    else:
        lines.append("📨 " + anchor(apply or url, "ارسال رزومه" + (" در " + label if label and not apply else "")))
        if apply and url and url != apply:
            lines.append(anchor(url, "آگهی اصلی"))
    return lines


def render(card, url, label, apply=None, *, action_first=False, show_transparency=False):
    lines = [f"🎯 <b>{escape(card['title'])}</b>", "🏢 " + escape(card["company"])]
    where = " · ".join(filter(None, (card.get("location"), card.get("work"))))
    if where:
        lines.append("📍 " + escape(where))
    for field, prefix in (("salary", "💰 حقوق"), ("experience", "💼 سابقه و سطح")):
        if card.get(field):
            lines.append(f"{prefix}: {escape(card[field])}")
    if show_transparency:
        from collectors.editorial_quality import transparency
        score = transparency(card)["score"]
        value = f"{score:g}".translate(str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))
        lines.extend(["", f"📊 شفافیت اطلاعات آگهی (آزمایشی): <b>{value} از ۱۰۰</b>",
                      "این امتیاز فقط کامل‌بودن اطلاعات اعلام‌شده است، نه کیفیت کارفرما یا مناسب‌بودن شغل."])
    if action_first:
        lines.extend(application_lines(card, url, label, apply))
    for field, heading in (("skills", "🧰 مهارت‌ها و شرایط"), ("duties", "📝 مسئولیت‌ها")):
        if card.get(field):
            lines.extend(["", f"<b>{heading}</b>"])
            lines.extend("• " + escape(item) for item in card[field])
    if card.get("benefits"):
        lines.extend(["", "<b>مزایا</b>", escape(card["benefits"])])
    if not action_first:
        lines.extend(application_lines(card, url, label, apply))
    if card.get("tags"):
        lines.extend(["", "  ".join("#" + escape(t) for t in card["tags"])])
    return "\n".join(lines)


def public_message(job):
    _, title, company, city, deadline, source, apply, origin = job[:8]
    if source == "curated-link":
        card = job[8] if len(job) == 9 else reviewed(origin)
        if not card:
            raise ValueError("Vacancy details require editorial review")
        return render(card, origin, listing_link(origin)[2], action_first=len(job) == 9,
                      show_transparency=len(job) == 9)
    card = dict(title=title, company=company, location=city, deadline=deadline + " (میلادی)")
    return render(card, origin, urlsplit(origin).hostname if origin else "", apply)
