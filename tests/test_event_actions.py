import sqlite3
from dataclasses import replace

import pytest

from cal.core.commands import History
from cal.core.database import Database
from cal.core.event_actions import (
    AddEventAction,
    DeleteEventAction,
    UpdateEventAction,
)
from cal.core.models import Event


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "cal.db")
    yield database
    database.close()


def test_add_event_undo_redo_preserves_id(db):
    history = History()
    action = AddEventAction(db, Event("Meeting", 100, 200, notes="Room 3"))

    history.perform(action)
    event_id = action.event.id
    assert event_id is not None
    assert db.get_event(event_id).title == "Meeting"

    assert history.undo() is action
    assert db.get_event(event_id) is None

    assert history.redo() is action
    restored = db.get_event(event_id)
    assert restored is not None
    assert restored.id == event_id
    assert restored.notes == "Room 3"


def test_add_event_undo_redo_restores_reminders(db):
    history = History()
    action = AddEventAction(db, Event("Meeting", 100, 200), (10, 30))
    history.perform(action)
    event_id = action.event.id
    assert [item.offset_min for item in db.reminders_for_event(event_id)] == [30, 10]
    history.undo()
    assert db.reminders_for_event(event_id) == []
    history.redo()
    assert [item.offset_min for item in db.reminders_for_event(event_id)] == [30, 10]


def test_update_event_undo_redo_uses_snapshot(db):
    original = Event("Before", 100, 200, notes="old")
    event_id = db.add_event(original)
    edited = replace(original, title="After", start_ts=300, end_ts=400, notes="new")
    action = UpdateEventAction(db, edited)
    history = History()

    history.perform(action)
    assert db.get_event(event_id).title == "After"
    assert db.get_event(event_id).start_ts == 300

    edited.title = "Mutated outside action"
    assert history.undo() is action
    restored = db.get_event(event_id)
    assert (restored.title, restored.start_ts, restored.notes) == ("Before", 100, "old")

    assert history.redo() is action
    redone = db.get_event(event_id)
    assert (redone.title, redone.start_ts, redone.notes) == ("After", 300, "new")


def test_delete_event_undo_redo_preserves_snapshot_and_id(db):
    event = Event("Delete me", 100, 200, all_day=True, rrule="FREQ=DAILY")
    event_id = db.add_event(event)
    action = DeleteEventAction(db, event_id)
    history = History()

    history.perform(action)
    assert action.label == "Xóa event: Delete me"
    assert db.get_event(event_id) is None

    assert history.undo() is action
    restored = db.get_event(event_id)
    assert restored is not None
    assert restored.id == event_id
    assert restored.all_day is True
    assert restored.rrule == "FREQ=DAILY"

    assert history.redo() is action
    assert db.get_event(event_id) is None


@pytest.mark.parametrize(
    "action",
    [
        lambda db: UpdateEventAction(db, Event("missing", 1, 2, id=999)),
        lambda db: DeleteEventAction(db, 999),
    ],
)
def test_missing_event_is_not_recorded_in_history(db, action):
    history = History()

    with pytest.raises(KeyError):
        history.perform(action(db))

    assert not history.can_undo


def test_add_rejects_an_existing_identity_without_changing_db(db):
    history = History()
    action = AddEventAction(db, Event("bad", 1, 2, id=5))

    with pytest.raises(ValueError, match="must not already have an id"):
        history.perform(action)

    assert db.get_event(5) is None
    assert not history.can_undo


def test_restore_event_rejects_duplicate_id(db):
    event = Event("one", 1, 2)
    db.add_event(event)

    with pytest.raises(sqlite3.IntegrityError):
        db.restore_event(replace(event, title="duplicate"))
