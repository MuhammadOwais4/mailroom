from typing import Any

from pydantic import BaseModel

from mailroom.send import recipient_problem

SEND_EMAIL: str = "send-email"
SEND_BATCH: str = "send-batch-emails"

Addresses = str | list[str] | None


class EmailCall(BaseModel):
    """The addresses of one email a tool is about to send. Other fields are ignored."""

    to: Addresses = None
    cc: Addresses = None
    bcc: Addresses = None


class BatchCall(BaseModel):
    emails: list[EmailCall]


class ToolCall(BaseModel):
    """What a Claude Code hook sends on standard input: the tool and what it was given."""

    tool_name: str
    tool_input: dict[str, Any] = {}


def _tool(name: str) -> str:
    """mcp__resend__send-email -> send-email: the tool, whatever the server is called."""
    return name.rsplit("__", 1)[-1]


def _addresses(field: Addresses) -> list[str]:
    if field is None:
        return []
    return [field] if isinstance(field, str) else field


def guard_problems(text: str) -> list[str]:
    """Every to, cc and bcc address that breaks our recipient rule, in order.
    Raises ValidationError when the tool call can't be read."""
    call = ToolCall.model_validate_json(text)  # outside data: through the model
    tool = _tool(call.tool_name)
    if tool == SEND_EMAIL:
        emails = [EmailCall.model_validate(call.tool_input)]
    elif tool == SEND_BATCH:
        emails = BatchCall.model_validate(call.tool_input).emails
    else:
        return []  # not a sending tool: nothing to guard
    problems: list[str] = []
    for email in emails:
        for to in _addresses(email.to) + _addresses(email.cc) + _addresses(email.bcc):
            problem = recipient_problem(to)
            if problem is not None:
                problems.append(problem)
    return problems
