"""Inspect or resolve an uncertain Telegram publication after manual review."""

import argparse

from storage.database import initialize_database
from storage.publication import (
    unresolved_attempts, complete_publication, release_confirmed_not_sent,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--db", default="jobs.db")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--confirm-sent", type=int, metavar="JOB_ID")
    mode.add_argument("--confirm-not-sent", type=int, metavar="JOB_ID")
    parser.add_argument("--message-id", type=int)
    parser.add_argument("--reviewed", action="store_true",
                        help="Confirm you stopped the publisher and checked the destination.")
    args = parser.parse_args()
    if args.confirm_sent is not None or args.confirm_not_sent is not None:
        if not args.reviewed:
            parser.error("Stop the publisher and independently review the destination first.")
        if args.confirm_sent is not None and (args.message_id is None or args.message_id <= 0):
            parser.error("--confirm-sent requires a positive --message-id.")
    if args.message_id is not None and args.confirm_sent is None:
        parser.error("--message-id requires --confirm-sent.")
    initialize_database(args.db)
    if args.confirm_sent is not None:
        complete_publication(args.confirm_sent, args.message_id, args.db)
    elif args.confirm_not_sent is not None:
        release_confirmed_not_sent(args.confirm_not_sent, args.db)
    else:
        for job_id, started in unresolved_attempts(args.db):
            print(f"Job ID: {job_id}; attempt started: {started} UTC")


if __name__ == "__main__":
    main()
