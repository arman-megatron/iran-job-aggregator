"""Inspect a reviewed editorial batch offline; no collection or publication."""
import argparse
import json
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess

from collectors.editorial_quality import (EditorialRecord, evidence_template,
                                         load_evidence, load_items, review, _unique_pairs)

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "editorial" / "batch.json"
LEGACY_CARDS = ROOT / "publishers" / "vacancies.json"


@dataclass(frozen=True)
class HistoricalCard:
    source_key: str
    card: dict


def legacy_history(path=LEGACY_CARDS):
    cards = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    if not isinstance(cards, dict) or not all(
        isinstance(key, str) and isinstance(card, dict)
        and isinstance(card.get("title"), str) and isinstance(card.get("company"), str)
        for key, card in cards.items()
    ):
        raise ValueError("Invalid legacy card history")
    return [HistoricalCard(key, card) for key, card in cards.items()]


def _git(*args):
    return subprocess.run(("git", "-C", str(ROOT), *args), check=True,
                          capture_output=True, timeout=15, encoding="utf-8").stdout


def git_history(ref, limit=30):
    """Bounded local history only; never fetch or contact a remote."""
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9._/-]{0,119}", ref) or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Invalid history ref or limit")
    commit = _git("rev-parse", "--verify", ref + "^{commit}").strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise ValueError("Invalid git commit")
    commits = _git("log", "--format=%H", f"--max-count={limit + 1}",
                   commit, "--", "editorial/batch.json").splitlines()
    historical = {}
    for sha in commits[:limit]:
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha):
            raise ValueError("Invalid git history")
        # A deletion commit has no file. Skip it only after confirming absence in tree.
        if not _git("ls-tree", sha, "--", "editorial/batch.json").strip():
            continue
        items = json.loads(_git("show", sha + ":editorial/batch.json"), object_pairs_hook=_unique_pairs)
        if not isinstance(items, list) or len(items) > 10:
            raise ValueError("Invalid historical editorial batch")
        for item in items:
            record = EditorialRecord.from_item(item)
            # Multiple versions of identical source ID can have different title
            # or location. Preserve them all for review matching.
            key = (record.source_key, json.dumps(record.card, sort_keys=True))
            historical[key] = record
    # History may be shallow; never claim coverage of every historical listing.
    return list(historical.values()), len(commits) > limit


def inspect_batch(path, history_paths=(), evidence_path=None, today=None, *,
                  history_ref=None, history_limit=30, prepare_evidence=False):
    records = [EditorialRecord.from_item(item) for item in load_items(path)]
    history = legacy_history()
    history.extend(EditorialRecord.from_item(item) for p in history_paths for item in load_items(p))
    truncated = False
    if history_ref:
        local_history, truncated = git_history(history_ref, history_limit)
        history.extend(local_history)
    evidence = load_evidence(evidence_path) if evidence_path else {}
    if set(evidence) - {record.source_key for record in records}:
        raise ValueError("Evidence contains an unknown candidate")
    results = []
    for i, record in enumerate(records):
        other_records = history + records[:i] + records[i+1:]
        if prepare_evidence:
            result = evidence_template(record, other_records, today)
        else:
            result = review(record, other_records, today, evidence.get(record.source_key))
            result["history_coverage"] = {
                "legacy_cards": True, "exported_batches": len(history_paths),
                "local_git_ref_requested": bool(history_ref), "local_git_truncated": truncated,
                "complete_history_proven": False,
            }
        results.append(result)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, default=BATCH)
    parser.add_argument("--history", action="append", type=Path, default=[])
    parser.add_argument("--history-ref", help="Local base ref BEFORE new batch, e.g. main")
    parser.add_argument("--history-limit", type=int, default=30)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--evidence", type=Path, help="Local, manually completed attestation")
    mode.add_argument("--prepare-evidence", action="store_true", help="Generate unanswered review template")
    parser.add_argument("--output", type=Path, help="New local JSON file (does not overwrite)")
    args = parser.parse_args()
    try:
        results = inspect_batch(args.batch, args.history, args.evidence,
                                history_ref=args.history_ref, history_limit=args.history_limit,
                                prepare_evidence=args.prepare_evidence)
        payload = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            # Refuse to overwrite any existing file, including the production batch.
            if args.output.resolve() == BATCH.resolve():
                raise ValueError("Cannot write the publication batch")
            with args.output.open("x", encoding="utf-8") as file:
                file.write(payload)
        else:
            print(payload, end="")
    except (OSError, ValueError, subprocess.SubprocessError):
        parser.exit(1, "Invalid or inaccessible editorial batch, history, evidence, or output.\n")


if __name__ == "__main__":
    main()
