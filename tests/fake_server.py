import asyncio
import json
import threading
import time
from collections.abc import Mapping
from typing import Any

import httpx
from resend.http_client import HTTPClient

CREATED_AT: str = "2026-12-01T12:18:18.132Z"


class FakeServer:
    """Answers like the practice server does, with no network at all."""

    def __init__(
        self,
        post_status: int = 200,
        down: bool = False,
        created_at: str | int = CREATED_AT,
        error_message: str = "Missing required field: from",
        not_json: bool = False,
        slow: bool = False,
        fail_after: int | None = None,
        get_status: int = 200,
        delay: float = 0.0,
        first_delay: float | None = None,
        fail_first: int = 0,
    ) -> None:
        self.requests: list[httpx.Request] = []
        self.post_status = post_status
        self.down = down
        self.created_at = created_at
        self.error_message = error_message
        self.not_json = not_json  # answers 200 with plain text
        self.slow = slow  # never answers in time
        self.fail_after = fail_after  # answers 500 after this many good POSTs
        self.get_status = get_status
        self.delay = delay  # seconds each good POST takes
        self.first_delay = first_delay  # seconds the first POST takes
        self.fail_first = fail_first  # answers 500 to this many POSTs, then 200
        self.tries = 0  # every request Mailroom tried, even when nothing was listening
        self.in_flight = 0
        self.most_at_once = 0  # the most requests it was answering at the same time
        self.finished: list[str] = []  # recipients, in the order their POST finished
        self._lock = threading.Lock()  # requests can now arrive from several threads

    def handle(self, request: httpx.Request) -> httpx.Response:
        """For httpx.Client: waits by blocking the thread."""
        posts = self._arrive(request)
        try:
            time.sleep(self._wait(request, posts))
            return self._answer(request, posts)
        finally:
            self._leave(request)

    async def handle_async(self, request: httpx.Request) -> httpx.Response:
        """For httpx.AsyncClient: waits with await, so others can run meanwhile."""
        posts = self._arrive(request)
        try:
            await asyncio.sleep(self._wait(request, posts))
            return self._answer(request, posts)
        finally:
            self._leave(request)

    def _arrive(self, request: httpx.Request) -> int:
        with self._lock:
            self.tries += 1
        if self.down:
            raise httpx.ConnectError("connection refused", request=request)
        with self._lock:
            self.requests.append(request)
            self.in_flight += 1
            self.most_at_once = max(self.most_at_once, self.in_flight)
            return sum(1 for r in self.requests if r.method == "POST")

    def _leave(self, request: httpx.Request) -> None:
        with self._lock:
            self.in_flight -= 1
            if request.method == "POST":
                self.finished.append(json.loads(request.content)["to"][0])

    def _wait(self, request: httpx.Request, posts: int) -> float:
        """How long a good POST takes; failures answer at once."""
        if request.method != "POST" or self.slow or self.post_status != 200:
            return 0.0
        if self.fail_after is not None and posts > self.fail_after:
            return 0.0
        if posts <= self.fail_first:
            return 0.0
        return self.first_delay if posts == 1 and self.first_delay else self.delay

    def _answer(self, request: httpx.Request, posts: int) -> httpx.Response:
        if self.slow:
            raise httpx.ReadTimeout("timed out", request=request)
        if self.fail_after is not None and request.method == "POST" and posts > self.fail_after:
            return httpx.Response(
                500, json={"statusCode": 500, "message": "Internal server error"}
            )
        if request.method == "POST" and posts <= self.fail_first:
            return httpx.Response(
                500, json={"statusCode": 500, "message": "Internal server error"}
            )
        if request.method == "POST" and self.post_status != 200:
            return httpx.Response(
                self.post_status,
                json={"statusCode": self.post_status, "message": self.error_message},
            )
        if request.method == "GET" and self.get_status != 200:
            return httpx.Response(
                self.get_status,
                json={"statusCode": self.get_status, "message": self.error_message},
            )
        if self.not_json:
            return httpx.Response(200, text="ok")
        if request.method == "POST":
            return httpx.Response(200, json={"id": f"email-{posts}"})
        return httpx.Response(
            200,
            json={"id": "email-1", "status": "delivered", "created_at": self.created_at},
        )

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handle))

    def async_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handle_async))

    def sdk_client(self) -> "FakeSdkClient":
        return FakeSdkClient(self)


class FakeSdkClient(HTTPClient):
    """What the resend package calls instead of the network: it asks a FakeServer."""

    def __init__(self, server: FakeServer) -> None:
        self.server = server

    def request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        json: dict[str, object] | list[object] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
    ) -> tuple[bytes, int, Mapping[str, str]]:
        request = httpx.Request(method.upper(), url, headers=headers, json=json)
        try:
            response = self.server.handle(request)
        except httpx.TransportError as error:
            raise RuntimeError(f"Request failed: {error}") from error  # as the real one does
        return response.content, response.status_code, response.headers
