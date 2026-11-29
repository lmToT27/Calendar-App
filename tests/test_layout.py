from itertools import combinations

from cal import _core
from cal.core.models import Event, to_core


def _layout(ranges):
    events = [to_core(Event(str(i), start, end)) for i, (start, end) in enumerate(ranges)]
    return _core.layout_events(events)


def test_layout_assigns_distinct_columns_to_overlaps():
    ranges = [(0, 10), (2, 8), (4, 12), (20, 30)]
    result = _layout(ranges)
    assert [(item.column, item.columns) for item in result] == [
        (0, 3), (1, 3), (2, 3), (0, 1)]


def test_layout_reuses_columns_after_an_event_ends():
    result = _layout([(0, 10), (10, 20), (5, 15)])
    assert [item.column for item in result] == [0, 0, 1]
    assert all(item.columns == 2 for item in result)


def test_layout_never_shares_a_column_between_overlaps():
    ranges = [(0, 20), (1, 4), (3, 9), (8, 15), (15, 20), (20, 21)]
    result = _layout(ranges)
    for left, right in combinations(range(len(ranges)), 2):
        overlaps = ranges[left][0] < ranges[right][1] and ranges[right][0] < ranges[left][1]
        if overlaps:
            assert result[left].column != result[right].column
