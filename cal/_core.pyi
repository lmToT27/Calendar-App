from typing import Optional

class Event:
    id: Optional[int]
    title: str
    start_ts: int
    end_ts: int
    all_day: bool
    notes: str
    rrule: Optional[str]
    created_at: int
    updated_at: int
    def __init__(
        self,
        title: str,
        start_ts: int,
        end_ts: int,
        all_day: bool = False,
        notes: str = "",
        rrule: Optional[str] = None,
        id: Optional[int] = None,
        created_at: int = 0,
        updated_at: int = 0,
    ) -> None: ...
    def __eq__(self, other: object) -> bool: ...

def add(a: int, b: int) -> int: ...
def sort_events(events: list[Event]) -> list[Event]: ...

class LayoutItem:
    index: int
    column: int
    columns: int

def layout_events(events: list[Event]) -> list[LayoutItem]: ...
def expand_recurrence_days(
    start_ordinal: int,
    range_start_ordinal: int,
    range_end_ordinal: int,
    frequency: str,
    interval: int = 1,
    by_weekdays: list[int] = [],
    count: Optional[int] = None,
    until_ordinal: Optional[int] = None,
) -> list[int]: ...

class Match:
    index: int
    score: int
    positions: list[int]

def fuzzy_search(query: str, candidates: list[str], limit: int = 50) -> list[Match]: ...
