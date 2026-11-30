import sys
from datetime import date

from pydantic import TypeAdapter, ValidationError

from mailroom.checks import subscriber_problems
from mailroom.subscribers import (
    Rejected,
    YyyyMmDd,
    check_subscribers,
    count_by_group,
    count_total,
)


def import_report(path: str, run_date: date) -> list[str]:
    lines: list[str] = []
    for result in check_subscribers(path):
        if isinstance(result, Rejected):
            lines.append(f"rejected: {result.name}: {'; '.join(result.reasons)}")
            continue
        problems = subscriber_problems(result, run_date)
        if problems:
            lines.append(f"rejected: {result.full_name}: {'; '.join(problems)}")
        else:
            lines.append(f"accepted: {result.full_name}")
    return lines


def main(args: list[str]) -> None:
    if args == ["subscribers"]:
        path = "data/subscribers.csv"
        print(f"Total: {count_total(path)}")
        for group, count in sorted(count_by_group(path).items()):
            print(f"{group}: {count}")
    elif len(args) == 3 and args[0] == "import":
        try:
            run_date = TypeAdapter(YyyyMmDd).validate_python(args[2])
        except ValidationError:
            print(f"run date {args[2]!r} is not written YYYY-MM-DD")
            sys.exit(1)
        lines = import_report(args[1], run_date)
        for line in lines:
            print(line)
        if any(line.startswith("rejected:") for line in lines):
            sys.exit(1)
    else:
        print("Usage: uv run mailroom.py subscribers")
        sys.exit(1)


def run() -> None:
    main(sys.argv[1:])
