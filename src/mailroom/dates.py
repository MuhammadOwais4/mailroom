from datetime import date, timedelta


def first_monday_of_next_month(run_date: str) -> str:
    day = date.fromisoformat(run_date)
    if day.month == 12:
        first = date(day.year + 1, 1, 1)
    else:
        first = date(day.year, day.month + 1, 1)
    while first.weekday() != 0:
        first = first + timedelta(days=1)
    return first.isoformat()


def thirty_days_after(run_date: date) -> date:
    return run_date + timedelta(days=30)
