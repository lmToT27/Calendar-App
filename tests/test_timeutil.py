from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from cal.core.timeutil import (
    all_day_date_range,
    all_day_date_to_timestamp,
    all_day_timestamp_to_date,
    local_date_range,
    local_datetime_to_timestamp,
    local_day_range,
    timestamp_to_local_datetime,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
NEW_YORK = ZoneInfo("America/New_York")


def test_local_datetime_round_trip():
    local = datetime(2026, 11, 28, 15, 30)
    timestamp = local_datetime_to_timestamp(local, HCM)

    assert timestamp_to_local_datetime(timestamp, HCM) == local
    assert datetime.fromtimestamp(timestamp, UTC) == datetime(
        2026, 11, 28, 8, 30, tzinfo=UTC)


def test_aware_datetime_identifies_its_own_timezone():
    aware = datetime(2026, 11, 28, 15, 30, tzinfo=HCM)

    assert local_datetime_to_timestamp(aware) == int(aware.timestamp())
    with pytest.raises(ValueError, match="aware datetime"):
        local_datetime_to_timestamp(aware, HCM)


def test_local_date_range_uses_exclusive_end():
    start, end = local_date_range(date(2026, 11, 28), date(2026, 11, 30), HCM)

    assert timestamp_to_local_datetime(start, HCM) == datetime(2026, 11, 28)
    assert timestamp_to_local_datetime(end, HCM) == datetime(2026, 11, 30)
    assert end - start == 2 * 24 * 60 * 60


@pytest.mark.parametrize(
    "day, expected_hours",
    [
        (date(2026, 3, 8), 23),   # clocks move forward
        (date(2026, 11, 1), 25),  # clocks move backward
    ],
)
def test_local_day_range_respects_dst(day, expected_hours):
    start, end = local_day_range(day, NEW_YORK)

    assert timestamp_to_local_datetime(start, NEW_YORK).date() == day
    assert timestamp_to_local_datetime(end, NEW_YORK).date() == day.replace(
        day=day.day + 1)
    assert end - start == expected_hours * 60 * 60


def test_all_day_range_is_encoded_as_utc_dates():
    start, end = all_day_date_range(date(2026, 3, 8), date(2026, 3, 10))

    assert datetime.fromtimestamp(start, UTC) == datetime(2026, 3, 8, tzinfo=UTC)
    assert datetime.fromtimestamp(end, UTC) == datetime(2026, 3, 10, tzinfo=UTC)
    assert all_day_timestamp_to_date(start) == date(2026, 3, 8)
    assert all_day_timestamp_to_date(end) == date(2026, 3, 10)


def test_all_day_date_does_not_shift_to_previous_local_day():
    timestamp = all_day_date_to_timestamp(date(2026, 3, 8))

    assert timestamp_to_local_datetime(timestamp, NEW_YORK).date() == date(2026, 3, 7)
    assert all_day_timestamp_to_date(timestamp) == date(2026, 3, 8)


@pytest.mark.parametrize("convert", [local_date_range, all_day_date_range])
def test_date_range_rejects_reversed_dates(convert):
    with pytest.raises(ValueError, match="end date"):
        convert(date(2026, 11, 29), date(2026, 11, 28))
