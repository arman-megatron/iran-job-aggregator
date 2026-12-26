"""Run the Telegram intake pipeline periodically, without overlapping cycles."""

import argparse
import logging
import os
import sqlite3
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from collectors.telegram_channel import TelegramCollector
from main import ingest_telegram_source
from publishers.telegram import publish_jobs
from storage.database import initialize_database, get_pending_jobs

LOGGER = logging.getLogger("scheduler")


def positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Use a positive integer.") from None
    if number < 1:
        raise argparse.ArgumentTypeError("Use a positive integer.")
    return number


def configure_logging():
    directory = Path("logs")
    directory.mkdir(exist_ok=True)
    file_handler = RotatingFileHandler(
        directory / "scheduler.log", maxBytes=1_000_000,
        backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), file_handler],
    )


def run_scheduler(collector, db_path, interval, publish=False, cycles=None):
    """Run immediately, then wait interval seconds after each completed cycle."""
    number = 0
    failed = False

    try:
        while cycles is None or number < cycles:
            number += 1
            LOGGER.info("Cycle %s started", number)
            try:
                stats = ingest_telegram_source(collector, db_path)
                jobs = get_pending_jobs(db_path, "telegram", collector.source_chat_ids)
            except (SystemExit, sqlite3.Error):
                # The intake can safely be retried: stored jobs are deduplicated.
                # Avoid logging exception details that may contain credentials.
                failed = True
                LOGGER.warning("Intake failed; check connectivity and configuration.")
            else:
                LOGGER.info(
                    "Inserted: %s | Duplicate: %s | Expired: %s | Pending: %s",
                    stats["inserted"], stats["duplicate"], stats["expired"], len(jobs),
                )
                if publish:
                    try:
                        count = publish_jobs(jobs, db_path)
                    except (SystemExit, sqlite3.Error, KeyboardInterrupt):
                        # A send may have succeeded before its response or the
                        # database update failed. Do not retry blindly.
                        LOGGER.error(
                            "Publication failed. Scheduler stopped; check the "
                            "test channel and database before restarting."
                        )
                        return 1
                    LOGGER.info("Published jobs: %s", count)
                else:
                    LOGGER.info("Preview mode: no messages sent")
            if cycles is None or number < cycles:
                LOGGER.info("Waiting %s seconds", interval)
                time.sleep(interval)
    except KeyboardInterrupt:
        LOGGER.info("Scheduler stopped by user")
        return 0

    LOGGER.info("Scheduled run finished")
    return int(failed)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument("--interval", type=positive_int, default=300,
                        help="Seconds to wait between cycles (default: 300).")
    parser.add_argument("--cycles", type=positive_int,
                        help="Stop after this many cycles (default: continuous).")
    parser.add_argument("--db", default="jobs.db", help="Local SQLite path, or turso for configured cloud storage.")
    parser.add_argument("--publish", action="store_true",
                        help="Send messages to the existing private test channel.")
    args = parser.parse_args()
    collector = TelegramCollector.from_environment()
    if args.publish:
        try:
            if int(os.environ.get("TELEGRAM_CHAT_ID", "")) >= 0:
                raise ValueError
        except ValueError:
            parser.error("--publish requires a negative numeric TELEGRAM_CHAT_ID.")
    configure_logging()
    initialize_database(args.db)
    return run_scheduler(
        collector, args.db, args.interval, args.publish, args.cycles
    )


if __name__ == "__main__":
    raise SystemExit(main())
