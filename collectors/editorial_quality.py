"""Offline v1 editorial contract, candidate matching, and transparency review.

No network, classifier, database writes, or publish authorization. The
verification date is a human review assertion; it cannot prove link liveness.
"""
from dataclasses import dataclass
from hashlib import sha256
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
                 "نامعلوم", "ندارد؟", "اعلام نشده است", "ذکر نشده است", "نامعلوم است",
                 "تعیین نشده", "بعدا اعلام میشود", "بعدا اعلام می شود", "not available",
                 "not provided", "unspecified", "none specified"}
_CONTRACT = re.compile(r"تمام[ -]?وقت|پاره[ -]?وقت|کارآموز|پروژه[ -]?ای|قراردادی|\b(full[- ]?time|part[- ]?time|internship|contract|freelance)\b")
# Require a number adjacent to an optional magnitude and a currency,
# or a currency symbol/code immediately before the amount.
_NUMBER = r"[0-9]+(?:[,.٬٫][0-9]+)*"
_SCALE = r"(?:\s*(?:میلیون|هزار|میلیارد|million|thousand|billion|[kmb]))?"
_CURRENCY = r"(?:تومان|ریال|دلار|یورو|irr|irt|usd|eur|rial|toman|\$|€)"
_PAY = re.compile(r"(?<![\w])" + _NUMBER + _SCALE + r"\s*" + _CURRENCY
                  + r"(?![\w])|(?<![\w])" + _CURRENCY + r"\s*" + _NUMBER + _SCALE + r"(?![\w])")
_EVIDENCE_CHECKS = (
    "source_access", "employer_identity", "application_route",
    "share_permission", "vacancy_open", "history_review",
)
_CHECK_STATES = {"confirmed", "rejected", "unknown"}
_MATCH_STATES = {"distinct", "duplicate", "unknown"}
_EVIDENCE_FIELDS = {"source_key", "record_sha256", "history_sha256", "checked_on", "checks", "matches"}


def utc_today():
    return datetime.now(timezone.utc).date()


def _normalized(value):
    # For review suggestions only. Do not change persisted fingerprints.
    if not isinstance(value, str):
        return ""
    return normalize_text(unicodedata.normalize("NFC", value).replace("\u200c", " ")
                          .replace("\u200f", "").replace("\u200e", ""))


# Only a whole, field-labelled placeholder counts as absent. Preserve partial
# disclosures such as a stated allowance with an unspecified amount.
_LABELLED_UNKNOWN = re.compile(
    r"(?:شرح وظایف|وظایف|مهارت ها|مهارت های مورد نیاز|سابقه کار|مزایا|مهلت ارسال رزومه)"
    r"(?: مشخص)?[ :،]+(?:اعلام نشده|ذکر نشده|نامشخص)(?: است)?"
)


def _known(value):
    if isinstance(value, list):
        return any(_known(item) for item in value)
    normalized = _normalized(value).strip(" .،؛?!؟")
    return (bool(normalized) and normalized not in _PLACEHOLDERS
            and not _LABELLED_UNKNOWN.fullmatch(normalized))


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


def _compatible_location(first, second):
    # A shorter city/zone description can legitimately match a full address.
    # Require word containment rather than substring of an unrelated word.
    a, b = _normalized(first), _normalized(second)
    return bool(a == b or re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", b)
                or re.search(r"(?<!\w)" + re.escape(b) + r"(?!\w)", a))


def _work_modes(value):
    text = _normalized(value)
    modes = set()
    for name, expression in (
        ("onsite", r"(?<!غیر)(?<!غیر )حضوری|\bon[- ]?site\b"),
        ("remote", r"غیر[ -]?حضوری|دورکاری|دور کار|\bremote\b"),
        ("hybrid", r"هیبرید|ترکیبی|\bhybrid\b"),
    ):
        for match in re.finditer(expression, text):
            before, after = text[:match.start()], text[match.end():]
            if re.search(r"(?:بدون|عدم(?: امکان)?|فاقد|not|no)\s*$", before) or re.match(
                r"\s*(?:ندارد|نیست|ممنوع|unavailable)\b", after
            ):
                continue
            modes.add(name)
    return modes


def _compatible_work(first, second):
    a, b = _normalized(first), _normalized(second)
    if a == b:
        return True
    # Compare declared modes rather than treating omitted contract type as
    # conflicting. If modes are both ambiguous, require word containment.
    modes_a, modes_b = _work_modes(a), _work_modes(b)
    if modes_a and modes_b:
        if not modes_a & modes_b:
            return False
    elif not _compatible_location(a, b):
        return False
    full = re.compile(r"تمام[ -]?وقت|\bfull[- ]?time\b")
    part = re.compile(r"پاره[ -]?وقت|\bpart[- ]?time\b")
    if (full.search(a) and not part.search(a) and part.search(b) and not full.search(b)
            or full.search(b) and not part.search(b) and part.search(a) and not full.search(a)):
        return False
    return True


def possible_duplicate(first, second):
    """Possible repost, not identity proof. Only direct source key is exact."""
    if first.source_key == second.source_key:
        return "same_listing"
    a, b = first.card, second.card
    if (_normalized(a["title"]) != _normalized(b["title"])
            or not company_aliases(a["company"]) & company_aliases(b["company"])):
        return None
    if (_known(a.get("location")) and _known(b.get("location"))
            and not _compatible_location(a["location"], b["location"])):
        return None
    if (_known(a.get("work")) and _known(b.get("work"))
            and not _compatible_work(a["work"], b["work"])):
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
        "work_mode": (7.5, bool(_work_modes(work))),
        "numeric_pay": (20, bool(_known(card.get("salary")) and _PAY.search(pay))),
        "deadline": (5, _known(card.get("deadline"))),
        "benefits": (5, _known(card.get("benefits"))),
    }
    return {
        "score": sum(weight for weight, present in flags.values() if present),
        "missing": [field for field, (_, present) in flags.items() if not present],
    }


