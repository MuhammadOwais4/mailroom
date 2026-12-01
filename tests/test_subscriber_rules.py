from datetime import date

from mailroom import checks, subscribers

DATA: str = "data/subscribers.csv"
NEW_SIGNUPS: str = "data/new-signups.csv"
DATE_FORMATS: str = "tests/data/date-formats.csv"
RUN_DATE: date = date(2026, 12, 1)


def model_fields_on_row(row: int, path: str = NEW_SIGNUPS) -> list[str]:
    report = subscribers.read_subscribers(path)
    return [problem.field for problem in report.problems if problem.row == row]


def import_problems_on_row(row: int, path: str = NEW_SIGNUPS) -> list[str]:
    report = checks.check_import(path, RUN_DATE)
    return [str(problem) for problem in report.problems if problem.row == row]


# The model: shape only (your predictions). Row 1 is the header.


def test_the_model_accepts_maria_on_row_2() -> None:
    assert model_fields_on_row(2) == []


def test_the_model_rejects_omar_on_row_3_for_his_email() -> None:
    assert model_fields_on_row(3) == ["email"]


def test_the_model_rejects_lena_on_row_4_for_her_consent() -> None:
    assert model_fields_on_row(4) == ["consent"]


def test_the_model_rejects_kofi_on_row_5_for_his_group() -> None:
    assert model_fields_on_row(5) == ["group"]


def test_the_model_rejects_hana_on_row_6_for_her_joined_on_date() -> None:
    assert model_fields_on_row(6) == ["joined_on"]


def test_the_model_accepts_sara_on_row_7() -> None:
    assert model_fields_on_row(7) == []


def test_the_model_accepts_tom_on_row_8() -> None:
    assert model_fields_on_row(8) == []


def test_the_model_accepts_ines_on_row_9() -> None:
    assert model_fields_on_row(9) == []


def test_the_model_accepts_joined_on_as_yyyy_mm_dd() -> None:
    assert model_fields_on_row(2, DATE_FORMATS) == []


def test_the_model_rejects_joined_on_as_a_timestamp() -> None:
    assert model_fields_on_row(3, DATE_FORMATS) == ["joined_on"]


def test_the_model_rejects_joined_on_with_a_time_part() -> None:
    assert model_fields_on_row(4, DATE_FORMATS) == ["joined_on"]


def test_the_model_accepts_every_current_subscriber() -> None:
    report = subscribers.read_subscribers(DATA)
    assert len(report.subscribers) == 24
    assert report.problems == []


# Our rules: @softechnix.com, and not after the run date


def test_sara_is_rejected_because_gmail_is_not_softechnix() -> None:
    assert import_problems_on_row(7) == [
        "row 7: email: 'sara.ali@gmail.com' is not at @softechnix.com"
    ]


def test_tom_is_rejected_for_joining_after_the_run_date() -> None:
    assert (
        "row 8: joined_on: 2027-01-15 is after the run date 2026-12-01"
        in import_problems_on_row(8)
    )


def test_softechnix_address_joined_on_the_run_date_passes_our_rules() -> None:
    member = subscribers.Subscriber(
        first_name="New",
        last_name="Member",
        email="new.member@softechnix.com",
        group="tea-curious",
        joined_on=RUN_DATE,
        consent="waitlist form",
    )
    assert checks.subscriber_problems(2, member, RUN_DATE) == []


def test_every_current_subscriber_is_rejected_for_the_email_domain() -> None:
    report = checks.check_import(DATA, RUN_DATE)
    assert report.subscribers == {}
    assert len(report.problems) == 24
    assert all(problem.field == "email" for problem in report.problems)
