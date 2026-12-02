import asyncio
import os
import sys
import time
from datetime import date
from pathlib import Path
from typing import Annotated

import httpx
from pydantic import Field, TypeAdapter, ValidationError
from resend.http_client import HTTPClient
from resend.http_client_requests import RequestsClient

from mailroom.checks import check_import
from mailroom.guard import guard_problems
from mailroom.issue import Issue, check_issue
from mailroom.plan import Plan, make_entry, make_plan
from mailroom.report import SentLog, failures, per_group, sent_log
from mailroom.send import (
    NEWSLETTER_FROM,
    PRACTICE_FROM,
    TIMEOUT_SECONDS,
    CannotSend,
    SendReport,
    Settings,
    check_recipient,
    checked_settings,
    email_request,
    email_status,
    post_email,
    post_email_sdk,
    post_with_retries,
    send_at_once,
    send_one_by_one,
    use_sdk,
)
from mailroom.subscribers import (
    CannotRead,
    Problem,
    YyyyMmDd,
    read_subscribers,
)

SUBSCRIBERS: str = "data/subscribers.csv"
PLAN_FILE: str = "outbox/plan.json"
PROBLEMS: int = 1  # bad rows: reported, the good rows still counted
STOPPED: int = 2  # a mistake that stops everything: no file, wrong columns
Seconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]
AtOnce = Annotated[int, Field(ge=1)]


def print_problems(problems: list[Problem]) -> None:
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(PROBLEMS)


def show_subscribers(subscribers_path: str) -> None:
    report = read_subscribers(subscribers_path)
    good = report.subscribers.values()
    print(f"Total: {len(good)}")
    groups = sorted({subscriber.group for subscriber in good})
    for group in groups:
        print(f"{group}: {sum(1 for s in good if s.group == group)}")
    print_problems(report.problems)


def show_import(path: str, run_date: date, strict: bool) -> None:
    report = check_import(path, run_date)
    problems = report.problems
    if strict and problems:
        problems = problems[:1]  # stop at the first problem
    for row, subscriber in report.subscribers.items():
        if problems and row > problems[0].row and strict:
            break
        print(f"accepted: {subscriber.full_name}")
    print_problems(problems)


def read_issue(path: str) -> Issue:
    try:
        report = check_issue(path)
    except FileNotFoundError:
        raise CannotRead(f"There is no file at {path}.") from None
    for problem in report.problems:
        print(f"issue: {problem}")
    if report.issue is None:
        sys.exit(PROBLEMS)
    return report.issue


def send_dry_run(issue_path: str, run_date: date, subscribers_path: str) -> None:
    issue = read_issue(issue_path)  # the issue is checked first
    report = read_subscribers(subscribers_path)
    print_problems(report.problems)  # any problem: exit 1, no plan
    issue_name = Path(issue_path).stem  # issues/issue-01.md -> issue-01
    plan = make_plan(issue, issue_name, list(report.subscribers.values()), run_date)
    os.makedirs(os.path.dirname(PLAN_FILE), exist_ok=True)
    with open(PLAN_FILE, "w", encoding="utf-8") as f:
        f.write(plan.model_dump_json(indent=2))
    print(f"Planned {len(plan.entries)} emails in {PLAN_FILE}")


def sent_file() -> str:
    """outbox/sent.json, next to the plan."""
    return os.path.join(os.path.dirname(PLAN_FILE), "sent.json")


def write_sent_log(report: SendReport) -> None:
    with open(sent_file(), "w", encoding="utf-8") as f:
        f.write(sent_log(report).model_dump_json(indent=2))


def show_report(subscribers_path: str) -> None:
    path = sent_file()
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        raise CannotRead(f"There is no file at {path}.") from None
    log = SentLog.model_validate_json(text)  # outside data: through the model
    subscribers = list(read_subscribers(subscribers_path).subscribers.values())
    for group, count in per_group(log, subscribers).items():
        print(f"{group}: {count}")
    failed = failures(log)
    for to in failed:
        print(f"failed: {to}")
    if not failed:
        print("No failures.")


