from pathlib import Path

import pytest

from mailroom import commands, send
from mailroom.plan import Plan
from tests.fake_server import FakeServer
from tests.test_failures import last_line, run, send_one

ISSUE: str = "issues/issue-01.md"
EMAILS: str = "http://localhost:4000/emails"
AYESHA_KEY: str = "issue-01/ayesha.khan@example.com"


def record_waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    waits: list[float] = []

    def record(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(send, "pause", record)
    return waits


def send_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, server: FakeServer, *options: str
) -> int | str | None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    monkeypatch.setattr(commands, "make_async_client", server.async_client)
    monkeypatch.setattr(commands, "make_sdk_client", server.sdk_client)
    return run(["send", ISSUE, "--run-date", "2026-12-07", *options], monkeypatch, server)


# Retried: what can succeed later. At most 3 tries, waiting longer each time.


def test_a_500_is_tried_3_times_with_growing_waits(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    waits = record_waits(monkeypatch)
    server = FakeServer(post_status=500, error_message="Internal server error")
    assert send_one(monkeypatch, server) == 2
    assert server.tries == 3
    assert waits == [1.0, 2.0]
    assert last_line(capsys) == (
        f"{EMAILS} had a problem of its own (500: Internal server error). "
        "Gave up after 3 tries."
    )


def test_a_429_is_tried_3_times(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeServer(post_status=429, error_message="Too many requests")
    send_one(monkeypatch, server)
    assert server.tries == 3


def test_a_timeout_is_tried_3_times(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(slow=True)
    assert send_one(monkeypatch, server) == 2
    assert server.tries == 3
    assert last_line(capsys) == (
        f"{EMAILS} did not answer within 10 seconds. Gave up after 3 tries."
    )


def test_no_connection_is_tried_3_times(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(down=True)
    assert send_one(monkeypatch, server) == 2
    assert server.tries == 3
    assert last_line(capsys) == f"Could not reach {EMAILS}. Gave up after 3 tries."


def test_a_500_that_recovers_sends_the_email_once_with_the_same_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    waits = record_waits(monkeypatch)
    server = FakeServer(fail_first=1)
    assert send_one(monkeypatch, server) == 0
    posts = [r for r in server.requests if r.method == "POST"]
    assert len(posts) == 2
    assert {r.headers["Idempotency-Key"] for r in posts} == {"issue-01/delivered@resend.dev"}
    assert waits == [1.0]
    assert "id: email-2" in capsys.readouterr().out


# Never retried: any other 4xx


def test_no_4xx_except_429_is_ever_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    waits = record_waits(monkeypatch)
    for status in [400, 401, 403, 404, 409, 418, 422]:
        server = FakeServer(post_status=status)
        send_one(monkeypatch, server)
        assert (status, server.tries) == (status, 1)
    assert waits == []


def test_a_409_says_what_the_server_answered_and_is_not_retried(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    message = "The idempotency key was used with a different request"
    server = FakeServer(post_status=409, error_message=message)
    assert send_one(monkeypatch, server) == 2
    assert server.tries == 1
    assert last_line(capsys) == f"{EMAILS} answered 409: {message}."


# Each way of sending retries the same way


def test_one_by_one_gives_up_on_an_email_after_3_tries_and_sends_no_more(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(fail_after=9)
    assert send_plan(tmp_path, monkeypatch, server) == 2
    assert server.tries == 12  # 9 good, then 3 tries of the 10th
    assert last_line(capsys) == (
        f"{EMAILS} had a problem of its own (500: Internal server error). "
        "Gave up after 3 tries. 9 of 24 emails were sent."
    )


def test_at_once_retries_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(fail_first=3)
    assert send_plan(tmp_path, monkeypatch, server, "--at-once", "5") == 0
    assert server.tries == 27  # 3 failures retried, 24 emails sent
    assert last_line(capsys).startswith("Sent 24 emails")


def test_via_sdk_retries_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(fail_first=2)
    assert send_plan(tmp_path, monkeypatch, server, "--via", "sdk") == 0
    assert server.tries == 26
    assert last_line(capsys).startswith("Sent 24 emails")


# Every send has an idempotency key made from the issue and the recipient


def test_each_plan_entry_has_a_key_from_the_issue_and_the_recipient(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    run(["send", ISSUE, "--dry-run", "--run-date", "2026-12-07"], monkeypatch, FakeServer())
    plan = Plan.model_validate_json((tmp_path / "outbox" / "plan.json").read_text("utf-8"))
    assert plan.entries[0].key == AYESHA_KEY
    assert [e.key for e in plan.entries] == [f"issue-01/{e.to}" for e in plan.entries]


def test_every_way_of_sending_sends_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for options in [[], ["--at-once", "5"], ["--via", "sdk"]]:
        server = FakeServer()
        send_plan(tmp_path, monkeypatch, server, *options)
        keys = sorted(r.headers["Idempotency-Key"] for r in server.requests)
        assert (options, len(set(keys))) == (options, 24)
        assert (options, AYESHA_KEY in keys) == (options, True)


def test_send_one_sends_a_key_from_the_issue_and_the_recipient(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer()
    send_one(monkeypatch, server)
    assert server.requests[0].headers["Idempotency-Key"] == "issue-01/delivered@resend.dev"
