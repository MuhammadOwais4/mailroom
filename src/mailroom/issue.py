import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, model_validator

LINK = re.compile(r"\[[^\]]+\]\((https://[^)\s]+)\)")
SUBJECT = "Subject: "
PREVIEW = "Preview: "


def _first_two_lines(text: str) -> tuple[str, str]:
    lines = text.splitlines()
    first = lines[0] if len(lines) > 0 else ""
    second = lines[1] if len(lines) > 1 else ""
    return first, second


def issue_problems(text: str) -> list[str]:
    first, second = _first_two_lines(text)
    problems: list[str] = []
    if not first.startswith(SUBJECT):
        problems.append(f"line 1 must start with {SUBJECT!r}")
    if not second.startswith(PREVIEW):
        problems.append(f"line 2 must start with {PREVIEW!r}")
    return problems


class Issue(BaseModel):
    subject: str
    preview: str
    body: str

    @model_validator(mode="before")
    @classmethod
    def _from_issue_text(cls, data: Any) -> Any:
        if not isinstance(data, str):
            return data
        problems = issue_problems(data)
        if problems:
            raise ValueError("; ".join(problems))
        lines = data.splitlines()
        first, second = _first_two_lines(data)
        return {
            "subject": first.removeprefix(SUBJECT),
            "preview": second.removeprefix(PREVIEW),
            "body": "\n".join(lines[2:]).strip(),
        }

    @classmethod
    def from_text(cls, text: str) -> "Issue":
        return cls.model_validate(text)

    @classmethod
    def from_file(cls, path: str) -> "Issue":
        with open(path, encoding="utf-8") as f:
            return cls.from_text(f.read())

    @property
    def links(self) -> list[str]:
        return LINK.findall(self.body)

    @property
    def subject_length(self) -> int:
        return len(self.subject)

    def personalize(self, first_name: str) -> "Issue":
        return self.fill({"first_name": first_name})

    def fill(self, values: dict[str, str]) -> "Issue":
        def fill_text(text: str) -> str:
            for name, value in values.items():
                text = text.replace("{{" + name + "}}", value)
            return text

        return Issue(
            subject=fill_text(self.subject),
            preview=fill_text(self.preview),
            body=fill_text(self.body),
        )


@dataclass
class IssueReport:
    issue: Issue | None  # None when the issue fails the check
    problems: list[str]


def check_issue(path: str) -> IssueReport:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    problems = issue_problems(text)
    if problems:
        return IssueReport(None, problems)
    return IssueReport(Issue.from_text(text), [])
