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


@dataclass
class Rejected:
    name: str
    reasons: list[str]


def _read_rows(path: str) -> list[dict[str, Any]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _check_row(row: dict[str, Any]) -> Subscriber | Rejected:
    try:
        return Subscriber.model_validate(row)
    except ValidationError as error:
        name = f"{row.get('first_name', '')} {row.get('last_name', '')}"
        reasons = [
            f"{'.'.join(str(part) for part in detail['loc'])}: {detail['msg']}"
            for detail in error.errors()
        ]
        return Rejected(name, reasons)


def check_subscribers(path: str) -> list[Subscriber | Rejected]:
    return [_check_row(row) for row in _read_rows(path)]


def read_subscribers(path: str) -> list[Subscriber]:
    return [Subscriber.model_validate(row) for row in _read_rows(path)]


def count_total(path: str) -> int:
    return len(read_subscribers(path))


def count_by_group(path: str) -> dict[str, int]:
    return dict(Counter(s.group for s in read_subscribers(path)))


def count_subscribers(path: str) -> dict[str, int | dict[str, int]]:
    return {"total": count_total(path), "groups": count_by_group(path)}
