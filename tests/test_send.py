from datetime import date
from pathlib import Path

import pytest

from mailroom import commands
from mailroom.plan import Plan

ROOT: Path = Path(__file__).resolve().parent.parent
ISSUE: str = "issues/issue-01.md"
BAD_ISSUE: str = "tests/data/bad-issue.md"
MISSING_ISSUE: str = "issues/no-such-issue.md"
RUN_DATE: str = "2026-12-07"


def send_dry_run(
    issue: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> int | str | None:
    # write the plan in a temporary folder, never in the project's outbox/
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    try:
        commands.main(["send", issue, "--dry-run", "--run-date", RUN_DATE])
    except SystemExit as stopped:
        return stopped.code
    return 0


def written_plan(tmp_path: Path) -> Plan:
    text = (tmp_path / "outbox" / "plan.json").read_text(encoding="utf-8")
    return Plan.model_validate_json(text)


# A good issue: the plan is written


def test_send_dry_run_writes_24_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(ISSUE, tmp_path, monkeypatch)
    assert len(written_plan(tmp_path).entries) == 24


def test_send_dry_run_first_entry_is_to_ayesha(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(ISSUE, tmp_path, monkeypatch)
    assert written_plan(tmp_path).entries[0].to == "ayesha.khan@example.com"


def test_send_dry_run_first_entry_says_hi_ayesha(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(ISSUE, tmp_path, monkeypatch)
    assert "Hi Ayesha" in written_plan(tmp_path).entries[0].text


def test_send_dry_run_entry_has_the_issue_subject(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(ISSUE, tmp_path, monkeypatch)
    assert written_plan(tmp_path).entries[0].subject == "The Steep Club opens Monday"


def test_send_dry_run_fills_the_company_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(ISSUE, tmp_path, monkeypatch)
    text = written_plan(tmp_path).entries[0].text
    assert "12 Leaf Lane, Portland, OR 97201" in text


def test_send_dry_run_fills_the_unsubscribe_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(ISSUE, tmp_path, monkeypatch)
    text = written_plan(tmp_path).entries[0].text
    assert "Unsubscribe: https://kettlebird.example/unsubscribe" in text


def test_send_dry_run_leaves_no_placeholder_in_any_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(ISSUE, tmp_path, monkeypatch)
    for entry in written_plan(tmp_path).entries:
        assert "{{" not in entry.subject
        assert "{{" not in entry.text


def test_send_dry_run_plan_has_the_run_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(ISSUE, tmp_path, monkeypatch)
    assert written_plan(tmp_path).run_date == date(2026, 12, 7)


def test_send_dry_run_with_a_good_issue_exits_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert send_dry_run(ISSUE, tmp_path, monkeypatch) == 0


# The issue is checked first: a failing issue writes no plan


def test_an_issue_that_fails_the_check_writes_no_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_dry_run(BAD_ISSUE, tmp_path, monkeypatch)
    assert not (tmp_path / "outbox" / "plan.json").exists()


def test_an_issue_that_fails_the_check_prints_its_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    send_dry_run(BAD_ISSUE, tmp_path, monkeypatch)
    assert capsys.readouterr().out == "issue: line 1 must start with 'Subject: '\n"


def test_an_issue_that_fails_the_check_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert send_dry_run(BAD_ISSUE, tmp_path, monkeypatch) == 1


def test_a_missing_issue_is_one_plain_sentence_and_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert send_dry_run(MISSING_ISSUE, tmp_path, monkeypatch) == 2
    assert capsys.readouterr().out == f"There is no file at {MISSING_ISSUE}.\n"


# outbox/ stays out of git


def test_outbox_is_in_gitignore() -> None:
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "outbox/" in lines
