from collections.abc import Iterator
from pathlib import Path

import pytest

from mailroom import commands
from tests.fake_server import FakeServer
from tests.test_failures import last_line, run

ISSUE: str = "issues/issue-01.md"


def fake_clock(monkeypatch: pytest.MonkeyPatch, *ticks: float) -> None:
    """Replace the clock: each call gives the next tick."""
    readings: Iterator[float] = iter(ticks)
    monkeypatch.setattr(commands, "clock", lambda: next(readings))


def test_send_says_how_long_it_took(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    fake_clock(monkeypatch, 100.0, 102.34)
    assert run(["send", ISSUE, "--run-date", "2026-12-07"], monkeypatch, FakeServer()) == 0
    assert last_line(capsys) == "Sent 24 emails to http://localhost:4000 in 2.3 seconds"


def test_send_one_reads_no_clock(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_clock(monkeypatch)  # no ticks: any reading would fail the test
    args = ["send-one", ISSUE, "--to", "delivered@resend.dev"]
    assert run(args, monkeypatch, FakeServer()) == 0
