from collections import Counter
from typing import Literal

from pydantic import BaseModel, EmailStr

from mailroom.send import SendReport
from mailroom.subscribers import Group, Subscriber


class Delivery(BaseModel):
    id: str | None  # None: the server never gave this email an id
    to: EmailStr
    status: Literal["sent", "failed"]


class SentLog(BaseModel):
    emails: list[Delivery]  # in the plan's order


def sent_log(report: SendReport) -> SentLog:
    """What the send did to each email it tried. Emails that never started are left out."""
    sent = [Delivery(id=s.id, to=e.to, status="sent") for e, s in report.sent]
    failed = [Delivery(id=None, to=e.to, status="failed") for e, _ in report.failed]
    return SentLog(emails=sent + failed)


def per_group(log: SentLog, subscribers: list[Subscriber]) -> dict[Group, int]:
    """How many emails each group got, groups in alphabetical order."""
    group_of: dict[str, Group] = {s.email.lower(): s.group for s in subscribers}
    got: Counter[Group] = Counter(
        group_of[d.to.lower()]
        for d in log.emails
        if d.status == "sent" and d.to.lower() in group_of
    )
    return {group: got[group] for group in sorted(got)}


def failures(log: SentLog) -> list[str]:
    return [d.to for d in log.emails if d.status == "failed"]
