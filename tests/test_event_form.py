from dataclasses import replace
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from cal.core.models import Event
from cal.core.timeutil import all_day_date_range, local_datetime_to_timestamp
from cal.ui.event_form import (
    EventFormData,
    FormValidationError,
    event_display_date,
    event_to_form_data,
    form_data_to_event,
    new_event_form_data,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_new_event_form_defaults_to_selected_day():
    data = new_event_form_data(date(2026, 11, 29))

    assert data.start_date == "2026-11-29"
    assert data.end_date == "2026-11-29"
    assert (data.start_time, data.end_time) == ("09:00", "10:00")


def test_timed_form_round_trip_preserves_metadata():
    start = local_datetime_to_timestamp(datetime(2026, 11, 29, 23, 30), HCM)
    end = local_datetime_to_timestamp(datetime(2026, 11, 30, 1, 0), HCM)
    original = Event(
        "Before", start, end, notes="note", rrule="FREQ=DAILY",
        id=7, created_at=10, updated_at=20)
    data = replace(
        event_to_form_data(original, HCM), title=" After ", notes=" changed ")

    result = form_data_to_event(data, original, HCM)

    assert (result.start_ts, result.end_ts) == (start, end)
    assert (result.title, result.notes) == ("After", "changed")
    assert (result.id, result.rrule) == (7, "FREQ=DAILY")
    assert (result.created_at, result.updated_at) == (10, 20)


def test_all_day_form_uses_inclusive_last_day_and_utc_storage():
    data = EventFormData(
        "Holiday", "2026-12-24", "", "2026-12-26", "", all_day=True)

    event = form_data_to_event(data, tz=HCM)
    expected = all_day_date_range(date(2026, 12, 24), date(2026, 12, 27))

    assert (event.start_ts, event.end_ts) == expected
    assert datetime.fromtimestamp(event.start_ts, UTC).date() == date(2026, 12, 24)
    assert event_to_form_data(event, HCM).end_date == "2026-12-26"
    assert event_display_date(event, HCM) == date(2026, 12, 24)


def test_event_display_date_uses_local_day_for_timed_event():
    start = local_datetime_to_timestamp(datetime(2026, 11, 29, 0, 30), HCM)
    event = Event("Early", start, start + 3600)

    assert event_display_date(event, HCM) == date(2026, 11, 29)


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"title": "   "}, "Tiêu đề"),
        ({"start_date": "29/11/2026"}, "YYYY-MM-DD"),
        ({"start_date": "2026-02-30"}, "không hợp lệ"),
        ({"start_time": "9:00"}, "HH:MM"),
        ({"start_time": "25:00"}, "không hợp lệ"),
        ({"end_date": "2026-11-28"}, "Ngày kết thúc"),
        ({"end_time": "08:00"}, "Thời gian kết thúc"),
    ],
)
def test_form_validation(changes, message):
    valid = EventFormData(
        "Meeting", "2026-11-29", "09:00", "2026-11-29", "10:00")

    with pytest.raises(FormValidationError, match=message):
        form_data_to_event(replace(valid, **changes), tz=HCM)


def test_all_day_form_ignores_time_fields():
    data = EventFormData(
        "Holiday", "2026-11-29", "bad", "2026-11-29", "bad", all_day=True)

    event = form_data_to_event(data, tz=HCM)

    assert event.all_day is True
