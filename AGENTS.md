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
- One module per job in src/mailroom: subscribers, dates, issue, checks, commands.
- Only the commands module prints.
- Every function has type hints, and pyright must be clean: uv run pyright reports 0 errors. When pyright flags a call, fix the call, not the hint.
- Pass Subscriber and Issue objects around, never raw rows or raw text. Rows become Subscribers in subscribers.py (read_subscribers, check_subscribers); issue text becomes an Issue in Issue.from_text.
- No column names in quotes outside the reading code in subscribers.py.
- Data from outside goes through the model before any code uses it. Subscriber is a Pydantic model: a real email address, one of our three groups, a real date, and consent that is not empty.
- Dates are written YYYY-MM-DD only. Never guess day and month order (03/04/2026 is ambiguous), and never read a number as a date.

## How I learn

I have read up to Step 13.8. Use only what I have read, and when something new appears, ask me to predict it before you explain it.