def make_client() -> httpx.Client:
    """The only door to the network. Tests replace it with a fake server."""
    return httpx.Client(timeout=TIMEOUT_SECONDS)


def make_async_client() -> httpx.AsyncClient:
    """The door to the network for --at-once. Tests replace it with a fake server."""
    return httpx.AsyncClient(timeout=TIMEOUT_SECONDS)


def make_sdk_client() -> HTTPClient:
    """The door to the network for --via sdk: the package's own client, our timeout."""
    return RequestsClient(timeout=TIMEOUT_SECONDS)


def clock() -> float:
    """Seconds on a stopwatch, never today's date. Tests replace it."""
    return time.perf_counter()


def settings_from_environment() -> Settings:
    # Guard 1 runs here: the address must be localhost.
    return checked_settings(
        os.environ.get("RESEND_API_URL"), os.environ.get("RESEND_API_KEY")
    )


async def _send_at_once(plan: Plan, settings: Settings, latency: float, at_once: int) -> SendReport:
    async with make_async_client() as client:
        return await send_at_once(
            client, plan.entries, settings, NEWSLETTER_FROM, latency, at_once
        )


def send_plan(
    issue_path: str,
    run_date: date,
    subscribers_path: str,
    latency: float,
    at_once: int | None,
    via: str,
) -> None:
    settings = settings_from_environment()
    send_dry_run(issue_path, run_date, subscribers_path)
    with open(PLAN_FILE, encoding="utf-8") as f:
        plan = Plan.model_validate_json(f.read())  # outside data: through the model
    for entry in plan.entries:
        check_recipient(entry.to)  # guard 2, for everyone before the first email
    started = clock()
    if via == "sdk":
        use_sdk(make_sdk_client(), settings)
        report = send_one_by_one(
            lambda entry: post_email_sdk(entry, NEWSLETTER_FROM), plan.entries, latency
        )
    elif at_once is None:
        with make_client() as client:
            report = send_one_by_one(
                lambda entry: post_email(client, email_request(entry, settings, NEWSLETTER_FROM)),
                plan.entries,
                latency,
            )
    else:
        report = asyncio.run(_send_at_once(plan, settings, latency, at_once))
    write_sent_log(report)  # even when the send stopped: report reads the failures
    for entry, sent in report.sent:
        print(f"sent: {entry.to} ({sent.id})")
    if report.stop is not None:
        raise CannotSend(
            f"{report.stop} {len(report.sent)} of {len(plan.entries)} emails were sent."
        )
    seconds = clock() - started
    print(f"Sent {len(plan.entries)} emails to {settings.api_url} in {seconds:.1f} seconds")


def send_one(issue_path: str, to: str) -> None:
    settings = settings_from_environment()
    check_recipient(to)
    issue = read_issue(issue_path)
    try:
        entry = make_entry(issue, Path(issue_path).stem, to, first_name="there")
    except ValidationError:
        raise CannotSend(f"{to} is not an email address, so nothing was sent.") from None
    with make_client() as client:
        sent = post_with_retries(
            lambda e: post_email(client, email_request(e, settings, PRACTICE_FROM)), entry
        )
        print(f"status code: {sent.status_code}")
        print(f"id: {sent.id}")
        email = email_status(client, sent.id, settings)
        print(f"status: {email.status}")
        print(f"created: {email.created_at}")


def parse_run_date(text: str) -> date:
    try:
        return TypeAdapter(YyyyMmDd).validate_python(text)
    except ValidationError:
        print(f"run date {text!r} is not written YYYY-MM-DD")
        sys.exit(1)


