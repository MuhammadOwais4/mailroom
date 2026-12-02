# Mailroom

Mailroom is a newsletter tool.

## Rules

- Newsletter: Soft Technix, for the softtechnix team.
- Tests first: behavior is written as a test before the code.
- Never read today's date inside the logic.
- Emails never use emoji in the subject.
- Subject and preview length is what Python's len() counts (code points), not what a reader sees: "👍🏽 Thanks for joining" is 21, not 20.
- Behaviors first: I give the expected answers, you write them as tests, show them failing, then write the code.
- The checks are now pytest tests in tests/, one test per behavior, each named for the behavior it checks. Run them with uv run pytest. There is no checks.py.
- Never edit data/subscribers.csv to try something out. Experiments use a copy outside the project.
- One module per job in src/mailroom: subscribers, dates, issue, checks, plan, send, report, guard, commands.
- Only the commands module prints.
- Every function has type hints, and pyright must be clean: uv run pyright reports 0 errors. When pyright flags a call, fix the call, not the hint.
- Pass Subscriber and Issue objects around, never raw rows or raw text. Rows become Subscribers in subscribers.py (read_subscribers returns the good ones and every problem); issue text becomes an Issue in Issue.from_text.
- No column names in quotes outside the reading code in subscribers.py.
- Data from outside goes through the model before any code uses it. Subscriber is a Pydantic model: a real email address, one of our three groups, a real date, and consent that is not empty.
- JSON read from a file is outside data: it goes through a model too. outbox/plan.json is read with Plan.model_validate_json, never json.load.
- Dates are written YYYY-MM-DD only. Never guess day and month order (03/04/2026 is ambiguous), and never read a number as a date.
- Report every problem with its row (row 1 is the header) and its field. Bad rows are a report, not a crash: commands print all the problems and exit 1.
- No traceback for a user's mistake. No file or wrong columns stop everything with one plain sentence and exit 2.
- The key and the address come from the environment: RESEND_API_KEY and RESEND_API_URL (defaults re_practice and http://localhost:4000), never from code or git.
- Sending works only against localhost. Two guards run before any email goes, each one plain sentence and exit 2: the address must be localhost, and every recipient must be at @example.com or @resend.dev.
- mailroom guard is a Claude Code hook: it reads the tool call as JSON from standard input. For send-email and send-batch-emails it checks every to, cc and bcc address with the same recipient rule as send. Any failure: each reason on standard error, exit 2. A tool call it can't read is refused too. Anything else: exit 0.
- Every command that reads subscribers takes --subscribers FILE (default data/subscribers.csv). The guards don't change with the file.
- Each failure gets its own plain message. A send that stops halfway says how many emails were sent before it stopped.
- Retry only what can succeed later: no connection, a timeout, a 429 or a 5xx. At most 3 tries, waiting longer each time (1 s, then 2 s). Never retry any other 4xx. A send that gives up says "Gave up after 3 tries."
- Every send has an idempotency key made from the issue and the recipient (issue-01/ayesha.khan@example.com), so a retry or a second run never sends the same email twice.
- Each status is handled on purpose: 400/422 refused the email (fix the issue), 401/403 refused the key (check RESEND_API_KEY), 404 no such email, 5xx a problem of its own, anything else (429 too) "answered CODE: message".
- Send with a limit on how many at once. Without --at-once, send goes one by one; --at-once N sends with asyncio, never more than N at a time, and reports the results in the plan's order. After a failure, the ones in flight finish and no more start.
- Tests never need the server: they replace commands.make_client, commands.make_async_client and commands.make_sdk_client with a fake server (tests/fake_server.py).
- Every change goes on a branch and arrives as a pull request. Never commit straight to main.

## How I learn

I have read up to Step 13.8. Use only what I have read, and when something new appears, ask me to predict it before you explain it.
