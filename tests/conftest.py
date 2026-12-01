import pytest

from mailroom import send


def no_wait(seconds: float) -> None:
    pass


async def no_wait_async(seconds: float) -> None:
    pass


@pytest.fixture(autouse=True)
def no_real_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test: retry waits and --latency waits take no time.
    A test that wants to see the waits replaces send.pause itself."""
    monkeypatch.setattr(send, "pause", no_wait)
    monkeypatch.setattr(send, "pause_async", no_wait_async, raising=False)
