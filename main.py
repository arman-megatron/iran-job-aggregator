import argparse

from collectors.demo import collect_demo_jobs
from collectors.csv_file import collect_csv_jobs
from collectors.telegram_channel import TelegramCollector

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
    parser.add_argument("--db", default="jobs.db")
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--csv")
    sources.add_argument("--telegram", action="store_true")

    args = parser.parse_args()
    initialize_database(args.db)

    if args.telegram:
        collector = TelegramCollector.from_environment()
        stats = ingest_telegram_source(collector, args.db)
        source = "telegram"
    else:
        if args.csv:
            jobs = collect_csv_jobs(args.csv)
            source = "direct"
        else:
            jobs = collect_demo_jobs()
            source = "demo"

        stats = ingest_jobs(jobs, args.db)

    print("Ingestion results:", stats)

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
