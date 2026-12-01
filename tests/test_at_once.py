from collections.abc import Iterator
from pathlib import Path

import pytest

from mailroom import commands, send
from mailroom.plan import Plan
from tests.fake_server import FakeServer
from tests.test_failures import last_line, run

ISSUE: str = "issues/issue-01.md"
LOCAL: str = "http://localhost:4000"
AYESHA: str = "ayesha.khan@example.com"


def send_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, server: FakeServer, *options: str
) -> int | str | None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    monkeypatch.setattr(commands, "make_async_client", server.async_client)
    return run(["send", ISSUE, "--run-date", "2026-12-07", *options], monkeypatch, server)


def planned(tmp_path: Path) -> list[str]:
    plan_text = (tmp_path / "outbox" / "plan.json").read_text(encoding="utf-8")
    return [entry.to for entry in Plan.model_validate_json(plan_text).entries]


def sent_lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return [line for line in capsys.readouterr().out.splitlines() if line.startswith("sent: ")]


def no_wait(seconds: float) -> None:
    pass


# --latency: one by one, waiting before each request


def test_latency_sends_one_by_one_and_waits_before_each_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer()
    waits: list[tuple[float, int]] = []  # (seconds, requests the server had seen by then)

    def record(seconds: float) -> None:
        waits.append((seconds, len(server.requests)))

    monkeypatch.setattr(send, "pause", record)
    assert send_plan(tmp_path, monkeypatch, server, "--latency", "0.3") == 0
    assert server.most_at_once == 1
    assert waits == [(0.3, n) for n in range(24)]


def test_latency_prints_the_time_it_took(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    readings: Iterator[float] = iter([100.0, 107.24])
    monkeypatch.setattr(commands, "clock", lambda: next(readings))
    monkeypatch.setattr(send, "pause", no_wait)
    assert send_plan(tmp_path, monkeypatch, FakeServer(), "--latency", "0.3") == 0
    assert last_line(capsys) == f"Sent 24 emails to {LOCAL} in 7.2 seconds"


# --at-once 5: asyncio, never more than 5 at a time, results in the plan's order


def test_at_once_5_never_runs_more_than_5_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer(delay=0.02)
    assert send_plan(tmp_path, monkeypatch, server, "--latency", "0.01", "--at-once", "5") == 0
    assert len(server.requests) == 24
    assert server.most_at_once <= 5


def test_at_once_5_really_runs_5_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer(delay=0.02)
    send_plan(tmp_path, monkeypatch, server, "--latency", "0.01", "--at-once", "5")
    assert server.most_at_once == 5


def test_at_once_keeps_the_plan_order_even_when_emails_finish_out_of_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(delay=0.01, first_delay=0.2)  # Ayesha's email finishes last
    assert send_plan(tmp_path, monkeypatch, server, "--at-once", "5") == 0
    assert server.finished[-1] == AYESHA
    lines = sent_lines(capsys)
    assert [line.split()[1] for line in lines] == planned(tmp_path)
    assert lines[0] == f"sent: {AYESHA} (email-1)"


def test_at_once_prints_the_time_it_took(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    readings: Iterator[float] = iter([100.0, 101.53])
    monkeypatch.setattr(commands, "clock", lambda: next(readings))
    assert send_plan(tmp_path, monkeypatch, FakeServer(), "--at-once", "5") == 0
    assert last_line(capsys) == f"Sent 24 emails to {LOCAL} in 1.5 seconds"


def test_at_once_after_a_failure_the_ones_in_flight_finish_and_no_more_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(fail_after=9, delay=0.05)  # the 10th to arrive fails at once
    assert send_plan(tmp_path, monkeypatch, server, "--latency", "0.01", "--at-once", "5") == 2
    assert len(server.requests) == 12  # 9 good, 3 tries of the 10th
    out = capsys.readouterr().out.splitlines()
    assert len([line for line in out if line.startswith("sent: ")]) == 9
    assert out[-1] == (
        f"{LOCAL}/emails had a problem of its own "
        "(500: Internal server error). Gave up after 3 tries. 9 of 24 emails were sent."
    )


# Values that do not fit: one sentence, exit 1, nothing sent


def test_a_latency_that_is_not_a_number_sends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer()
    assert send_plan(tmp_path, monkeypatch, server, "--latency", "soon") == 1
    assert server.requests == []
    assert last_line(capsys) == "--latency 'soon' is not a number of seconds, 0 or more"


def test_at_once_0_sends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer()
    assert send_plan(tmp_path, monkeypatch, server, "--at-once", "0") == 1
    assert server.requests == []
    assert last_line(capsys) == "--at-once '0' is not a whole number, 1 or more"
