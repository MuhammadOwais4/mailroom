import re
from typing import Any

from pydantic import BaseModel, model_validator

LINK = re.compile(r"\[[^\]]+\]\((https://[^)\s]+)\)")
SUBJECT = "Subject: "
PREVIEW = "Preview: "


class Issue(BaseModel):
    subject: str
    preview: str
    body: str

    @model_validator(mode="before")
    @classmethod
    def _from_issue_text(cls, data: Any) -> Any:
        if not isinstance(data, str):
            return data
        lines = data.splitlines()
        first = lines[0] if len(lines) > 0 else ""
        second = lines[1] if len(lines) > 1 else ""
        problems: list[str] = []
        if not first.startswith(SUBJECT):
            problems.append(f"line 1 must start with {SUBJECT!r}")
        if not second.startswith(PREVIEW):
            problems.append(f"line 2 must start with {PREVIEW!r}")
        if problems:
            raise ValueError("; ".join(problems))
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
        def fill(text: str) -> str:
            return text.replace("{{first_name}}", first_name)

        return Issue(
            subject=fill(self.subject),
            preview=fill(self.preview),
            body=fill(self.body),
        )
