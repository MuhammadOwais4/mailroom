import pytest

from tests.fake_server import FakeServer
from tests.test_failures import last_line, send_one

EMAILS: str = "http://localhost:4000/emails"


# Each status is handled on purpose


def test_a_400_says_the_email_was_refused_and_to_fix_the_issue(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=400, error_message="Invalid to field")
    assert send_one(monkeypatch, server) == 2
    assert last_line(capsys) == (
        f"{EMAILS} refused the email (400: Invalid to field). "
        "Fix the issue file; sending it again will fail the same way."
    )


def test_a_422_says_the_email_was_refused_and_to_fix_the_issue(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=422, error_message="Missing required field: subject")
    assert send_one(monkeypatch, server) == 2
    assert last_line(capsys) == (
        f"{EMAILS} refused the email (422: Missing required field: subject). "
        "Fix the issue file; sending it again will fail the same way."
    )


def test_a_403_says_the_key_was_refused(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=403, error_message="Forbidden")
    assert send_one(monkeypatch, server) == 2
    assert last_line(capsys) == (
        f"{EMAILS} refused the key (403: Forbidden). Check RESEND_API_KEY."
    )


def test_a_404_when_fetching_the_email_says_there_is_no_such_email(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(get_status=404, error_message="Email not found")
    assert send_one(monkeypatch, server) == 2
    assert last_line(capsys) == (
        f"{EMAILS}/email-1 has no such email (404: Email not found)."
    )


def test_a_429_says_what_the_server_answered_after_3_tries(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=429, error_message="Too many requests")
    assert send_one(monkeypatch, server) == 2
    assert last_line(capsys) == (
        f"{EMAILS} answered 429: Too many requests. Gave up after 3 tries."
    )


def test_a_503_says_the_server_had_a_problem_of_its_own(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=503, error_message="Service unavailable")
    assert send_one(monkeypatch, server) == 2
    assert last_line(capsys) == (
        f"{EMAILS} had a problem of its own (503: Service unavailable). "
        "Gave up after 3 tries."
    )


def test_a_status_with_no_plan_says_what_the_server_answered(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = FakeServer(post_status=418, error_message="I'm a teapot")
    assert send_one(monkeypatch, server) == 2
    assert last_line(capsys) == f"{EMAILS} answered 418: I'm a teapot."


# Never retry a 4xx, except a 429


def test_no_4xx_except_429_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    for status in [400, 401, 403, 404, 418, 422]:
        server = FakeServer(post_status=status)
        send_one(monkeypatch, server)
        assert (status, len(server.requests)) == (status, 1)


def test_a_404_when_fetching_the_email_is_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeServer(get_status=404)
    send_one(monkeypatch, server)
    assert [r.method for r in server.requests] == ["POST", "GET"]
