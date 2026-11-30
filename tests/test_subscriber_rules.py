from datetime import date

from mailroom import checks, commands, subscribers

DATA: str = "data/subscribers.csv"
NEW_SIGNUPS: str = "data/new-signups.csv"
DATE_FORMATS: str = "tests/data/date-formats.csv"
RUN_DATE: date = date(2026, 12, 1)


def model_reasons(first_name: str, path: str = NEW_SIGNUPS) -> list[str]:
    for result in subscribers.check_subscribers(path):
        if isinstance(result, subscribers.Rejected):
            if result.name.startswith(f"{first_name} "):
                return result.reasons
        elif result.first_name == first_name:
            return []
    raise LookupError(first_name)


def line_for(first_name: str, path: str = NEW_SIGNUPS) -> str:
    lines = commands.import_report(path, RUN_DATE)
    return next(line for line in lines if f": {first_name} " in line)


# The model: shape only (your predictions)


def test_the_model_accepts_maria() -> None:
    assert model_reasons("Maria") == []


def test_the_model_rejects_omar_for_his_email() -> None:
    assert model_reasons("Omar")[0].startswith("email: ")


def test_the_model_rejects_lena_for_her_consent() -> None:
    assert model_reasons("Lena")[0].startswith("consent: ")


def test_the_model_rejects_kofi_for_his_group() -> None:
    assert model_reasons("Kofi")[0].startswith("group: ")


def test_the_model_rejects_hana_for_her_joined_on_date() -> None:
    assert model_reasons("Hana")[0].startswith("joined_on: ")


def test_the_model_accepts_sara() -> None:
    assert model_reasons("Sara") == []


def test_the_model_accepts_tom() -> None:
    assert model_reasons("Tom") == []


def test_the_model_accepts_ines() -> None:
    assert model_reasons("Ines") == []


def test_the_model_accepts_joined_on_as_yyyy_mm_dd() -> None:
    assert model_reasons("Plain", DATE_FORMATS) == []


def test_the_model_rejects_joined_on_as_a_timestamp() -> None:
    assert model_reasons("Stamp", DATE_FORMATS)[0].startswith("joined_on: ")


def test_the_model_rejects_joined_on_with_a_time_part() -> None:
    assert model_reasons("Clock", DATE_FORMATS)[0].startswith("joined_on: ")


def test_the_model_accepts_every_current_subscriber() -> None:
    assert len(subscribers.read_subscribers(DATA)) == 24


# Our rules: @softechnix.com, and not after the run date


def test_sara_is_rejected_because_gmail_is_not_softechnix() -> None:
    assert line_for("Sara") == (
        "rejected: Sara Ali: email: 'sara.ali@gmail.com' is not at @softechnix.com"
    )


def test_tom_is_rejected_for_joining_after_the_run_date() -> None:
    assert "joined_on: 2027-01-15 is after the run date 2026-12-01" in line_for("Tom")


def test_softechnix_address_joined_on_the_run_date_passes_our_rules() -> None:
    member = subscribers.Subscriber(
        first_name="New",
        last_name="Member",
        email="new.member@softechnix.com",
        group="tea-curious",
        joined_on=RUN_DATE,
        consent="waitlist form",
    )
    assert checks.subscriber_problems(member, RUN_DATE) == []


def test_every_current_subscriber_is_rejected_for_the_email_domain() -> None:
    lines = commands.import_report(DATA, RUN_DATE)
    assert len(lines) == 24
    assert all("is not at @softechnix.com" in line for line in lines)
    assert all(line.startswith("rejected: ") for line in lines)
