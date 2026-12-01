import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from mailroom import commands
from tests.fake_server import FakeServer
from tests.test_failures import last_line, run

ISSUE: str = "issues/issue-01.md"
LOCAL: str = "http://localhost:4000"


def send_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: FakeServer,
    *options: str,
    api_url: str | None = None,
) -> int | str | None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    monkeypatch.setattr(commands, "make_sdk_client", server.sdk_client)
    readings: Iterator[float] = iter([100.0, 102.34])
    monkeypatch.setattr(commands, "clock", lambda: next(readings))
    args = ["send", ISSUE, "--run-date", "2026-12-07", *options]
    return run(args, monkeypatch, server, api_url)


# The same send, through the resend package


def test_via_sdk_sends_one_post_per_subscriber_to_resend_api_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer()
    assert send_plan(tmp_path, monkeypatch, server, "--via", "sdk") == 0
    assert [r.method for r in server.requests] == ["POST"] * 24
    assert {str(r.url) for r in server.requests} == {f"{LOCAL}/emails"}


def test_via_sdk_sends_the_same_request_body_and_key_as_httpx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    by_httpx, by_sdk = FakeServer(), FakeServer()
    send_plan(tmp_path, monkeypatch, by_httpx)
    send_plan(tmp_path, monkeypatch, by_sdk, "--via", "sdk")
    assert [json.loads(r.content) for r in by_sdk.requests] == [
        json.loads(r.content) for r in by_httpx.requests
    ]
    assert by_sdk.requests[0].headers["Authorization"] == "Bearer re_practice"


def test_via_sdk_prints_exactly_what_httpx_prints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    send_plan(tmp_path, monkeypatch, FakeServer())
    by_httpx = capsys.readouterr().out
    send_plan(tmp_path, monkeypatch, FakeServer(), "--via", "sdk")
    assert capsys.readouterr().out == by_httpx


# The guards still run first


def test_via_sdk_to_a_real_address_sends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer()
    code = send_plan(
        tmp_path, monkeypatch, server, "--via", "sdk", api_url="https://api.resend.com"
    )
    assert (code, server.requests) == (2, [])
    assert last_line(capsys) == (
        "RESEND_API_URL https://api.resend.com is not localhost, so nothing was sent."
    )


# Its errors become the same plain sentences


def test_via_sdk_a_422_is_the_same_sentence_as_httpx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=422, error_message="Missing required field: subject")
    assert send_plan(tmp_path, monkeypatch, server, "--via", "sdk") == 2
    assert len(server.requests) == 1
    assert last_line(capsys) == (
        f"{LOCAL}/emails refused the email (422: Missing required field: subject). "
        "Fix the issue file; sending it again will fail the same way. "
        "0 of 24 emails were sent."
    )


def test_via_sdk_a_server_that_is_not_there_is_the_same_sentence_as_httpx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert send_plan(tmp_path, monkeypatch, FakeServer(down=True), "--via", "sdk") == 2
    assert last_line(capsys) == (
        f"Could not reach {LOCAL}/emails. Gave up after 3 tries. 0 of 24 emails were sent."
    )


def test_via_sdk_stops_halfway_like_httpx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(fail_after=9)
    assert send_plan(tmp_path, monkeypatch, server, "--via", "sdk") == 2
    assert len(server.requests) == 12  # 9 good, 3 tries of the 10th
    assert last_line(capsys) == (
        f"{LOCAL}/emails had a problem of its own (500: Internal server error). "
        "Gave up after 3 tries. 9 of 24 emails were sent."
    )


# What does not fit


def test_via_something_else_is_one_sentence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer()
    assert send_plan(tmp_path, monkeypatch, server, "--via", "carrier-pigeon") == 1
    assert server.requests == []
    assert last_line(capsys) == "--via 'carrier-pigeon' is not httpx or sdk"


def test_via_sdk_with_at_once_is_one_sentence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer()
    assert send_plan(tmp_path, monkeypatch, server, "--via", "sdk", "--at-once", "5") == 1
    assert server.requests == []
    assert last_line(capsys) == "--via sdk sends one by one: leave out --at-once"
