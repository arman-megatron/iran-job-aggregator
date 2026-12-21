import argparse

from collectors.demo import collect_demo_jobs
from storage.database import (
    initialize_database,
    ingest_jobs,
    get_pending_jobs
)
from publishers.telegram import publish_jobs, format_job


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--db", default="jobs.db")

    args = parser.parse_args()

    initialize_database(args.db)

    jobs = collect_demo_jobs()

    stats = ingest_jobs(jobs, args.db)

    print("Ingestion results:", stats)

    pending_jobs = get_pending_jobs(args.db)

    print("Pending jobs:", len(pending_jobs))

    if args.publish:
        published = publish_jobs(pending_jobs, args.db)
        print("Published jobs:", published)
    else:
        for job in pending_jobs:
            print(format_job(job))


if __name__ == "__main__":
    main()