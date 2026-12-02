import asyncio
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from urllib.parse import urlsplit

import httpx
import resend
from pydantic import AfterValidator, BaseModel, ValidationError

from resend.exceptions import ResendError
from resend.http_client import HTTPClient

from mailroom.plan import Entry
from mailroom.subscribers import NotEmpty

NEWSLETTER_FROM: str = "newsletter@softechnix.com"
PRACTICE_FROM: str = "onboarding@resend.dev"
DEFAULT_API_URL: str = "http://localhost:4000"
DEFAULT_API_KEY: str = "re_practice"
LOCAL_HOSTS: set[str] = {"localhost", "127.0.0.1"}
RECIPIENT_DOMAINS: list[str] = ["example.com", "resend.dev"]
TIMEOUT_SECONDS: int = 10
RETRY_WAITS: list[float] = [1.0, 2.0]  # seconds before try 2 and try 3
MOST_TRIES: int = len(RETRY_WAITS) + 1
STARTS_YYYY_MM_DD_T = re.compile(r"\d{4}-\d{2}-\d{2}T")


def _timestamp_with_zone(value: str) -> str:
    """Keep the text as the server wrote it, once it is a real timestamp with a zone."""
    if not STARTS_YYYY_MM_DD_T.match(value):
        raise ValueError(f"{value!r} is not written YYYY-MM-DDThh:mm:ss")
    if datetime.fromisoformat(value).tzinfo is None:
        raise ValueError(f"{value!r} has no time zone")
    return value


TimestampWithZone = Annotated[str, AfterValidator(_timestamp_with_zone)]


class CannotSend(Exception):
    """A guard or the server stopped the send: the message is one plain sentence.
    `can_succeed_later`: no connection, a timeout, a 429 or a 5xx. Only those are retried."""

    def __init__(self, message: str, can_succeed_later: bool = False) -> None:
        super().__init__(message)
        self.can_succeed_later = can_succeed_later


class Settings(BaseModel):
    api_url: str
    api_key: NotEmpty


class SentEmail(BaseModel):
    id: str


class EmailStatus(BaseModel):
    status: str
    created_at: TimestampWithZone


class ServerError(BaseModel):
    message: str


@dataclass
class EmailRequest:
    method: str
    url: str
    headers: dict[str, str]
    body: str  # JSON text, empty for a GET


@dataclass
class Sent:
    status_code: int | None  # None: the resend package does not tell us
    id: str


@dataclass
class SendReport:
    sent: list[tuple[Entry, Sent]]  # in plan order, whatever order they finished in
    failed: list[tuple[Entry, CannotSend]]  # every email that gave up, in plan order
    stop: CannotSend | None  # the first failure in plan order, if any


def checked_settings(api_url: str | None, api_key: str | None) -> Settings:
    try:
        settings = Settings(
            api_url=DEFAULT_API_URL if api_url is None else api_url,
            api_key=DEFAULT_API_KEY if api_key is None else api_key,
        )
    except ValidationError:
        raise CannotSend("RESEND_API_KEY is empty, so nothing was sent.") from None
    if urlsplit(settings.api_url).scheme not in ("http", "https"):
        raise CannotSend(
            f"RESEND_API_URL {settings.api_url} does not start with http:// or https://, "
            "so nothing was sent."
        )
    # Guard 1: sending works only against localhost.
    if urlsplit(settings.api_url).hostname not in LOCAL_HOSTS:
        raise CannotSend(
            f"RESEND_API_URL {settings.api_url} is not localhost, so nothing was sent."
        )
    return settings


def recipient_problem(to: str) -> str | None:
    """Our recipient rule: only practice recipients. None when the address is fine."""
    domain = to.rsplit("@", 1)[-1].lower()
    if domain not in RECIPIENT_DOMAINS:
        allowed = " or ".join(f"@{d}" for d in RECIPIENT_DOMAINS)
        return f"{to} is not at {allowed}, so nothing was sent."
    return None


def check_recipient(to: str) -> None:
    # Guard 2: only practice recipients.
    problem = recipient_problem(to)
    if problem is not None:
        raise CannotSend(problem)


def _headers(settings: Settings) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.api_key}",
        "Content-Type": "application/json",
    }


