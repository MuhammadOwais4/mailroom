import csv
from collections import Counter


def read_subscribers(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def count_total(path: str) -> int:
    return len(read_subscribers(path))


def count_by_group(path: str) -> dict[str, int]:
    return dict(Counter(row["group"] for row in read_subscribers(path)))


def count_subscribers(path: str) -> dict[str, int | dict[str, int]]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    groups = Counter(row["group"] for row in rows)
    return {"total": len(rows), "groups": dict(groups)}
