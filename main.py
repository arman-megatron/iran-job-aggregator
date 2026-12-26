import argparse

from collectors.demo import collect_demo_jobs
from collectors.csv_file import collect_csv_jobs
from collectors.telegram_channel import TelegramCollector
from collectors.web_jobs import collect_web_json, collect_web_url, current_web_jobs
from collectors.web_directory import collect_web_directory

from storage.database import (
    initialize_database,
    ingest_jobs,
    get_pending_jobs
)

from publishers.telegram import publish_jobs, format_job


def ingest_telegram_source(collector, db_path):
    batch = collector.collect()
    stats = ingest_jobs(batch.jobs, db_path)
    collector.acknowledge(batch.next_offset)
    print("Malformed intake messages skipped:", batch.skipped)
    return stats


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)

    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--db", default="jobs.db", help="Local SQLite path, or turso for configured cloud storage.")
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--csv")
    sources.add_argument("--telegram", action="store_true")

    sources.add_argument("--web-json", help="Import authorized job metadata from JSON.")
    sources.add_argument("--web-url", help="Inspect and ingest one authorized job-detail URL.")
    sources.add_argument("--web-directory", help="Discover authorized job links using a local source config.")
    parser.add_argument("--authorized-web", action="store_true",
                        help="Confirm permission to collect and redistribute this input.")
    parser.add_argument("--headed", action="store_true", help="Show the browser for --web-url.")

    args = parser.parse_args()
    web_mode = bool(args.web_json or args.web_url or args.web_directory)
    if web_mode and not args.authorized_web:
        parser.error("Web ingestion requires --authorized-web.")
    if args.authorized_web and not web_mode:
        parser.error("--authorized-web requires a web ingestion mode.")
    if args.headed and not args.web_url:
        parser.error("--headed requires --web-url.")

    if web_mode:
        try:
            if args.web_json:
                jobs, skipped = collect_web_json(args.web_json)
            elif args.web_directory:
                jobs, skipped, discovered = collect_web_directory(args.web_directory)
                print("Discovered detail URLs:", discovered)
            else:
                jobs, skipped = collect_web_url(args.web_url, headed=args.headed)
        except (OSError, ValueError, RuntimeError) as error:
            parser.exit(1, f"Web ingestion failed: {error}\n")
        except Exception as error:
            parser.exit(1, f"Web ingestion failed ({type(error).__name__}).\n")
        print("Invalid web records skipped:", skipped)
        if not jobs:
            parser.exit(1, "No valid web jobs; nothing stored or published.\n")

    initialize_database(args.db)

    if args.telegram:
        collector = TelegramCollector.from_environment()
        stats = ingest_telegram_source(collector, args.db)
        source = "telegram"
    elif web_mode:
        stats = ingest_jobs(jobs, args.db)
    else:
        if args.csv:
            jobs = collect_csv_jobs(args.csv)
            source = "direct"
        else:
            jobs = collect_demo_jobs()
            source = "demo"

        stats = ingest_jobs(jobs, args.db)

    print("Ingestion results:", stats)

    if web_mode:
        pending_jobs = current_web_jobs(jobs, args.db, get_pending_jobs)
    else:
        pending_jobs = get_pending_jobs(
            args.db, source, collector.source_chat_ids if args.telegram else None
        )

    print("Pending jobs:", len(pending_jobs))

    if args.publish:
        published = publish_jobs(pending_jobs, args.db)
        print("Published jobs:", published)
    else:
        for job in pending_jobs:
            print(format_job(job))


if __name__ == "__main__":
    main()
