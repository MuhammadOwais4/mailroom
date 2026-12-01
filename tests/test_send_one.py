import json

import pytest
from pydantic import ValidationError

from mailroom import commands
from mailroom.send import EmailStatus
from tests.fake_server import FakeServer

ISSUE: str = "issues/issue-01.md"
DELIVERED: str = "delivered@resend.dev"


def send_one(
    monkeypatch: pytest.MonkeyPatch,
    server: FakeServer,
    to: str = DELIVERED,
    api_url: str | None = None,
    key: str | None = None,
) -> int | str | None:
    monkeypatch.setattr(commands, "make_client", server.client)
    for name, value in [("RESEND_API_URL", api_url), ("RESEND_API_KEY", key)]:
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    try:
        commands.main(["send-one", ISSUE, "--to", to])
    except SystemExit as stopped:
        return stopped.code
    return 0


# The request


def test_send_one_posts_to_emails_on_localhost_4000_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer()
    send_one(monkeypatch, server)
    assert server.requests[0].method == "POST"
    assert str(server.requests[0].url) == "http://localhost:4000/emails"


def test_send_one_uses_re_practice_as_the_default_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer()
    send_one(monkeypatch, server)
    assert server.requests[0].headers["Authorization"] == "Bearer re_practice"


def test_send_one_takes_the_address_and_key_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer()
    send_one(monkeypatch, server, api_url="http://127.0.0.1:5000", key="re_other")
    assert str(server.requests[0].url) == "http://127.0.0.1:5000/emails"
    assert server.requests[0].headers["Authorization"] == "Bearer re_other"


def test_send_one_body_is_from_onboarding_to_subject_and_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer()
    send_one(monkeypatch, server)
    body = json.loads(server.requests[0].content)
    assert sorted(body) == ["from", "subject", "text", "to"]
    assert body["from"] == "onboarding@resend.dev"
    assert body["to"] == [DELIVERED]
    assert body["subject"] == "The Steep Club opens Monday"


def test_send_one_text_has_every_placeholder_filled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer()
    send_one(monkeypatch, server)
    text = json.loads(server.requests[0].content)["text"]
    assert "{{" not in text
    assert "12 Leaf Lane, Portland, OR 97201" in text


# What the user sees


def test_send_one_prints_the_status_code_and_the_id(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    send_one(monkeypatch, FakeServer())
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == ["status code: 200", "id: email-1"]


def test_send_one_gets_the_email_back_by_its_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer()
    send_one(monkeypatch, server)
    assert server.requests[1].method == "GET"
    assert str(server.requests[1].url) == "http://localhost:4000/emails/email-1"


def test_send_one_prints_the_status_it_gets_back(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    send_one(monkeypatch, FakeServer())
    assert capsys.readouterr().out.splitlines()[2] == "status: delivered"


def test_send_one_exits_0(monkeypatch: pytest.MonkeyPatch) -> None:
    assert send_one(monkeypatch, FakeServer()) == 0


# Guard 1: localhost only


def test_send_one_refuses_an_address_that_is_not_localhost(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer()
    code = send_one(monkeypatch, server, api_url="https://api.resend.com")
    assert (code, server.requests) == (2, [])
    assert capsys.readouterr().out == (
        "RESEND_API_URL https://api.resend.com is not localhost, so nothing was sent.\n"
    )


# Guard 2: recipients at @example.com or @resend.dev only


def test_send_one_refuses_a_recipient_not_at_example_or_resend_dev(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer()
    code = send_one(monkeypatch, server, to="ayesha@gmail.com")
    assert (code, server.requests) == (2, [])
    assert capsys.readouterr().out == (
        "ayesha@gmail.com is not at @example.com or @resend.dev, so nothing was sent.\n"
    )


def test_send_one_accepts_a_recipient_at_example_com(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert send_one(monkeypatch, FakeServer(), to="ayesha.khan@example.com") == 0


def test_send_one_refuses_a_recipient_that_only_ends_in_example_com(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer()
    code = send_one(monkeypatch, server, to="ayesha@notexample.com")
    assert (code, server.requests) == (2, [])


# When the server says no, or is not there


def test_send_one_when_the_server_refuses_is_one_sentence_and_exits_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert send_one(monkeypatch, FakeServer(post_status=422)) == 2
    assert capsys.readouterr().out == (
        "http://localhost:4000/emails refused the email "
        "(422: Missing required field: from). "
        "Fix the issue file; sending it again will fail the same way.\n"
    )


def test_send_one_when_the_server_is_down_is_one_sentence_and_exits_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert send_one(monkeypatch, FakeServer(down=True)) == 2
    assert capsys.readouterr().out == "Could not reach http://localhost:4000/emails. Gave up after 3 tries.\n"


# When the server says the email was created


def test_send_one_prints_when_the_server_says_the_email_was_created(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    send_one(monkeypatch, FakeServer())
    assert capsys.readouterr().out.splitlines()[3] == "created: 2026-12-01T12:18:18.132Z"


def test_created_at_as_a_number_is_rejected() -> None:
    with pytest.raises(ValidationError):
        EmailStatus.model_validate_json('{"status": "delivered", "created_at": 1764591498}')


def test_created_at_without_a_time_zone_is_rejected() -> None:
    with pytest.raises(ValidationError):
        EmailStatus.model_validate_json(
            '{"status": "delivered", "created_at": "2026-12-01T12:18:18"}'
        )


def test_created_at_as_day_month_year_is_rejected() -> None:
    with pytest.raises(ValidationError):
        EmailStatus.model_validate_json(
            '{"status": "delivered", "created_at": "01/12/2026 12:18:18Z"}'
        )


def test_send_one_when_the_server_sends_a_bad_created_at_is_one_sentence_and_exits_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert send_one(monkeypatch, FakeServer(created_at=1764591498)) == 2
    assert capsys.readouterr().out.splitlines()[-1] == (
        "http://localhost:4000/emails/email-1 answered an email we could not read "
        "(created_at)."
    )


# A 401: the key is not accepted


def test_send_one_to_the_real_service_never_gets_a_401(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=401, error_message="API key is invalid")
    code = send_one(monkeypatch, server, api_url="https://api.resend.com")
    assert (code, server.requests) == (2, [])
    assert capsys.readouterr().out == (
        "RESEND_API_URL https://api.resend.com is not localhost, so nothing was sent.\n"
    )


def test_send_one_with_a_401_is_one_sentence_exit_2_and_no_retry(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=401, error_message="API key is invalid")
    assert send_one(monkeypatch, server) == 2
    assert len(server.requests) == 1
    assert capsys.readouterr().out == (
        "http://localhost:4000/emails refused the key (401: API key is invalid). "
        "Check RESEND_API_KEY.\n"
    )
