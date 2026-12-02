@AGENTS.md

## Practice sends

- Practice sends go only to addresses at @example.com and @resend.dev.
- Mailroom's guard decides, not you: before any send-email or send-batch-emails tool runs, the send-guard hook (.claude/hooks/send-guard.mjs) passes the tool call to `mailroom guard`. Exit 2 means the email is refused; tell me the reason it printed and don't try another way to send it.
- After you write or edit an email under campaigns/, the check-email hook runs `mailroom check` on it. Fix every problem it prints before going on.
- If fixing a problem mailroom check reports would go against what I explicitly asked for, don't fix it and don't work around it: stop, show me the problem, and ask.
- Both hooks run the installed `mailroom`: `uv tool install git+https://github.com/MuhammadOwais4/mailroom@v1.1`. If it isn't installed, sends are refused.