def email_request(entry: Entry, settings: Settings, sender: str) -> EmailRequest:
    return EmailRequest(
        method="POST",
        url=f"{settings.api_url.rstrip('/')}/emails",
        headers=_headers(settings) | {"Idempotency-Key": entry.key},
        body=json.dumps(
            {"from": sender, "to": [entry.to], "subject": entry.subject, "text": entry.text}
        ),
    )


def status_request(email_id: str, settings: Settings) -> EmailRequest:
    return EmailRequest(
        method="GET",
        url=f"{settings.api_url.rstrip('/')}/emails/{email_id}",
        headers=_headers(settings),
        body="",
    )


def _not_answered(request: EmailRequest, error: httpx.TransportError) -> CannotSend:
    if isinstance(error, httpx.TimeoutException):
        return CannotSend(
            f"{request.url} did not answer within {TIMEOUT_SECONDS} seconds.",
            can_succeed_later=True,
        )
    return CannotSend(f"Could not reach {request.url}.", can_succeed_later=True)


def _checked(request: EmailRequest, response: httpx.Response) -> httpx.Response:
    if not response.is_success:
        raise CannotSend(
            _refusal(request, response), _can_succeed_later(response.status_code)
        )
    return response


def _call(client: httpx.Client, request: EmailRequest) -> httpx.Response:
    try:
        response = client.request(
            request.method, request.url, headers=request.headers, content=request.body or None
        )
    except httpx.TransportError as error:
        raise _not_answered(request, error) from None
    return _checked(request, response)


async def _call_async(client: httpx.AsyncClient, request: EmailRequest) -> httpx.Response:
    try:
        response = await client.request(
            request.method, request.url, headers=request.headers, content=request.body or None
        )
    except httpx.TransportError as error:
        raise _not_answered(request, error) from None
    return _checked(request, response)


def _refusal(request: EmailRequest, response: httpx.Response) -> str:
    try:
        message = ServerError.model_validate_json(response.content).message
    except ValidationError:
        message = response.reason_phrase
    return _refusal_text(request.url, response.status_code, message)


def _can_succeed_later(code: int) -> bool:
    """A 429 or a 5xx may work next time. Any other 4xx will fail the same way."""
    return code == 429 or code >= 500


def _refusal_text(url: str, code: int, message: str) -> str:
    """One plain sentence per kind of status, chosen on purpose."""
    said = f"{code}: {message}"
    if code in (400, 422):  # the request itself is wrong: the same email fails again
        return (
            f"{url} refused the email ({said}). "
            "Fix the issue file; sending it again will fail the same way."
        )
    if code in (401, 403):  # the key is wrong
        return f"{url} refused the key ({said}). Check RESEND_API_KEY."
    if code == 404:
        return f"{url} has no such email ({said})."
    if code >= 500:
        return f"{url} had a problem of its own ({said})."
    return f"{url} answered {said}."  # 429 and anything else


def _unreadable(request: EmailRequest, error: ValidationError) -> CannotSend:
    if any(detail["type"] == "json_invalid" for detail in error.errors()):
        return CannotSend(f"{request.url} answered something that is not JSON.")
    fields = ", ".join(".".join(str(p) for p in d["loc"]) for d in error.errors())
    return CannotSend(f"{request.url} answered an email we could not read ({fields}).")


def _sent(request: EmailRequest, response: httpx.Response) -> Sent:
    try:  # the answer is outside data: through a model
        sent = SentEmail.model_validate_json(response.content)
    except ValidationError as error:
        raise _unreadable(request, error) from None
    return Sent(response.status_code, sent.id)


def post_email(client: httpx.Client, request: EmailRequest) -> Sent:
    return _sent(request, _call(client, request))


async def post_email_async(client: httpx.AsyncClient, request: EmailRequest) -> Sent:
    return _sent(request, await _call_async(client, request))


def email_status(client: httpx.Client, email_id: str, settings: Settings) -> EmailStatus:
    request = status_request(email_id, settings)
    response = _call(client, request)
    try:  # the answer is outside data: through a model
        return EmailStatus.model_validate_json(response.content)
    except ValidationError as error:
        raise _unreadable(request, error) from None


def pause(seconds: float) -> None:
    """Pretend the server is far away. Tests replace it."""
    time.sleep(seconds)


async def pause_async(seconds: float) -> None:
    """The same wait, for asyncio: the others keep running. Tests replace it."""
    await asyncio.sleep(seconds)


