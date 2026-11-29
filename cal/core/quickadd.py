"""Convert natural-language parser results into persistent events."""
from __future__ import annotations

from datetime import tzinfo

from .dateparser import ParseResult, parse
from .models import Event
from .timeutil import all_day_date_range, local_datetime_to_timestamp


class QuickAddError(ValueError):
    """The quick-add sentence is incomplete or ambiguous."""


def parse_result_to_event(
    result: ParseResult,
    tz: tzinfo | None = None,
) -> Event:
    """Validate a parser result and convert its local values to CAL storage."""
    title = result.title.strip()
    if not title:
        raise QuickAddError("Hãy nhập tiêu đề event")
    if result.start is None or result.end is None:
        raise QuickAddError("Hãy thêm ngày hoặc giờ, ví dụ: mai 9h")
    if result.end < result.start:
        raise QuickAddError("Thời gian kết thúc không hợp lệ")

    if result.all_day:
        start_ts, end_ts = all_day_date_range(
            result.start.date(), result.end.date())
    else:
        start_ts = local_datetime_to_timestamp(result.start, tz)
        end_ts = local_datetime_to_timestamp(result.end, tz)

    return Event(
        title=title,
        start_ts=start_ts,
        end_ts=end_ts,
        all_day=result.all_day,
        rrule=result.rrule,
    )


def quick_add_event(
    text: str,
    *,
    tz: tzinfo | None = None,
    now=None,
) -> Event:
    """Parse and convert a sentence in one call."""
    return parse_result_to_event(parse(text, now=now), tz)
