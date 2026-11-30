import sys

from mailroom.subscribers import count_by_group, count_total


def main(args: list[str]) -> None:
    if args == ["subscribers"]:
        path = "data/subscribers.csv"
        print(f"Total: {count_total(path)}")
        for group, count in sorted(count_by_group(path).items()):
            print(f"{group}: {count}")
    else:
        print("Usage: uv run mailroom.py subscribers")
        sys.exit(1)


def run() -> None:
    main(sys.argv[1:])