def _gave_up(stop: CannotSend) -> CannotSend:
    return CannotSend(f"{stop} Gave up after {MOST_TRIES} tries.")


def post_with_retries(post: Callable[[Entry], Sent], entry: Entry) -> Sent:
    """Retry only what can succeed later, waiting longer each time. The entry's
    idempotency key makes a retry safe: the server never sends the same email twice."""
    for wait in RETRY_WAITS:
        try:
            return post(entry)
        except CannotSend as stop:
            if not stop.can_succeed_later:
                raise
        pause(wait)
    try:
        return post(entry)  # the last try
    except CannotSend as stop:
        raise (_gave_up(stop) if stop.can_succeed_later else stop) from None


async def post_with_retries_async(
    client: httpx.AsyncClient, request: EmailRequest
) -> Sent:
    """The same retry, for asyncio."""
    for wait in RETRY_WAITS:
        try:
            return await post_email_async(client, request)
        except CannotSend as stop:
            if not stop.can_succeed_later:
                raise
        await pause_async(wait)
    try:
        return await post_email_async(client, request)  # the last try
    except CannotSend as stop:
        raise (_gave_up(stop) if stop.can_succeed_later else stop) from None


def _report(entries: list[Entry], results: list[Sent | CannotSend | None]) -> SendReport:
    sent = [(e, r) for e, r in zip(entries, results) if isinstance(r, Sent)]
    failed = [(e, r) for e, r in zip(entries, results) if isinstance(r, CannotSend)]
    return SendReport(sent, failed, failed[0][1] if failed else None)


def send_one_by_one(
    post: Callable[[Entry], Sent], entries: list[Entry], latency: float
) -> SendReport:
    """One email at a time, waiting `latency` seconds before each request.
    `post` sends one email: with httpx, or with the resend package."""
    results: list[Sent | CannotSend | None] = []
    for entry in entries:
        pause(latency)
        try:
            results.append(post_with_retries(post, entry))
        except CannotSend as stop:
            results.append(stop)
            break  # this email gave up: nothing more is sent
    return _report(entries, results)


async def send_at_once(
    client: httpx.AsyncClient,
    entries: list[Entry],
    settings: Settings,
    sender: str,
    latency: float,
    at_once: int,
) -> SendReport:
    """At most `at_once` emails in flight. After a failure, the ones in flight finish
    and no more start. Each email is retried like one by one."""
    limit = asyncio.Semaphore(at_once)
    stopped = asyncio.Event()

    async def send_entry(entry: Entry) -> Sent | CannotSend | None:
        async with limit:  # waits here while `at_once` others are running
            await pause_async(latency)
            if stopped.is_set():
                return None  # never started
            try:
                return await post_with_retries_async(
                    client, email_request(entry, settings, sender)
                )
            except CannotSend as stop:
                stopped.set()
                return stop

    results = await asyncio.gather(*(send_entry(entry) for entry in entries))
    return _report(entries, list(results))  # gather keeps the order it was given


# The same send through the official resend package


def use_sdk(http_client: HTTPClient, settings: Settings) -> None:
    """Point the resend package at our checked address and key, never its own default."""
    resend.api_url = settings.api_url.rstrip("/")
    resend.api_key = settings.api_key
    resend.default_http_client = http_client


def post_email_sdk(entry: Entry, sender: str) -> Sent:
    url = f"{resend.api_url}/emails"
    params: resend.Emails.SendParams = {
        "from": sender,
        "to": [entry.to],
        "subject": entry.subject,
        "text": entry.text,
    }
    try:
        answer = resend.Emails.send(params, {"idempotency_key": entry.key})
    except ResendError as error:
        if error.error_type == "HttpClientError":  # the package's name for "no answer"
            raise CannotSend(f"Could not reach {url}.", can_succeed_later=True) from None
        code = int(error.code)
        raise CannotSend(
            _refusal_text(url, code, error.message), _can_succeed_later(code)
        ) from None
    try:  # the answer is outside data: through a model
        sent = SentEmail.model_validate(dict(answer))
    except ValidationError as error:
        fields = ", ".join(".".join(str(p) for p in d["loc"]) for d in error.errors())
        raise CannotSend(f"{url} answered an email we could not read ({fields}).") from None
    return Sent(None, sent.id)
