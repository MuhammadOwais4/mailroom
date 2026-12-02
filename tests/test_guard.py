import io
import json
from typing import Any

import pytest

from mailroom import commands

SEND_EMAIL: str = "mcp__resend__send-email"
SEND_BATCH: str = "mcp__resend__send-batch-emails"


def guard(
    monkeypatch: pytest.MonkeyPatch, tool_name: str, tool_input: dict[str, Any]
) -> int | str | None:
    """Run `mailroom guard` the way a Claude Code PreToolUse hook does: the tool call on stdin."""
    call = {"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(call)))
    try:
        commands.main(["guard"])
    except SystemExit as stopped:
        return stopped.code
    return 0


def test_guard_refuses_sara_at_gmail_with_a_reason_and_exits_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert guard(monkeypatch, SEND_EMAIL, {"to": "sara.ali@gmail.com"}) == 2
    assert capsys.readouterr().err == (
        "sara.ali@gmail.com is not at @example.com or @resend.dev, so nothing was sent.\n"
    )


def test_guard_lets_delivered_at_resend_dev_through_with_exit_0(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert guard(monkeypatch, SEND_EMAIL, {"to": ["delivered@resend.dev"]}) == 0
    assert capsys.readouterr().err == ""


def test_guard_lets_another_tool_through_with_exit_0(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert guard(monkeypatch, "Bash", {"command": "echo sara.ali@gmail.com"}) == 0


def test_guard_checks_cc_and_bcc_too(monkeypatch: pytest.MonkeyPatch) -> None:
    to_ok = {"to": "delivered@resend.dev", "cc": ["ok@example.com"], "bcc": "sara.ali@gmail.com"}
    assert guard(monkeypatch, SEND_EMAIL, to_ok) == 2


def test_guard_checks_every_email_in_a_batch(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    batch = {
        "emails": [
            {"to": "delivered@resend.dev"},
            {"to": ["ok@example.com"], "cc": "sara.ali@gmail.com"},
        ]
    }
    assert guard(monkeypatch, SEND_BATCH, batch) == 2
    assert "sara.ali@gmail.com" in capsys.readouterr().err


def test_guard_names_every_address_that_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    guard(monkeypatch, SEND_EMAIL, {"to": ["sara.ali@gmail.com", "zara@softechnix.com"]})
    assert capsys.readouterr().err.splitlines() == [
        "sara.ali@gmail.com is not at @example.com or @resend.dev, so nothing was sent.",
        "zara@softechnix.com is not at @example.com or @resend.dev, so nothing was sent.",
    ]


def test_guard_refuses_a_tool_call_it_cannot_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    with pytest.raises(SystemExit) as stopped:
        commands.main(["guard"])
    assert stopped.value.code == 2
    assert capsys.readouterr().err == "The guard could not read the tool call, so nothing was sent.\n"
