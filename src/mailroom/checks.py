from datetime import date

from mailroom.subscribers import (
    EMAIL,
    JOINED_ON,
    Problem,
    Subscriber,
    SubscriberReport,
    read_subscribers,
)

OUR_DOMAIN: str = "softechnix.com"


def subscriber_problems(row: int, subscriber: Subscriber, run_date: date) -> list[Problem]:
    problems: list[Problem] = []
    if not subscriber.email.endswith(f"@{OUR_DOMAIN}"):
        problems.append(
            Problem(row, EMAIL, f"{subscriber.email!r} is not at @{OUR_DOMAIN}")
        )
    if subscriber.joined_on > run_date:
        problems.append(
            Problem(
                row,
                JOINED_ON,
                f"{subscriber.joined_on.isoformat()} "
                f"is after the run date {run_date.isoformat()}",
            )
        )
    return problems


def check_import(path: str, run_date: date) -> SubscriberReport:
    read = read_subscribers(path)
    report = SubscriberReport(subscribers={}, problems=list(read.problems))
    for row, subscriber in read.subscribers.items():
        problems = subscriber_problems(row, subscriber, run_date)
        if problems:
            report.problems.extend(problems)
        else:
            report.subscribers[row] = subscriber
    report.problems.sort(key=lambda problem: problem.row)
    return report
