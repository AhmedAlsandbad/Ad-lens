from datetime import datetime

from app.services.dates import coerce_date, days_between, parse_first_date
from app.services.normalize import normalize_ad


def test_epoch_int_parses():
    assert coerce_date(1_712_345_678) == datetime(2024, 4, 5, 19, 34, 38)


def test_epoch_milliseconds_parse():
    assert coerce_date(1_712_345_678_000).year == 2024


def test_numeric_string_is_treated_as_epoch():
    assert coerce_date("1712345678").year == 2024


def test_iso_and_common_string_formats_parse():
    assert coerce_date("2024-04-05") == datetime(2024, 4, 5)
    assert coerce_date("2024-04-05T10:30:00Z") == datetime(2024, 4, 5, 10, 30)
    assert coerce_date("Apr 05, 2024") == datetime(2024, 4, 5)
    assert coerce_date("05 April 2024") == datetime(2024, 4, 5)


def test_bool_is_not_a_date():
    # bool subclasses int; True would otherwise land on 1970-01-01.
    assert coerce_date(True) is None
    assert coerce_date(False) is None


def test_junk_returns_none():
    assert coerce_date(None) is None
    assert coerce_date("") is None
    assert coerce_date("not a date") is None
    assert coerce_date(12) is None  # far outside any plausible epoch window


def test_first_that_parses_wins_not_first_that_is_truthy():
    """The trap: an unusable-but-truthy first candidate must not win.

    This is exactly the bug that makes every ad come back with
    days_running: null.
    """
    assert parse_first_date("garbage", "2024-04-05") == datetime(2024, 4, 5)
    assert parse_first_date(0, 1_712_345_678).year == 2024


def test_days_between_is_never_negative():
    assert days_between(datetime(2030, 1, 1), datetime(2020, 1, 1)) == 0
    assert days_between(None) is None
    assert days_between(datetime(2024, 1, 1), datetime(2024, 3, 1)) == 60


def test_normalize_reads_epoch_start_date_alongside_formatted_string():
    ad = normalize_ad(
        {
            "ad_archive_id": "123",
            "start_date": 1_712_345_678,
            "start_date_formatted": "2024-04-05",
            "is_active": True,
            "snapshot": {"body": {"text": "hello"}},
        }
    )
    assert ad["start_date"].startswith("2024-04-05")
    assert ad["days_running"] is not None and ad["days_running"] > 0


def test_finished_ad_measures_to_its_end_date_not_to_today():
    ad = normalize_ad(
        {
            "ad_archive_id": "124",
            "start_date": "2024-01-01",
            "end_date": "2024-03-01",
            "is_active": False,
            "snapshot": {},
        }
    )
    assert ad["days_running"] == 60
