from datetime import date

from mailroom import dates
from mailroom.dates import first_monday_of_next_month
from mailroom import subscribers
from mailroom.subscribers import count_by_group, count_total

DATA: str = "data/subscribers.csv"


def test_total_is_24() -> None:
    assert count_total(DATA) == 24


def test_tea_curious_is_8() -> None:
    assert count_by_group(DATA)["tea-curious"] == 8


def test_daily_drinkers_is_8() -> None:
    assert count_by_group(DATA)["daily-drinkers"] == 8


def test_gift_buyers_is_8() -> None:
    assert count_by_group(DATA)["gift-buyers"] == 8


def test_first_subscriber_first_name_is_ayesha() -> None:
    assert subscribers.read_subscribers(DATA).subscribers[2].first_name == "Ayesha"


def test_first_subscriber_full_name_is_ayesha_khan() -> None:
    assert subscribers.read_subscribers(DATA).subscribers[2].full_name == "Ayesha Khan"


def test_first_monday_of_next_month_after_2026_11_20_is_2026_12_07() -> None:
    assert first_monday_of_next_month("2026-11-20") == "2026-12-07"


def test_first_monday_of_next_month_after_2026_12_31_is_2027_01_04() -> None:
    assert first_monday_of_next_month("2026-12-31") == "2027-01-04"


def test_thirty_days_after_2026_11_20_is_2026_12_20() -> None:
    assert dates.thirty_days_after(date(2026, 11, 20)) == date(2026, 12, 20)
