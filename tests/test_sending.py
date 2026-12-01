import json
from pathlib import Path

import pytest

from mailroom import commands
from mailroom.plan import Entry
from mailroom.send import Settings, email_request
from tests.fake_server import FakeServer

ISSUE: str = "issues/issue-01.md"
RUN_DATE: str = "2026-12-07"
OUTSIDE: str = "tests/data/outside.csv"
LOCAL: str = "http://localhost:4000"
KEY: str = "re_test_key"
NEWSLETTER: str = "newsletter@softechnix.com"
ENTRY: Entry = Entry(
    to="ayesha.khan@example.com", subject="Hi", text="Hi Ayesha", key="issue-01/ayesha.khan@example.com"
)
SETTINGS: Settings = Settings(api_url=LOCAL, api_key=KEY)


def send(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: FakeServer,
    api_url: str | None = LOCAL,
    key: str | None = KEY,
) -> int | str | None:
    """Run `send` against a fake server: nothing goes over the network."""
    monkeypatch.setattr(commands, "PLAN_FILE", str(tmp_path / "outbox" / "plan.json"))
    monkeypatch.setattr(commands, "make_client", server.client)
    for name, value in [("RESEND_API_URL", api_url), ("RESEND_API_KEY", key)]:
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    try:
        commands.main(["send", ISSUE, "--run-date", RUN_DATE])
    except SystemExit as stopped:
        return stopped.code
    return 0


# The request: method, address, headers, body


def test_email_request_is_a_post_to_emails() -> None:
    request = email_request(ENTRY, SETTINGS, NEWSLETTER)
    assert request.method == "POST"
    assert request.url == "http://localhost:4000/emails"


def test_email_request_carries_the_key_in_the_authorization_header() -> None:
    request = email_request(ENTRY, SETTINGS, NEWSLETTER)
    assert request.headers["Authorization"] == "Bearer re_test_key"


def test_email_request_says_its_body_is_json() -> None:
    request = email_request(ENTRY, SETTINGS, NEWSLETTER)
    assert request.headers["Content-Type"] == "application/json"


def test_email_request_body_is_from_to_subject_and_text() -> None:
    request = email_request(ENTRY, SETTINGS, NEWSLETTER)
    assert json.loads(request.body) == {
        "from": "newsletter@softechnix.com",
        "to": ["ayesha.khan@example.com"],
        "subject": "Hi",
        "text": "Hi Ayesha",
    }


# Sending the plan to localhost


def test_send_sends_one_request_per_subscriber(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer()
    assert send(tmp_path, monkeypatch, server) == 0
    assert len(server.requests) == 24
    assert str(server.requests[0].url) == "http://localhost:4000/emails"


def test_send_to_ayesha_is_from_newsletter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer()
    send(tmp_path, monkeypatch, server)
    bodies = [json.loads(request.content) for request in server.requests]
    to_ayesha = [body for body in bodies if body["to"] == ["ayesha.khan@example.com"]]
    assert [body["from"] for body in to_ayesha] == [NEWSLETTER]


def test_send_without_a_key_uses_re_practice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer()
    send(tmp_path, monkeypatch, server, key=None)
    assert server.requests[0].headers["Authorization"] == "Bearer re_practice"


def test_send_without_an_address_uses_localhost_4000(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer()
    send(tmp_path, monkeypatch, server, api_url=None)
    assert str(server.requests[0].url) == "http://localhost:4000/emails"


def test_send_with_an_empty_key_exits_2_and_sends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer()
    assert send(tmp_path, monkeypatch, server, key="  ") == 2
    assert server.requests == []


# Guard 1: localhost only, no way around it


def test_send_to_a_real_address_exits_2_and_sends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeServer()
    assert send(tmp_path, monkeypatch, server, api_url="https://api.resend.com") == 2
    assert server.requests == []


def test_a_stopped_send_writes_no_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send(tmp_path, monkeypatch, FakeServer(), api_url="https://api.resend.com")
    assert not (tmp_path / "outbox" / "plan.json").exists()


def test_send_with_live_is_not_a_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        commands.main(["send", ISSUE, "--run-date", RUN_DATE, "--live"])
    assert capsys.readouterr().out.startswith("Usage:")


# Guard 2: every recipient is checked before the first email goes


def test_send_with_one_recipient_outside_example_or_resend_dev_sends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands, "SUBSCRIBERS", OUTSIDE)
    server = FakeServer()
    assert send(tmp_path, monkeypatch, server) == 2
    assert server.requests == []
    assert capsys.readouterr().out.splitlines()[-1] == (
        "zara.ahmed@softechnix.com is not at @example.com or @resend.dev, "
        "so nothing was sent."
    )
