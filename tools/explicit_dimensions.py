"""Conservative, offline suggestions for declared editorial-card dimensions."""
import argparse
import json
from pathlib import Path
import re
import unicodedata

from collectors.editorial_quality import EditorialRecord, _known
from tools.field_completeness import MAX_RECORDS, load_private_batch

# Fixed vocabulary: no raw title, company, link, skill text, or contact output.
# Map only explicit title-level markers and exact work/skill aliases; these
# are deliberately a subset of the taxonomy, not an automatic classifier.
LEVELS = {
    "junior": ("junior", "jr", "جونیور"),
    "mid": ("mid level", "mid-level", "midlevel", "میانی", "میدلول"),
    "senior": ("senior", "sr", "سینیور", "ارشد"),
    "intern": ("intern", "کارآموز"),
}
WORK = {
    "work_mode": {
        "onsite": ("onsite", "on-site", "on site", "حضوری"),
        "remote": ("remote", "دورکاری", "دور کار", "غیرحضوری", "غیر حضوری"),
        "hybrid": ("hybrid", "هیبرید", "ترکیبی"),
    },
    "workload": {
        "full_time": ("full-time", "full time", "تمام وقت"),
        "part_time": ("part-time", "part time", "پاره وقت"),
    },
    "engagement": {
        "internship": ("internship", "کارآموزی", "کارآموز"),
        "project": ("project based", "project-based", "پروژه ای"),
        "contractor": ("independent contractor", "پیمانکار مستقل"),
        "employment": ("employment", "استخدام رسمی", "استخدام پیمانی"),
    },
}
# Limited, non-identifying technology vocabulary; exact list items only.
SKILLS = {
    "sql": ("sql",), "python": ("python", "پایتون"),
    "excel": ("excel", "اکسل", "microsoft excel"),
    "power_bi": ("power bi", "پاور بی آی", "پاور بی ای"),
    "power_query": ("power query",), "dax": ("dax",),
    "tableau": ("tableau",), "git": ("git",),
    "javascript": ("javascript", "جاوا اسکریپت"),
    "typescript": ("typescript", "تایپ اسکریپت"),
    "react": ("react",), "csharp": ("c#",), "cpp": ("c++",),
    "java": ("java", "جاوا"), "docker": ("docker", "داکر"),
    "linux": ("linux", "لینوکس"), "jira": ("jira", "جیرا"),
    "figma": ("figma", "فیگما"), "autocad": ("autocad", "اتوکد"),
    "solidworks": ("solidworks", "سالیدورکس"),
}


def _normalize(value):
    value = unicodedata.normalize("NFC", value).casefold()
    value = value.translate(str.maketrans({"ي": "ی", "ك": "ک", "\u200c": " ",
                                           "\u200f": "", "\u200e": ""}))
    return " ".join(value.split())


def _lookup(mapping):
    return {_normalize(alias): key for key, aliases in mapping.items() for alias in aliases}


WORK_ALIASES = {alias: (dimension, label) for dimension, labels in WORK.items()
                for alias, label in _lookup(labels).items()}
SKILL_ALIASES = _lookup(SKILLS)
LEVEL_ALIASES = _lookup(LEVELS)


def _alternation(aliases):
    return "(?:" + "|".join(re.escape(a) for a in sorted(aliases, key=lambda a: (-len(a), a))) + ")"


# No slash/hyphen splitting inside work phrases: only known aliases consumed.
# Unrecognized text (including qualifiers or negation) makes the work statement
# ambiguous rather than returning a confident positive label.
_WORK_TOKEN = re.compile(_alternation(WORK_ALIASES) + r"(?=$|[\s،,؛;|/])")
_SEPARATOR = re.compile(r"(?:\s+[-–—]\s+|[\s،,؛;|/]+)")
_LEVEL_TOKEN = re.compile(r"(?<!\w)" + _alternation(LEVEL_ALIASES) + r"(?!\w)")
# A label surrounded by alternative or negative wording needs a human review.
_LEVEL_AMBIGUITY = re.compile(r"(?:[/|؛;]|\b(?:or|not|non|no|without|optional|preferred|former)\b"
                              r"|(?<!\w)(?:یا|غیر|بدون|نه|عدم)(?!\w))")


