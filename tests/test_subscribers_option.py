from pathlib import Path

import pytest

from mailroom import commands
from mailroom.report import Delivery, SentLog

OUTSIDE: str = "tests/data/outside.csv"  # good.one@example.com (tea-curious), zara.ahmed@softechnix.com
ISSUE: str = "issues/issue-01.md"
RUN_DATE: str = "2026-12-07"


def run(args: list[str]) -> int | str | None:
    try:
        commands.main(args)
    except SystemExit as stopped:
        return stopped.code
    return 0


def test_subscribers_reads_the_file_given_with_subscribers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(["subscribers", "--subscribers", OUTSIDE]) == 0
    assert capsys.readouterr().out.splitlines() == ["Total: 2", "gift-buyers: 1", "tea-curious: 1"]


def test_dry_run_plans_one_email_per_row_of_the_file_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    args = ["send", ISSUE, "--dry-run", "--run-date", RUN_DATE, "--subscribers", OUTSIDE]
    assert run(args) == 0
    assert capsys.readouterr().out.splitlines()[-1].startswith("Planned 2 emails")


def test_send_with_subscribers_still_runs_the_recipient_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    monkeypatch.setenv("RESEND_API_URL", "http://localhost:4000")
    assert run(["send", ISSUE, "--run-date", RUN_DATE, "--subscribers", OUTSIDE]) == 2
    assert capsys.readouterr().out.splitlines()[-1] == (
        "zara.ahmed@softechnix.com is not at @example.com or @resend.dev, so nothing was sent."
    )


def test_report_counts_groups_from_the_file_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    (tmp_path / "outbox").mkdir()
    log = SentLog(emails=[Delivery(id="email-1", to="good.one@example.com", status="sent")])
    (tmp_path / "outbox" / "sent.json").write_text(log.model_dump_json(), encoding="utf-8")
    assert run(["report", "--subscribers", OUTSIDE]) == 0
    assert capsys.readouterr().out.splitlines() == ["tea-curious: 1", "No failures."]


def test_subscribers_with_a_missing_file_exits_2_in_one_sentence(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(["subscribers", "--subscribers", "nope.csv"]) == 2
    assert capsys.readouterr().out == "There is no file at nope.csv.\n"


def test_subscribers_without_a_path_is_a_usage_mistake(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(["subscribers", "--subscribers"]) == 1
    assert capsys.readouterr().out.startswith("Usage:")
