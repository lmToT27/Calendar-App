"""Undoable event mutations backed by :mod:`cal.core.database`."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .database import Database
from .models import Event


@dataclass
class AddEventAction:
    db: Database
    event: Event
    label: str = field(init=False)
    _snapshot: Event | None = field(default=None, init=False, repr=False)
    _present: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self.event = replace(self.event)
        self.label = f"Thêm event: {self.event.title}"

    def do(self) -> None:
        if self._present:
            raise RuntimeError("Event has already been added")
        if self._snapshot is None:
            if self.event.id is not None:
                raise ValueError("A new event must not already have an id")
            self.db.add_event(self.event)
            self._snapshot = replace(self.event)
        else:
            self.db.restore_event(self._snapshot)
            self.event = replace(self._snapshot)
        self._present = True

    def undo(self) -> None:
        if not self._present or self.event.id is None:
            raise RuntimeError("Event is not currently present")
        if not self.db.delete_event(self.event.id):
            raise KeyError(self.event.id)
        self._present = False


@dataclass
class UpdateEventAction:
    db: Database
    event: Event
    label: str = field(init=False)
    _before: Event | None = field(default=None, init=False, repr=False)
    _applied: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self.event = replace(self.event)
        self.label = f"Sửa event: {self.event.title}"

    def do(self) -> None:
        if self._applied:
            raise RuntimeError("Event update has already been applied")
        if self.event.id is None:
            raise ValueError("Event has no id")
        if self._before is None:
            current = self.db.get_event(self.event.id)
            if current is None:
                raise KeyError(self.event.id)
            self._before = replace(current)
        self.db.update_event(replace(self.event))
        self._applied = True

    def undo(self) -> None:
        if not self._applied or self._before is None:
            raise RuntimeError("Event update is not currently applied")
        self.db.update_event(replace(self._before))
        self._applied = False


@dataclass
class DeleteEventAction:
    db: Database
    event_id: int
    label: str = field(default="Xóa event", init=False)
    _snapshot: Event | None = field(default=None, init=False, repr=False)
    _deleted: bool = field(default=False, init=False, repr=False)

    @property
    def event(self) -> Event | None:
        return replace(self._snapshot) if self._snapshot is not None else None

    def do(self) -> None:
        if self._deleted:
            raise RuntimeError("Event has already been deleted")
        if self._snapshot is None:
            current = self.db.get_event(self.event_id)
            if current is None:
                raise KeyError(self.event_id)
            self._snapshot = replace(current)
            self.label = f"Xóa event: {current.title}"
        if not self.db.delete_event(self.event_id):
            raise KeyError(self.event_id)
        self._deleted = True

    def undo(self) -> None:
        if not self._deleted or self._snapshot is None:
            raise RuntimeError("Event is not currently deleted")
        self.db.restore_event(self._snapshot)
        self._deleted = False
