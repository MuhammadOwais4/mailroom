from datetime import date

from pydantic import BaseModel, EmailStr

from mailroom.issue import Issue
from mailroom.subscribers import Subscriber, YyyyMmDd

COMPANY_ADDRESS: str = "12 Leaf Lane, Portland, OR 97201"
UNSUBSCRIBE_URL: str = "https://kettlebird.example/unsubscribe"


class Entry(BaseModel):
    to: EmailStr
    subject: str
    text: str
    key: str  # the idempotency key: the same email always gets the same key


class Plan(BaseModel):
    run_date: YyyyMmDd
    entries: list[Entry]


def idempotency_key(issue_name: str, to: str) -> str:
    return f"{issue_name}/{to}"


def make_entry(issue: Issue, issue_name: str, to: str, first_name: str) -> Entry:
    filled = issue.fill(
        {
            "first_name": first_name,
            "company_address": COMPANY_ADDRESS,
            "unsubscribe_url": UNSUBSCRIBE_URL,
        }
    )
    return Entry(
        to=to,
        subject=filled.subject,
        text=filled.body,
        key=idempotency_key(issue_name, to),
    )


def make_plan(
    issue: Issue, issue_name: str, subscribers: list[Subscriber], run_date: date
) -> Plan:
    entries = [make_entry(issue, issue_name, s.email, s.first_name) for s in subscribers]
    return Plan(run_date=run_date, entries=entries)
