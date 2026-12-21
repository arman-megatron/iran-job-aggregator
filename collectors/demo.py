from datetime import date, timedelta


def collect_demo_jobs():
    today = date.today()

    active_job = (
        "demo", "001", "Data Analyst",
        "Example Company", "Tehran",
        (today + timedelta(days=7)).isoformat()
    )

    expired_job = (
        "demo", "002", "Marketing Specialist",
        "Test Company", "Tehran",
        (today - timedelta(days=7)).isoformat()
    )

    return [active_job, active_job, expired_job]