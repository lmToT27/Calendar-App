from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from cal.core.dateparser import Span, parse
from cal.core.quickadd import QuickAddError, parse_result_to_event, quick_add_event
from cal.ui.quickadd import preview_text, span_segments

NOW = datetime(2026, 10, 20, 10)
HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_parser_extensions_for_quick_add():
    result = parse("Họp 20 tháng 10 năm 2027 3 giờ chiều trong 30 phút", NOW)
    assert result.title == "Họp"
    assert result.start == datetime(2027, 10, 20, 15)
    assert result.end == datetime(2027, 10, 20, 15, 30)
    assert [span.kind for span in result.spans] == ["date", "time", "duration"]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Tập gym mỗi ngày 18h trong 5 lần", "FREQ=DAILY;COUNT=5"),
        ("Họp hàng tuần thứ 6 15h đến ngày 30/10/2026",
         "FREQ=WEEKLY;BYDAY=FR;UNTIL=20261030"),
    ],
)
def test_recurrence_limits(text, expected):
    assert parse(text, NOW).rrule == expected


def test_timed_quick_add_converts_local_time_to_epoch():
    event = quick_add_event("Họp mai 9h", tz=HCM, now=NOW)
    assert datetime.fromtimestamp(event.start_ts, UTC) == datetime(
        2026, 10, 21, 2, tzinfo=UTC)
    assert event.end_ts - event.start_ts == 3600


def test_all_day_quick_add_uses_utc_midnight():
    event = quick_add_event("Nghỉ mai cả ngày", tz=HCM, now=NOW)
    assert datetime.fromtimestamp(event.start_ts, UTC) == datetime(
        2026, 10, 21, tzinfo=UTC)
    assert event.end_ts - event.start_ts == 86400


@pytest.mark.parametrize("text", ["", "Chỉ có tiêu đề"])
def test_incomplete_quick_add_is_rejected(text):
    with pytest.raises(QuickAddError):
        parse_result_to_event(parse(text, NOW), HCM)


def test_preview_and_highlight_segments():
    result = parse("Họp mai 9h", NOW)
    assert preview_text(result) == "Họp\n21/10/2026 · 09:00–10:00"
    assert span_segments(result.text, result.spans) == [
        ("Họp ", None), ("mai", "date"), (" ", None), ("9h", "time")]


def test_span_segments_clamps_bad_spans():
    assert span_segments("abc", [Span("date", -2, 99)]) == [("abc", "date")]
