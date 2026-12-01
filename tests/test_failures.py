from pathlib import Path

import pytest

from mailroom import commands
from tests.fake_server import FakeServer

ISSUE: str = "issues/issue-01.md"
DELIVERED: str = "delivered@resend.dev"


def run(
    args: list[str],
    monkeypatch: pytest.MonkeyPatch,
    server: FakeServer,
    api_url: str | None = None,
) -> int | str | None:
    monkeypatch.setattr(commands, "make_client", server.client)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    if api_url is None:
        monkeypatch.delenv("RESEND_API_URL", raising=False)
    else:
        monkeypatch.setenv("RESEND_API_URL", api_url)
    try:
        commands.main(args)
    except SystemExit as stopped:
        return stopped.code
    return 0


def send_one(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, api_url: str | None = None
) -> int | str | None:
    return run(["send-one", ISSUE, "--to", DELIVERED], monkeypatch, server, api_url)


def last_line(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out.splitlines()[-1]


# Each failure gets its own plain message


def test_an_answer_that_is_not_json_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert send_one(monkeypatch, FakeServer(not_json=True)) == 2
    assert last_line(capsys) == (
        "http://localhost:4000/emails answered something that is not JSON."
    )


def test_a_server_that_does_not_answer_in_time_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert send_one(monkeypatch, FakeServer(slow=True)) == 2
    assert last_line(capsys) == (
        "http://localhost:4000/emails did not answer within 10 seconds. "
        "Gave up after 3 tries."
    )


def test_an_address_without_http_says_so_and_sends_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer()
    assert send_one(monkeypatch, server, api_url="localhost:4000") == 2
    assert server.requests == []
    assert last_line(capsys) == (
        "RESEND_API_URL localhost:4000 does not start with http:// or https://, "
        "so nothing was sent."
    )


def test_a_bulk_send_that_fails_halfway_says_how_many_were_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    server = FakeServer(fail_after=9, delay=0.05)
    assert run(["send", ISSUE, "--run-date", "2026-12-07"], monkeypatch, server) == 2
    assert last_line(capsys) == (
        "http://localhost:4000/emails had a problem of its own "
        "(500: Internal server error). Gave up after 3 tries. "
        "9 of 24 emails were sent."
    )


# A send that gives up stops at that email


def test_a_bulk_send_that_fails_halfway_stops_at_the_failing_email(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    server = FakeServer(fail_after=9, delay=0.05)
    run(["send", ISSUE, "--run-date", "2026-12-07"], monkeypatch, server)
    assert len(server.requests) == 12  # 9 good, 3 tries of the 10th
