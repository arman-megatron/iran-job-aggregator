import csv
from datetime import date
from urllib.parse import urlparse


def collect_csv_jobs(file_path):
    jobs = []

    required_fields = {
        "source_id", "title", "company", "city",
        "expires_at", "application_url"
    }

    with open(file_path, encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        if not required_fields.issubset(reader.fieldnames or []):
            raise ValueError("CSV file is missing required columns.")

        for line_number, row in enumerate(reader, start=2):

            for field in required_fields:
                row[field] = (row[field] or "").strip()

                if not row[field]:
                    raise ValueError(
                        f"Row {line_number}: Missing {field}"
                    )

            try:
                expiry = date.fromisoformat(
                    row["expires_at"]
                ).isoformat()
            except ValueError:
                raise ValueError(
                    f"Row {line_number}: Invalid expiry date"
                ) from None

            url = urlparse(row["application_url"])

            if url.scheme not in ("http", "https") or not url.netloc:
                raise ValueError(
                    f"Row {line_number}: Invalid application URL"
                )

            jobs.append((
                "direct",
                row["source_id"],
                row["title"],
                row["company"],
                row["city"],
                expiry,
                row["application_url"]
            ))

    return jobs