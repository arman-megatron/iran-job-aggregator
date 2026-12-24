# Iranian Job Aggregator

A Python pipeline for collecting, validating, deduplicating, storing and publishing job advertisements.

## Setup

The project was developed with Python 3.13. Use Python 3.13 and install dependencies with
`python -m pip install -r requirements.txt`.

Run from the repository root:

```powershell
python main.py
python main.py --csv data/direct_jobs.csv
python -m unittest discover -s tests -v
```

The default demo uses synthetic job records. CSV inputs use the columns
`source_id,title,company,city,expires_at,application_url`.

## Telegram intake

Use a dedicated bot and two separate private channels. Add the bot to the
intake channel with permission to receive its posts, and to the output
channel with permission to post. The publisher currently restricts output
to the private channel named `Iran Job Aggregator - Test`.

Set your bot token and channel IDs locally in PowerShell. Never commit your token.

```powershell
$env:TELEGRAM_BOT_TOKEN = [System.Net.NetworkCredential]::new('', (Read-Host "Telegram bot token" -AsSecureString)).Password
$env:TELEGRAM_SOURCE_CHAT_ID = "-100YOUR_INTAKE_ID"
$env:TELEGRAM_CHAT_ID = "-100YOUR_OUTPUT_ID"
```

Post a fresh message in the intake channel using this example format:

```text
Title: Junior Data Analyst
Company: Example Company
City: Tehran
Deadline: 2027-12-31
Apply: https://example.com/careers/3
```

Use a future deadline. Discover channel IDs with `python -m tools.discover_channel`.
Collect and preview, then optionally publish to the test channel:

```powershell
python main.py --telegram
python main.py --telegram --publish
```

Collection writes to SQLite even in preview mode. Updates are acknowledged
only after successful ingestion. Repeated Telegram message IDs and exact
matches of title, company, city, deadline and application URL are deduplicated,
including previously published jobs. Existing database records are not deleted.
Near-duplicate and cross-source matching are not implemented. Use a single
running consumer and the same database for
this bot. Each run processes at most 100 updates. Telegram retains
unconsumed updates for up to 24 hours, so continuous scheduling is a future task.
Only the configured intake channel and structured text posts are processed.
Other updates are ignored and malformed intake posts are reported and skipped.

## Status

Demo and CSV ingestion, SQLite storage, and test-channel publishing work.
Telegram intake is implemented and covered by automated tests; live
intake needs verification against the configured private channels.
Third-party sources require source-specific integration and review of
their reuse terms. Scheduling, monitoring and deployment are planned.

## Stack

Python, Requests, SQLite, Telegram Bot API, unittest.
