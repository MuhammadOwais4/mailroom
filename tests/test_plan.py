from datetime import date

import pytest
from pydantic import ValidationError

from mailroom.plan import Plan

ENTRY: str = (
    '{"to": "ayesha.khan@example.com", "subject": "Hi", "text": "Hello", '
    '"key": "issue-01/ayesha.khan@example.com"}'
)


def plan_json(run_date: str, entry: str = ENTRY) -> str:
    return f'{{"run_date": {run_date}, "entries": [{entry}]}}'


def test_a_plan_with_run_date_as_yyyy_mm_dd_is_read() -> None:
    plan = Plan.model_validate_json(plan_json('"2026-12-07"'))
    assert plan.run_date == date(2026, 12, 7)


def test_a_plan_with_run_date_as_a_number_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate_json(plan_json("1765065600"))


def test_a_plan_with_run_date_with_a_time_part_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate_json(plan_json('"2026-12-07T00:00:00"'))


def test_a_plan_with_run_date_as_day_month_year_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate_json(plan_json('"07/12/2026"'))


def test_a_plan_entry_to_something_not_an_email_is_rejected() -> None:
    entry = '{"to": "ayesha", "subject": "Hi", "text": "Hello"}'
    with pytest.raises(ValidationError):
        Plan.model_validate_json(plan_json('"2026-12-07"', entry))
