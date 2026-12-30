"""Offline, exact labelled-text extraction for manual editorial review only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

MAX_BYTES = 64 * 1024
MAX_LINES = 200
MAX_VALUE = 800

_ALIASES = {
    "title": ("title", "job title", "عنوان", "عنوان شغلی"),
    "company": ("company", "employer", "شرکت", "نام شرکت", "کارفرما"),
    "location": ("location", "work location", "محل", "محل کار", "شهر"),
    "work": ("work", "employment type", "work type", "نوع همکاری", "نوع استخدام"),
    "salary": ("salary", "pay", "حقوق", "دستمزد"),
    "experience": ("experience", "سابقه", "سابقه کار", "سابقه کاری"),
    "skills": ("skills", "requirements", "مهارت‌ها", "مهارت", "شرایط", "شرایط احراز"),
    "duties": ("duties", "responsibilities", "وظایف", "شرح وظایف"),
    "benefits": ("benefits", "مزایا", "مزایای شغلی"),
    "deadline": ("deadline", "application deadline", "مهلت", "مهلت ارسال رزومه"),
}
_CONTACT_LABELS = (
    "contact", "phone", "email", "telegram", "application", "apply",
    "application route", "subject", "link", "apply link", "application link",
    "تماس", "تلفن", "شماره تماس", "ایمیل", "تلگرام", "راه درخواست",
    "ارسال رزومه", "نحوه ارسال رزومه", "راه ارسال رزومه", "لینک درخواست", "موضوع",
)
# These are routine contact markers, not a comprehensive personal-data detector.
_CONTACT_VALUE = re.compile(
    r"https?://|www\.|\bt\.me/|\bwa\.me/|@|(?<!\d)(?:\+98|0098|0)?9\d{9}(?!\d)",
    re.IGNORECASE,
)
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _label(value):
    value = unicodedata.normalize("NFC", value).casefold()
    return " ".join(value.translate(str.maketrans({"ي": "ی", "ك": "ک", "\u200c": " "})).split())


LABELS = {_label(alias): field for field, aliases in _ALIASES.items() for alias in aliases}
CONTACT_LABELS = {_label(alias) for alias in _CONTACT_LABELS}


def _bounded(value):
    if not isinstance(value, str) or len(value.encode("utf-8")) > MAX_BYTES:
        raise ValueError("input must be bounded UTF-8 text")
    return value


def _sensitive(value):
    # Also detect common separated phone formatting; do not normalize output.
    compact = re.sub(r"[\s()\-]+", "", value.translate(_DIGITS))
    return bool(_CONTACT_VALUE.search(value.translate(_DIGITS)) or _CONTACT_VALUE.search(compact))


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def extract(source):
    """Extract evidence, preserving value spelling, punctuation and digit forms.

    Recognition is only on a full allowlisted label before a colon. Line
    numbers are 1-based in exactly the supplied UTF-8 text.
    """
    lines = _bounded(source).splitlines()
    if len(lines) > MAX_LINES:
        raise ValueError("source exceeds line limit")
    fields, holds = {}, {}
    seen = set()
    counts = {"unrecognized_lines": 0, "contact_lines_omitted": 0}
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        parts = re.split("[:：]", line, maxsplit=1)
        if len(parts) != 2:
            counts["unrecognized_lines"] += 1
            continue
        label, value = _label(parts[0]), parts[1].strip()
        if label in CONTACT_LABELS:
            counts["contact_lines_omitted"] += 1
            continue
        field = LABELS.get(label)
        if field is None:
            counts["unrecognized_lines"] += 1
            continue
        if field in seen:
            fields.pop(field, None)
            holds[field] = "duplicate_label"
            continue
        seen.add(field)
        if not value:
            holds[field] = "empty_value"
        elif len(value) > MAX_VALUE:
            holds[field] = "value_too_long"
        elif _sensitive(value):
            holds[field] = "possible_contact"
        else:
            fields[field] = {"value": value, "line": number, "value_sha256": _digest(value)}
    return {
        "source_sha256": _digest(source),
        "fields": fields,
        "holds": holds,
        "identity_missing": sorted({"title", "company", "location"} - fields.keys()),
        "counts": counts,
        "production_approved": False,
        "review_required": True,
    }


def compare(evidence, proposed):
    """Compare proposed field text to evidence; exact equality only.

    Unknown and contact keys are counted without echoing them; proposed
    values are never echoed. This is not a semantic or truth validator.
    """
    if not isinstance(proposed, dict):
        raise ValueError("claims must be a JSON object")
    statuses = {}
    unknown = 0
    fields, holds = evidence["fields"], evidence["holds"]
    for field, value in proposed.items():
        if field not in _ALIASES:
            unknown += 1
            continue
        if not isinstance(value, str) or not value.strip() or len(value) > MAX_VALUE:
            status = "invalid_value"
        elif field in holds:
            status = "ambiguous_source"
        elif field not in fields:
            status = "missing_source_evidence"
        elif value == fields[field]["value"]:
            status = "exact_supported"
        else:
            status = "unsupported_value"
        statuses[field] = status
    return {
        "statuses": statuses,
        "unknown_keys": unknown,
        "source_fields_not_proposed": sorted(fields.keys() - proposed.keys()),
        "identity_missing": evidence["identity_missing"],
        "production_approved": False,
        "review_required": True,
    }


def _read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("input too large")
    return raw.decode("utf-8")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Local UTF-8 source text")
    parser.add_argument("--claims", help="Optional local JSON object of proposed fields")
    args = parser.parse_args(argv)
    try:
        evidence = extract(_read(args.source))
        result = {"extraction": evidence}
        if args.claims:
            proposed = json.loads(_read(args.claims), object_pairs_hook=_unique_pairs)
            result["comparison"] = compare(evidence, proposed)
    except (OSError, ValueError, RecursionError):
        print("Invalid or unreadable local input; no extraction emitted.", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