def parse_send_options(options: list[str]) -> tuple[float, int | None, str] | None:
    """--latency SECONDS, --at-once N and --via httpx|sdk, in any order.
    None when they do not fit."""
    pairs = dict(zip(options[::2], options[1::2]))
    if len(options) % 2 or len(pairs) * 2 != len(options):
        return None
    if set(pairs) - {"--latency", "--at-once", "--via"}:
        return None
    latency, at_once, via = 0.0, None, pairs.get("--via", "httpx")
    if "--latency" in pairs:
        try:
            latency = TypeAdapter(Seconds).validate_python(pairs["--latency"])
        except ValidationError:
            print(f"--latency {pairs['--latency']!r} is not a number of seconds, 0 or more")
            sys.exit(1)
    if "--at-once" in pairs:
        try:
            at_once = TypeAdapter(AtOnce).validate_python(pairs["--at-once"])
        except ValidationError:
            print(f"--at-once {pairs['--at-once']!r} is not a whole number, 1 or more")
            sys.exit(1)
    if via not in ("httpx", "sdk"):
        print(f"--via {via!r} is not httpx or sdk")
        sys.exit(1)
    if via == "sdk" and at_once is not None:
        print("--via sdk sends one by one: leave out --at-once")
        sys.exit(1)
    return latency, at_once, via


def guard() -> None:
    """A Claude Code hook: the tool call arrives as JSON on standard input.
    Exit 2 blocks the tool and shows Claude what went to standard error."""
    try:
        problems = guard_problems(sys.stdin.read())
    except ValidationError:
        print("The guard could not read the tool call, so nothing was sent.", file=sys.stderr)
        sys.exit(STOPPED)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        sys.exit(STOPPED)


def take_subscribers(args: list[str]) -> tuple[list[str], str] | None:
    """Take --subscribers PATH out of the arguments. None when PATH is missing,
    or when the command doesn't read subscribers."""
    if "--subscribers" not in args:
        return args, SUBSCRIBERS
    at = args.index("--subscribers")
    if at + 1 >= len(args) or args[0] not in ("subscribers", "send", "report"):
        return None
    return args[:at] + args[at + 2 :], args[at + 1]


def main(args: list[str]) -> None:
    taken = take_subscribers(args)
    if taken is not None:
        args, subscribers_path = taken
    else:
        args, subscribers_path = [], SUBSCRIBERS  # falls through to Usage
    try:
        if args == ["subscribers"]:
            show_subscribers(subscribers_path)
        elif len(args) == 3 and args[0] == "import":
            show_import(args[1], parse_run_date(args[2]), strict=False)
        elif len(args) == 4 and args[:2] == ["import", "--strict"]:
            show_import(args[2], parse_run_date(args[3]), strict=True)
        elif len(args) == 5 and args[0] == "send" and args[2:4] == ["--dry-run", "--run-date"]:
            send_dry_run(args[1], parse_run_date(args[4]), subscribers_path)
        elif (
            len(args) >= 4
            and args[0] == "send"
            and args[2] == "--run-date"
            and (options := parse_send_options(args[4:])) is not None
        ):
            send_plan(args[1], parse_run_date(args[3]), subscribers_path, *options)
        elif len(args) == 4 and args[0] == "send-one" and args[2] == "--to":
            send_one(args[1], args[3])
        elif args == ["report"]:
            show_report(subscribers_path)
        elif args == ["guard"]:
            guard()
        else:
            print("Usage: uv run mailroom subscribers [--subscribers FILE]")
            print("       uv run mailroom import [--strict] FILE YYYY-MM-DD")
            print("       uv run mailroom send ISSUE --dry-run --run-date YYYY-MM-DD [--subscribers FILE]")
            print("       uv run mailroom send ISSUE --run-date YYYY-MM-DD")
            print("                [--latency SECONDS] [--at-once N] [--via httpx|sdk]")
            print("                [--subscribers FILE]")
            print("       uv run mailroom send-one ISSUE --to ADDRESS")
            print("       uv run mailroom report [--subscribers FILE]")
            print("       uv run mailroom guard < TOOL_CALL.json")
            sys.exit(1)
    except (CannotRead, CannotSend) as stop:
        print(stop)
        sys.exit(STOPPED)


def run() -> None:
    main(sys.argv[1:])