def record_digest(record):
    """Bind evidence to the exact normalized card and its verification dates."""
    payload = {
        "schema_version": record.schema_version,
        "source_key": record.source_key,
        "url": record.url,
        "verified": record.verified.isoformat(),
        "valid_until": record.valid_until.isoformat() if record.valid_until else None,
        "card": record.card,
    }
    return sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def candidate_matches(record, history):
    return sorted({(old.source_key, match) for old in history
                   if (match := possible_duplicate(record, old))})


def history_digest(history):
    """Bind the attestation to the supplied comparison records without disclosing them."""
    rows = sorted({(old.source_key, json.dumps(old.card, sort_keys=True, ensure_ascii=False))
                   for old in history})
    return sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def evidence_template(record, history=(), today=None):
    """Create unanswered manual review fields; never assert live observations."""
    history = tuple(history)
    return {
        "source_key": record.source_key,
        "record_sha256": record_digest(record),
        "history_sha256": history_digest(history),
        "checked_on": (today or utc_today()).isoformat(),
        "checks": dict.fromkeys(_EVIDENCE_CHECKS, "unknown"),
        "matches": {key: "unknown" for key, _ in candidate_matches(record, history)},
    }


def validate_evidence(item):
    """Validate a local manual attestation. No arbitrary text or contact fields."""
    if (not isinstance(item, dict) or item.keys() != _EVIDENCE_FIELDS
            or not isinstance(item["source_key"], str)
            or not re.fullmatch(r"[a-z0-9_:A-Z-]{1,120}", item["source_key"])
            or not isinstance(item["record_sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", item["record_sha256"])
            or not isinstance(item["history_sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", item["history_sha256"])
            or not isinstance(item["checks"], dict)
            or item["checks"].keys() != set(_EVIDENCE_CHECKS)
            or not all(isinstance(value, str) and value in _CHECK_STATES
                       for value in item["checks"].values())
            or not isinstance(item["matches"], dict)
            or not all(isinstance(key, str) and re.fullmatch(r"[a-z0-9_:A-Z-]{1,120}", key)
                       and isinstance(value, str) and value in _MATCH_STATES
                       for key, value in item["matches"].items())):
        raise ValueError("Invalid manual review evidence")
    _date(item["checked_on"])
    return item


def load_evidence(path):
    items = load_items(path)
    entries = {}
    for item in items:
        evidence = validate_evidence(item)
        key = evidence["source_key"]
        if key in entries:
            raise ValueError("Duplicate evidence identity")
        entries[key] = evidence
    return entries


def review(record, history=(), today=None, evidence=None):
    """Manual-evidence queue signal. Never fetch, approve publication or send."""
    today = today or utc_today()
    history = tuple(history)
    status = record.effective_status(today)
    reasons = []
    rejected = status in {"future_verification", "expired"}
    if status != "current_review":
        reasons.append(status)
    if not _known(record.card.get("location")) and not _known(record.card.get("work")):
        reasons.append("unknown_work_location")
    if not any(_known(record.card.get(key)) for key in ("skills", "duties", "experience")):
        reasons.append("unknown_role_details")

    checks = dict.fromkeys(_EVIDENCE_CHECKS, "unknown")
    dispositions = {}
    evidence_status = "absent"
    if evidence is not None:
        validate_evidence(evidence)
        if (evidence["source_key"] == record.source_key
                and evidence["record_sha256"] == record_digest(record)
                and evidence["history_sha256"] == history_digest(history)
                and _date(evidence["checked_on"]) == today
                and record.verified == today):
            checks = evidence["checks"]
            dispositions = evidence["matches"]
            evidence_status = "manual_attestation_current"
        else:
            evidence_status = "stale_or_mismatched_attestation"
            reasons.append(evidence_status)

    for name, state in checks.items():
        if state == "unknown":
            reasons.append("live_application_route_requires_confirmation"
                           if name == "application_route" else f"{name}_requires_confirmation")
        elif state == "rejected":
            reasons.append(f"{name}_rejected")
            rejected = True

    matches = candidate_matches(record, history)
    match_results = []
    for key, match in matches:
        disposition = dispositions.get(key, "unknown")
        if match == "same_listing":
            # Never override stable identity from history with a check box.
            rejected = True
            reasons.append("exact_duplicate")
            disposition = "duplicate"
        elif disposition == "duplicate":
            rejected = True
            reasons.append("confirmed_duplicate")
        elif disposition != "distinct":
            reasons.append("duplicate_review_required")
        match_results.append({"source_key": key, "reason": match, "disposition": disposition})

    return {
        "schema_version": record.schema_version,
        "source_key": record.source_key,
        "record_sha256": record_digest(record),
        "status": status,
        "link_status": "supported_direct_link_syntax",
        "application_route_status": ("not_live_checked" if checks["application_route"] == "unknown"
                                     else "manually_" + checks["application_route"]),
        "evidence_status": evidence_status,
        "checks": checks,
        "transparency": transparency(record.card),
        "queue_status": "rejected" if rejected else ("hold" if reasons else "ready_for_editor"),
        "review_required": bool(reasons),
        "review_reasons": list(dict.fromkeys(reasons)),
        "matches": match_results,
    }
