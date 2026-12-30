"""Offline B15 label review; no classifier, ingestion, persistence or network."""

import argparse
import json
from pathlib import Path
import re
import unicodedata

VERSION = 1
TARGET_SAMPLES = 50
MAX_SAMPLES = 500
FAMILIES = {
    "engineering_it": ("software", "it_support", "infrastructure", "security", "qa"),
    "data_analytics": ("data_analysis", "bi", "data_engineering", "data_science"),
    "product_design": ("product_management", "ux_ui", "product_research"),
    "sales_business": ("sales", "business_development", "account_management", "customer_success"),
    "marketing_media": ("digital_marketing", "brand", "content", "graphic_design", "video"),
    "finance": ("accounting", "audit", "financial_analysis", "banking"),
    "operations_supply": ("operations", "logistics", "procurement", "inventory"),
    "manufacturing_engineering": ("mechanical", "electrical", "civil", "industrial", "production"),
    "hr_admin": ("hr", "administration", "office_support"),
    "customer_service": ("customer_support", "service_desk"),
    "health_education": ("healthcare", "teaching", "training"),
    "legal_compliance": ("legal", "compliance"),
    "skilled_services": ("installation", "maintenance", "hospitality", "retail_service"),
    "other": ("other",),
    "unknown": ("unknown",),
}
DIMENSIONS = {
    "seniority": ("intern", "junior", "mid", "senior", "lead", "manager", "executive", "unknown"),
    "industry": ("technology", "finance", "retail", "manufacturing", "logistics",
                 "construction", "healthcare", "education", "media", "energy",
                 "professional_services", "public_sector", "other", "unknown"),
    "work_mode": ("onsite", "remote", "hybrid", "unknown"),
    "engagement": ("employment", "internship", "project", "contractor", "other", "unknown"),
    "workload": ("full_time", "part_time", "unknown"),
}
FIELDS = ("family", "role", "seniority", "industry", "city",
          "work_mode", "engagement", "workload")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def normalized_city(value):
    if not isinstance(value, str):
        raise ValueError("City must be a label.")
    if value == "unknown":
        return value
    city = " ".join(unicodedata.normalize("NFKC", value).translate(
        str.maketrans("يك", "یک")).replace("\u200c", " ").split())
    # Canonical Persian city only; no address, coordinates, contact, or link.
    letters = "آابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهیءأإؤئۀ"
    if not 1 <= len(city) <= 64 or not re.fullmatch(fr"[{letters}]+(?:[ -][{letters}]+)*", city):
        raise ValueError("City must be a canonical Persian city or unknown.")
    return city


def validate_labels(labels):
    if not isinstance(labels, dict) or set(labels) != set(FIELDS):
        raise ValueError("Expected exactly the taxonomy fields.")
    family = labels["family"]
    if not isinstance(family, str) or family not in FAMILIES:
        raise ValueError("Unknown job family.")
    # A clear family with an unclear subtype can deliberately use unknown.
    if labels["role"] not in (*FAMILIES[family], "unknown"):
        raise ValueError("Role does not belong to family.")
    for key, choices in DIMENSIONS.items():
        if labels[key] not in choices:
            raise ValueError("Invalid dimension value.")
    return {**labels, "city": normalized_city(labels["city"])}


def load_review(path):
    path = Path(path)
    if path.stat().st_size > 512_000:
        raise ValueError("Review file exceeds limit.")
    obj = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(obj, dict) or set(obj) != {"version", "samples"} or type(obj["version"]) is not int or obj["version"] != VERSION:
        raise ValueError("Unexpected review version.")
    samples = obj["samples"]
    if not isinstance(samples, dict) or not 1 <= len(samples) <= MAX_SAMPLES:
        raise ValueError("Review sample count out of bounds.")
    if any(not re.fullmatch(r"J[0-9]{3}", key) for key in samples):
        raise ValueError("Use opaque sample IDs such as J001.")
    return {key: validate_labels(labels) for key, labels in samples.items()}


def template(count):
    if not 1 <= count <= MAX_SAMPLES:
        raise ValueError("Sample count out of bounds.")
    return {"version": VERSION,
            "samples": {f"J{i:03d}": dict.fromkeys(FIELDS) for i in range(1, count + 1)}}


def compare(first, second):
    if not first or first.keys() != second.keys():
        raise ValueError("Reviews must label the same nonempty sample IDs.")
    n = len(first)
    scores = {}
    disagreements = []
    for field in FIELDS:
        equal = sum(first[key][field] == second[key][field] for key in first)
        scores[field] = {
            "agreement_count": equal,
            "agreement_percent": round(100 * equal / n, 2),
            "unknown_a": sum(row[field] == "unknown" for row in first.values()),
            "unknown_b": sum(row[field] == "unknown" for row in second.values()),
        }
    for key in sorted(first):
        different = [field for field in FIELDS if first[key][field] != second[key][field]]
        if different:
            disagreements.append({"sample_id": key, "fields": different})
    return {"version": VERSION, "sample_count": n, "target_sample_count": TARGET_SAMPLES,
            "sample_target_met": n >= TARGET_SAMPLES, "dimensions": scores,
            "disagreements": disagreements, "adjudication_required": bool(disagreements),
            "production_approved": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    init = sub.add_parser("template")
    init.add_argument("--count", type=int, default=TARGET_SAMPLES)
    init.add_argument("--output", type=Path, required=True)
    report = sub.add_parser("compare")
    report.add_argument("--first", type=Path, required=True)
    report.add_argument("--second", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "template":
            data = template(args.count)
            with args.output.open("x", encoding="utf-8") as file:
                file.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            print("Blank taxonomy review created. Null fields require actual review.")
            return
        if args.first.resolve(strict=True) == args.second.resolve(strict=True):
            raise ValueError("Two review files are required.")
        result = compare(load_review(args.first), load_review(args.second))
    except (OSError, ValueError, TypeError):
        parser.exit(1, "Invalid or incomplete taxonomy review.\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
