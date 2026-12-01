import pytest

from mailroom import commands

NEW_SIGNUPS: str = "data/new-signups.csv"
STRICT: str = "tests/data/strict.csv"
RUN_DATE: str = "2026-12-01"


def strict_output(path: str, capsys: pytest.CaptureFixture[str]) -> str:
    with pytest.raises(SystemExit):
        commands.main(["import", "--strict", path, RUN_DATE])
    return capsys.readouterr().out


def test_strict_import_of_new_signups_prints_only_the_row_2_problem(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert strict_output(NEW_SIGNUPS, capsys) == (
        "row 2: email: 'maria.lopez@example.com' is not at @softechnix.com\n"
    )


def test_strict_import_prints_accepted_rows_before_the_first_problem(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert strict_output(STRICT, capsys) == (
        "accepted: Good One\n"
        "row 3: consent: String should have at least 1 character\n"
    )


def test_strict_import_shows_nothing_after_the_first_problem(
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = strict_output(STRICT, capsys)
    assert "Good Two" not in out
    assert "row 5" not in out


def test_strict_import_with_a_problem_exits_1() -> None:
    with pytest.raises(SystemExit) as stopped:
        commands.main(["import", "--strict", STRICT, RUN_DATE])
    assert stopped.value.code == 1


def test_strict_after_the_file_shows_usage_and_exits_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as stopped:
        commands.main(["import", STRICT, RUN_DATE, "--strict"])
    assert stopped.value.code == 1
    assert capsys.readouterr().out.startswith("Usage:")