def _dimension(value=None, status="unknown"):
    return {"status": status, "value": value}


def seniority(title):
    """Suggest only explicit, unqualified level markers at a title edge."""
    normalized = _normalize(title)
    matches = list(_LEVEL_TOKEN.finditer(normalized))
    if not matches:
        return _dimension()
    if (len(matches) != 1 or _LEVEL_AMBIGUITY.search(normalized)
            or re.search(r"(?<!\w)(?:مدرک|کارشناسی|دانشجو|degree|masters|master)(?!\w)", normalized)):
        return _dimension(status="ambiguous")
    match = matches[0]
    # Explicit title-edge token, optionally separated by parentheses or dash.
    # Interior matches (e.g. a department or degree phrase) require review.
    trim = " ()[]-:–—,.،"
    if normalized[:match.start()].strip(trim) and normalized[match.end():].strip(trim):
        # Common Persian occupational prefix "کارشناس ارشد ..." is not
        # distinguishable from a degree or grade here; leave it for review.
        return _dimension(status="ambiguous")
    return _dimension(LEVEL_ALIASES[match.group()], "declared")


def work_dimensions(work):
    dimensions = {dimension: _dimension() for dimension in WORK}
    if not _known(work):
        return dimensions
    normalized = _normalize(work)
    values = {dimension: set() for dimension in WORK}
    position = 0
    while position < len(normalized):
        match = _WORK_TOKEN.match(normalized, position)
        if match is None:
            # Never mistake "بدون دورکاری", "remote excluded" or a prose
            # commitment condition for an explicit onsite/remote designation.
            return {dimension: _dimension(status="ambiguous") for dimension in WORK}
        dimension, label = WORK_ALIASES[match.group()]
        values[dimension].add(label)
        position = match.end()
        separator = _SEPARATOR.match(normalized, position)
        if separator:
            position = separator.end()
        if position < len(normalized) and normalized[position:position + 2] == "و ":
            position += 2
            if position == len(normalized):
                return {d: _dimension(status="ambiguous") for d in WORK}
        elif normalized[position:position + 4] == "and ":
            position += 4
            if position == len(normalized):
                return {d: _dimension(status="ambiguous") for d in WORK}
    for dimension, labels in values.items():
        if len(labels) == 1:
            dimensions[dimension] = _dimension(next(iter(labels)), "declared")
        elif labels:
            dimensions[dimension] = _dimension(status="ambiguous")
    return dimensions


def skills(items):
    declared = set()
    unknown = unmapped = 0
    for item in items:
        if not _known(item):
            unknown += 1
        elif (label := SKILL_ALIASES.get(_normalize(item))) is not None:
            declared.add(label)
        else:
            # Includes proficiency phrases, emails/phones, or new skills.
            # Do not echo these; the human reviewer has the private original.
            unmapped += 1
    status = ("partial" if declared and (unknown or unmapped) else
              "declared" if declared else "unmapped" if unmapped else "unknown")
    return {"status": status, "recognized": sorted(declared),
            "unknown_items": unknown, "unmapped_items": unmapped}


def enrich_batch(items):
    """Index-bound suggestions for structurally valid provided observations."""
    if not isinstance(items, list) or len(items) > MAX_RECORDS:
        raise ValueError("Invalid batch size")
    rows = []
    for index, item in enumerate(items, 1):
        try:
            record = EditorialRecord.from_item(item)
        except (ValueError, TypeError):
            rows.append({"row": index, "status": "invalid"})
            continue
        card = record.card
        rows.append({"row": index, "status": "structurally_valid",
                     "seniority": seniority(card["title"]),
                     **work_dimensions(card.get("work")),
                     "skills": skills(card.get("skills", []))})
    return {"schema_version": 1, "scope": "provided_editorial_batch_only",
            "rows": rows, "manual_review_required": True,
            "live_source_verified": False, "publication_approved": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--batch", required=True, type=Path, help="Private v1 editorial JSON list")
    args = parser.parse_args(argv)
    try:
        result = enrich_batch(load_private_batch(args.batch))
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError):
        parser.exit(1, "Dimension suggestion failed; review private batch format.\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
