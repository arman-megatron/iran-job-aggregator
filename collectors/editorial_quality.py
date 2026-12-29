"""Offline v1 editorial contract, candidate matching, and transparency review.

No network, classifier, database writes, or publish authorization. The
verification date is a human review assertion; it cannot prove link liveness.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
import re
from pathlib import Path
import unicodedata

from collectors.listing_links import listing_link, parse_card
from storage.dedup import normalize_text

SCHEMA_VERSION = 1
METADATA = {"link", "verified", "valid_until"}
CARD_FIELDS = {"title", "company", "location", "work", "salary", "experience",
               "skills", "duties", "benefits", "deadline", "contact", "subject",
               "phone", "tags"}

_PLACEHOLDERS = {"-", "—", "n/a", "na", "unknown", "not specified", "not disclosed",
                 "negotiable", "tbd", "نامشخص", "اعلام نشده", "ذکر نشده", "توافقی",
                 "نامعلوم", "ندارد؟"}
_WORK_MODE = re.compile(r"حضوری|دورکاری|دور کار|هیبرید|ترکیبی|\b(remote|hybrid|on[- ]?site)\b")
_CONTRACT = re.compile(r"تمام[ -]?وقت|پاره[ -]?وقت|کارآموز|پروژه[ -]?ای|قراردادی|\b(full[- ]?time|part[- ]?time|internship|contract|freelance)\b")
_CURRENCY = re.compile(r"تومان|ریال|دلار|یورو|\b(irr|irt|usd|eur|rial|toman)\b|\$|€")


def utc_today():
    return datetime.now(timezone.utc).date()


def _normalized(value):
    # For review suggestions only. Do not change persisted fingerprints.
    return normalize_text(unicodedata.normalize("NFC", value).replace("\u200c", " ")
                          .replace("\u200f", "").replace("\u200e", ""))


def _known(value):
    if isinstance(value, list):
        return any(_known(item) for item in value)
    return isinstance(value, str) and bool(_normalized(value)) and _normalized(value) not in _PLACEHOLDERS


def _date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected YYYY-MM-DD date")
    return date.fromisoformat(value)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate editorial key")
        result[key] = value
    return result


def load_items(path: Path):
    items = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    if not isinstance(items, list) or len(items) > 10:
        raise ValueError("Invalid editorial batch size")
    return items


@dataclass(frozen=True)
class EditorialRecord:
    """Versioned view of existing batch data, without persisted-schema changes."""
    source_key: str
    url: str
    verified: date
    valid_until: date | None
    card: dict
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_item(cls, item):
        if (not isinstance(item, dict)
                or not {"link", "verified"} <= item.keys()
                or not item.keys() <= METADATA | CARD_FIELDS
                or not all(isinstance(value, str) and value.splitlines() == [value]
                           for value in item.values())):
            raise ValueError("Invalid editorial fields")
        key, url, _ = listing_link(item["link"])
        # Editorial sourcing agreement allows employer posts, not LinkedIn Jobs.
        # The generic intake parser retains its existing supported link formats.
        if key.startswith("linkedin:job:"):
            raise ValueError("Editorial LinkedIn records require a public employer post")
        verified = _date(item["verified"])
        until = _date(item["valid_until"]) if "valid_until" in item else None
        if until is not None and until < verified:
            raise ValueError("Invalid verification date")
        card = parse_card(f"{key}: {value}" for key, value in item.items()
                          if key not in METADATA)
        if not _known(card["title"]) or not _known(card["company"]):
            raise ValueError("Expected known identity")
        return cls(key, url, verified, until, card)

    def effective_status(self, today=None):
        today = today or utc_today()
        if self.verified > today:
            return "future_verification"
        if self.valid_until is not None and self.valid_until < today:
            return "expired"
        if self.verified != today:
            return "stale_verification"
        return "current_review"


def company_aliases(company):
    """Conservative normalization; keep display company and legal suffixes."""
    if not isinstance(company, str):
        return frozenset()
    return frozenset(_normalized(part) for part in company.split("|") if _known(part))


def possible_duplicate(first, second):
    """Possible repost, not identity proof. Only direct source key is exact."""
    if first.source_key == second.source_key:
        return "same_listing"
    a, b = first.card, second.card
    if (_normalized(a["title"]) != _normalized(b["title"])
            or not company_aliases(a["company"]) & company_aliases(b["company"])):
        return None
    if (_known(a.get("location")) and _known(b.get("location"))
            and _normalized(a["location"]) != _normalized(b["location"])):
        return None
    if (_known(a.get("work")) and _known(b.get("work"))
            and _normalized(a["work"]) != _normalized(b["work"])):
        return None
    return "possible_repost"


def transparency(card):
    """Weighted internal completeness score; never score employer quality."""
    work = _normalized(card.get("work", ""))
    pay = _normalized(card.get("salary", ""))
    flags = {
        "identity": (7.5, _known(card.get("title")) and _known(card.get("company"))),
        "location": (7.5, _known(card.get("location"))),
        "duties": (20, _known(card.get("duties"))),
        "skills": (10, _known(card.get("skills"))),
        "experience": (10, _known(card.get("experience"))),
        "contract": (7.5, bool(_CONTRACT.search(work))),
        "work_mode": (7.5, bool(_WORK_MODE.search(work))),
        "numeric_pay": (20, bool(_known(card.get("salary")) and re.search(r"[0-9]", pay) and _CURRENCY.search(pay))),
        "deadline": (5, _known(card.get("deadline"))),
        "benefits": (5, _known(card.get("benefits"))),
    }
    return {
        "score": sum(weight for weight, present in flags.values() if present),
        "missing": [field for field, (_, present) in flags.items() if not present],
    }


def review(record, history=(), today=None):
    """Read-only review queue signal. No raw application/contact data returned."""
    status = record.effective_status(today)
    reasons = []
    if status != "current_review":
        reasons.append(status)
    if not _known(record.card.get("location")) and not _known(record.card.get("work")):
        reasons.append("unknown_work_location")
    if not any(_known(record.card.get(key)) for key in ("skills", "duties", "experience")):
        reasons.append("unknown_role_details")
    # Syntax verification cannot certify an application route or its liveness.
    reasons.append("live_application_route_requires_confirmation")
    matches = sorted({(old.source_key, match) for old in history
                      if (match := possible_duplicate(record, old))})
    if matches:
        reasons.append("duplicate_review_required")
    return {
        "schema_version": record.schema_version,
        "source_key": record.source_key,
        "status": status,
        "link_status": "supported_direct_link_syntax",
        "application_route_status": "not_live_checked",
        "transparency": transparency(record.card),
        "review_required": bool(reasons),
        "review_reasons": reasons,
        "matches": [{"source_key": key, "reason": match} for key, match in matches],
    }
