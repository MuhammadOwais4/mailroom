from datetime import date

from mailroom.subscribers import Subscriber

OUR_DOMAIN: str = "softechnix.com"


def subscriber_problems(subscriber: Subscriber, run_date: date) -> list[str]:
    problems: list[str] = []
    if not subscriber.email.endswith(f"@{OUR_DOMAIN}"):
        problems.append(f"email: {subscriber.email!r} is not at @{OUR_DOMAIN}")
    if subscriber.joined_on > run_date:
        problems.append(
            f"joined_on: {subscriber.joined_on.isoformat()} "
            f"is after the run date {run_date.isoformat()}"
        )
    return problems
