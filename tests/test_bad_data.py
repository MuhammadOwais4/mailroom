from datetime import date

import pytest

from mailroom import checks, commands, subscribers

NEW_SIGNUPS: str = "data/new-signups.csv"
MISSING: str = "tests/data/no-such-file.csv"
WRONG_COLUMNS: str = "tests/data/wrong-columns.csv"
RUN_DATE: date = date(2026, 12, 1)


# Reading: bad rows become problems, not a crash


def test_reading_new_signups_gives_4_good_subscribers() -> None:
    assert len(subscribers.read_subscribers(NEW_SIGNUPS).subscribers) == 4


def test_reading_new_signups_gives_4_problems() -> None:
    assert len(subscribers.read_subscribers(NEW_SIGNUPS).problems) == 4


def test_every_reading_problem_has_its_row_and_field() -> None:
    problems = subscribers.read_subscribers(NEW_SIGNUPS).problems
    assert [(problem.row, problem.field) for problem in problems] == [
        (3, "email"),
        (4, "consent"),
        (5, "group"),
        (6, "joined_on"),
    ]


# Importing: the model and our rules together


def test_importing_new_signups_gives_0_good_subscribers() -> None:
    assert checks.check_import(NEW_SIGNUPS, RUN_DATE).subscribers == {}


def test_importing_new_signups_gives_9_problems() -> None:
    assert len(checks.check_import(NEW_SIGNUPS, RUN_DATE).problems) == 9


def test_tom_has_two_problems_on_row_8() -> None:
    problems = checks.check_import(NEW_SIGNUPS, RUN_DATE).problems
    assert [p.field for p in problems if p.row == 8] == ["email", "joined_on"]


# The command: what the user sees, and the exit code


def test_import_prints_all_9_problems_each_with_its_row(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        commands.main(["import", NEW_SIGNUPS, "2026-12-01"])
    lines = capsys.readouterr().out.splitlines()
    assert len([line for line in lines if line.startswith("row ")]) == 9


def test_import_with_problems_exits_1() -> None:
    with pytest.raises(SystemExit) as stopped:
        commands.main(["import", NEW_SIGNUPS, "2026-12-01"])
    assert stopped.value.code == 1


def test_a_missing_file_is_one_plain_sentence(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        commands.main(["import", MISSING, "2026-12-01"])
    assert capsys.readouterr().out == f"There is no file at {MISSING}.\n"


def test_a_missing_file_exits_2() -> None:
    with pytest.raises(SystemExit) as stopped:
        commands.main(["import", MISSING, "2026-12-01"])
    assert stopped.value.code == 2


def test_wrong_columns_is_one_plain_sentence(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        commands.main(["import", WRONG_COLUMNS, "2026-12-01"])
    assert capsys.readouterr().out == (
        f"{WRONG_COLUMNS} has the wrong columns "
        "(missing joined_on; unexpected signup_date).\n"
    )


def test_wrong_columns_exits_2() -> None:
    with pytest.raises(SystemExit) as stopped:
        commands.main(["import", WRONG_COLUMNS, "2026-12-01"])
    assert stopped.value.code == 2
