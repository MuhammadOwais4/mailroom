import csv
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    EmailStr,
    StringConstraints,
    ValidationError,
)

YYYY_MM_DD = re.compile(r"\d{4}-\d{2}-\d{2}")


def _written_yyyy_mm_dd(value: object) -> object:
    if isinstance(value, date):
        return value
    if isinstance(value, str) and YYYY_MM_DD.fullmatch(value):
        return value
    raise ValueError(f"{value!r} is not written YYYY-MM-DD")


Group = Literal["daily-drinkers", "gift-buyers", "tea-curious"]
NotEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
YyyyMmDd = Annotated[date, BeforeValidator(_written_yyyy_mm_dd)]


class Subscriber(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    group: Group
    joined_on: YyyyMmDd
    consent: NotEmpty

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


COLUMNS: list[str] = list(Subscriber.model_fields)
EMAIL: str = "email"
JOINED_ON: str = "joined_on"
FIRST_ROW: int = 2  # row 1 is the header, as in a spreadsheet


@dataclass
class Problem:
    row: int
    field: str
    message: str

    def __str__(self) -> str:
        return f"row {self.row}: {self.field}: {self.message}"


@dataclass
class SubscriberReport:
    subscribers: dict[int, Subscriber]  # keyed by row
    problems: list[Problem]


class CannotRead(Exception):
    """A mistake that stops everything: the message is one plain sentence."""


def _wrong_columns(path: str, found: list[str]) -> str:
    missing = [column for column in COLUMNS if column not in found]
    unexpected = [column for column in found if column not in COLUMNS]
    parts: list[str] = []
    if missing:
        parts.append(f"missing {', '.join(missing)}")
    if unexpected:
        parts.append(f"unexpected {', '.join(unexpected)}")
    return f"{path} has the wrong columns ({'; '.join(parts)})."


def _read_rows(path: str) -> list[dict[str, Any]]:
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            found = list(reader.fieldnames or [])
            if sorted(found) != sorted(COLUMNS):
                raise CannotRead(_wrong_columns(path, found))
            return list(reader)
    except FileNotFoundError:
        raise CannotRead(f"There is no file at {path}.") from None


def _row_problems(row: int, error: ValidationError) -> list[Problem]:
    return [
        Problem(row, ".".join(str(part) for part in detail["loc"]), detail["msg"])
        for detail in error.errors()
    ]


def read_subscribers(path: str) -> SubscriberReport:
    report = SubscriberReport(subscribers={}, problems=[])
    for row, data in enumerate(_read_rows(path), start=FIRST_ROW):
        try:
            report.subscribers[row] = Subscriber.model_validate(data)
        except ValidationError as error:
            report.problems.extend(_row_problems(row, error))
    return report


def count_total(path: str) -> int:
    return len(read_subscribers(path).subscribers)


def count_by_group(path: str) -> dict[str, int]:
    good = read_subscribers(path).subscribers.values()
    return dict(Counter(s.group for s in good))


def count_subscribers(path: str) -> dict[str, int | dict[str, int]]:
    return {"total": count_total(path), "groups": count_by_group(path)}
