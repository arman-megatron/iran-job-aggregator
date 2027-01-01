"""One bounded cloud collection/publication cycle; public logs show counts only."""

import argparse
import json
import os

import requests

from collectors.telegram_channel import TelegramCollector
from collectors.web_directory import DirectorySource, PublicFetcher, collect_directory
from collectors.web_jobs import current_web_jobs
from main import ingest_telegram_source
from publishers.telegram import publish_jobs, format_job
from publishers.production import eligible_for_publication
from storage.connection import CLOUD_DB
from storage.database import initialize_database, ingest_jobs, get_pending_jobs
from storage.publication import PublicationReviewRequired, require_no_uncertain_publication
from tools.telegram_smoke import verify_connection


MAX_SOURCES = 3
MAX_WEB_JOBS = 30
MAX_PUBLICATIONS = 20


def configured_web_sources(raw):
    if not raw or not raw.strip():
        return []
    configs = json.loads(raw)
    if not isinstance(configs, list) or len(configs) > MAX_SOURCES:
        raise ValueError("Configure at most three authorized career directories.")
    sources = [DirectorySource.from_config(config) for config in configs]
    if sum(source.max_jobs for source in sources) > MAX_WEB_JOBS:
        raise ValueError("Limit configured web jobs to 30 per cycle.")
    if len({source.directory_url for source in sources}) != len(sources):
        raise ValueError("Configure each directory only once.")
    return sources


def fetch_directory(source):
    with requests.Session() as session:
        session.trust_env = False
        return collect_directory(source, PublicFetcher(session))


def run_cycle(collector, sources, db_path, publish=False, production=False):
    initialize_database(db_path)
    if publish:
        require_no_uncertain_publication(db_path)

    if publish and production and os.getenv("REFRESH_CARDS") == "true":
        from publishers.revisions import refresh_cards
        refresh_cards(collector.token, collector.source_chat_id, db_path)
    stats = ingest_telegram_source(collector, db_path)
    pending = get_pending_jobs(db_path, "telegram", collector.source_chat_ids)
    print(f"Telegram: {stats}; pending: {len(pending)}", flush=True)

    summary = {
        "telegram_pending": len(pending),
        "editorial_current": 0,
        "editorial_batch_total": 0,
        "editorial_stale_review": 0,
        "editorial_deadline_expired": 0,
        "editorial_inserted": 0,
        "editorial_duplicate": 0,
        "editorial_expired": 0,
        "curated_pending": 0,
        "web_sources_configured": len(sources),
        "web_sources_failed": 0,
    }
    if production:
        from collectors.editorial import collect_batch
        batch = collect_batch(collector.source_chat_id, diagnostics=summary)
        summary["editorial_current"] = len(batch)
        if batch:
            editorial_stats = ingest_jobs(batch, db_path, refresh_verified=True)
            print("Editorial:", editorial_stats, flush=True)
            for key in ("inserted", "duplicate", "expired"):
                summary["editorial_" + key] = editorial_stats[key]
        links = get_pending_jobs(db_path, "curated-link", {collector.source_chat_id})
        print(f"Curated links pending: {len(links)}", flush=True)
        summary["curated_pending"] = len(links)
        pending.extend(links)

    source_failure = False
    for index, source in enumerate(sources, 1):
        try:
            jobs, skipped, discovered = fetch_directory(source)
        except (requests.RequestException, RuntimeError, ValueError, OSError):
            source_failure = True
            summary["web_sources_failed"] += 1
            print(f"Web source {index}: collection failed; no queued jobs selected.", flush=True)
            continue
        stats = ingest_jobs(jobs, db_path)
        ready = current_web_jobs(jobs, db_path, get_pending_jobs)
        pending.extend(ready)
        print(f"Web source {index}: discovered: {discovered}; invalid: {skipped}; {stats}", flush=True)

    # Multiple configured paths can return the same stored listing.
    pending = list({job[0]: job for job in pending}.values())
    if production:
        before = len(pending)
        policy_eligible = [job for job in pending if eligible_for_publication(job)]
        policy_excluded = before - len(policy_eligible)
        pending = [job for job in policy_eligible if len(format_job(job, True).encode("utf-16-le")) // 2 <= 4000]
        length_excluded = len(policy_eligible) - len(pending)
        print(f"Public eligibility exclusions: {before - len(pending)}", flush=True)
    print(f"Total eligible jobs: {len(pending)}", flush=True)
    count = 0
    if publish:
        if production:
            # Publisher claims atomically and sends at most one; retain the bounded
            # candidate list so a concurrently resolved duplicate cannot starve the queue.
            count = publish_jobs(pending[:MAX_PUBLICATIONS], db_path, production=True)
            print(f"Public queue: {len(pending)} eligible; {count} sent; deferred or already resolved: {len(pending) - count}", flush=True)
        else:
            count = publish_jobs(pending[:MAX_PUBLICATIONS], db_path)
        print(f"Published jobs: {count}", flush=True)
    else:
        print("Preview mode: no messages sent", flush=True)
    if production:
        # Operational counts only. Unconfirmed candidates can be deferred or
        # resolved elsewhere; they are not an authoritative remaining queue.
        outcome = ("preview" if not publish else "sent" if count else
                   "no_eligible" if not pending else "deferred_or_resolved")
        print(json.dumps({"event": "production_cycle_summary", **summary,
                          "candidates_before_public_checks": before,
                          "public_policy_excluded": policy_excluded,
                          "message_length_excluded": length_excluded,
                          "eligibility_excluded": before - len(pending),
                          "candidate_limit_excluded": max(0, len(pending) - MAX_PUBLICATIONS) if publish else 0,
                          "eligible": len(pending), "sent": count,
                          "eligible_without_confirmed_send": len(pending) - count,
                          "outcome": outcome}), flush=True)
        if (publish and count == 1 and not source_failure
                and os.getenv("PACED_INTAKE") == "true"
                and os.getenv("GITHUB_EVENT_NAME") == "push"
                and os.getenv("GITHUB_RUN_ATTEMPT") == "1"
                and os.getenv("PRODUCTION_ENABLED") == "true"
                and summary["editorial_inserted"] > 0):
            from publishers.intake_timer import drain
            drain(collector.source_chat_id, db_path, pending, batch)
        if publish and batch and db_path == CLOUD_DB:
            from publishers.intake_timer import batch_receipts
            batch_receipts(db_path, batch, destination=os.environ["TELEGRAM_PRODUCTION_CHAT_ID"])
    return int(source_failure)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--production", action="store_true")
    args = parser.parse_args()
    try:
        # Validate all configuration before consuming any Telegram updates.
        sources = configured_web_sources(os.getenv("AUTHORIZED_WEB_SOURCES_JSON"))
        collector = TelegramCollector.from_environment(quiet=True, production=args.production)
        verify_connection(production=args.production)
        return run_cycle(collector, sources, CLOUD_DB, args.publish, args.production)
    except PublicationReviewRequired:
        print("Publication paused: review unresolved publication attempts before resuming.", flush=True)
        return 1
    except (Exception, SystemExit) as error:
        # Only fixed messages or exception type; no raw job data, URL or secret.
        print(f"Cloud cycle stopped ({type(error).__name__}); check configuration and publication journal.",
              flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
