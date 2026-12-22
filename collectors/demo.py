from datetime import date, timedelta


def collect_demo_jobs():
    today = date.today()

    active_job = (
        "demo", "001", "Data Analyst",
        "Example Company", "Tehran",
        (today + timedelta(days=7)).isoformat(),
        None
    )

    expired_job = (
        "demo", "002", "Marketing Specialist",
        "Test Company", "Tehran",
        (today - timedelta(days=7)).isoformat(),
        None
    )

    return [active_job, active_job, expired_job]