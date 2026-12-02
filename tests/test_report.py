from pathlib import Path

import pytest

from mailroom import commands
from mailroom.report import SentLog
from tests.fake_server import FakeServer

ISSUE: str = "issues/issue-01.md"
RUN_DATE: str = "2026-12-07"
LOCAL: str = "http://localhost:4000"


def run(args: list[str]) -> int | str | None:
    try:
        commands.main(args)
    except SystemExit as stopped:
        return stopped.code
    return 0


def send_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, server: FakeServer) -> None:
    """Send issue-01 to all 24 subscribers against a fake server."""
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    monkeypatch.setattr(commands, "make_client", server.client)
    monkeypatch.setenv("RESEND_API_URL", LOCAL)
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    run(["send", ISSUE, "--run-date", RUN_DATE])


def sent_log(tmp_path: Path) -> SentLog:
    text = (tmp_path / "outbox" / "sent.json").read_text(encoding="utf-8")
    return SentLog.model_validate_json(text)


def test_send_writes_each_emails_id_recipient_and_status_to_sent_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_all(tmp_path, monkeypatch, FakeServer())
    emails = sent_log(tmp_path).emails
    assert len(emails) == 24
    assert (emails[0].id, emails[0].to, emails[0].status) == (
        "email-1",
        "ayesha.khan@example.com",
        "sent",
    )


def test_report_after_a_send_to_all_24_says_8_per_group_and_no_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    send_all(tmp_path, monkeypatch, FakeServer())
    capsys.readouterr()  # forget what send printed
    assert run(["report"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "daily-drinkers: 8",
        "gift-buyers: 8",
        "tea-curious: 8",
        "No failures.",
    ]


def test_report_after_a_send_that_stopped_lists_the_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(fail_after=5)  # the 6th email gets a 500 every try
    send_all(tmp_path, monkeypatch, server)
    sixth = sent_log(tmp_path).emails[5]
    capsys.readouterr()
    run(["report"])
    assert capsys.readouterr().out.splitlines()[-1] == f"failed: {sixth.to}"
    assert sixth.status == "failed"


def test_report_without_sent_json_exits_2_in_one_sentence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    assert run(["report"]) == 2
    sent = tmp_path / "outbox" / "sent.json"
    assert capsys.readouterr().out.splitlines() == [f"There is no file at {sent}."]
