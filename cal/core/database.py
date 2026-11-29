from __future__ import annotations

import logging
import json
import sqlite3
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .models import Event

log = logging.getLogger(__name__)

MIGRATIONS: list[str] = [
    """
    CREATE TABLE events (
        id         INTEGER PRIMARY KEY,
        title      TEXT NOT NULL,
        start_ts   INTEGER NOT NULL,
        end_ts     INTEGER NOT NULL,
        all_day    INTEGER NOT NULL DEFAULT 0,
        notes      TEXT NOT NULL DEFAULT '',
        rrule      TEXT,
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL,
        CHECK (end_ts >= start_ts)
    );
    CREATE INDEX idx_events_start ON events(start_ts);

    CREATE TABLE reminders (
        id         INTEGER PRIMARY KEY,
        event_id   INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
        offset_min INTEGER NOT NULL,
        fired_at   INTEGER
    );

    CREATE TABLE exceptions (
        event_id       INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
        occurrence_ts  INTEGER NOT NULL,
        kind           TEXT NOT NULL CHECK (kind IN ('skip', 'override')),
        override_event TEXT,
        PRIMARY KEY (event_id, occurrence_ts)
    );
    """,
    """
    CREATE TABLE reminder_snoozes (
        id            INTEGER PRIMARY KEY,
        reminder_id   INTEGER NOT NULL REFERENCES reminders(id) ON DELETE CASCADE,
        occurrence_ts INTEGER NOT NULL,
        due_ts        INTEGER NOT NULL,
        dismissed_at  INTEGER
    );
    CREATE INDEX idx_snoozes_due ON reminder_snoozes(due_ts, dismissed_at);
    """,
    """
    CREATE TABLE reminder_firings (
        reminder_id   INTEGER NOT NULL REFERENCES reminders(id) ON DELETE CASCADE,
        occurrence_ts INTEGER NOT NULL,
        fired_at      INTEGER NOT NULL,
        PRIMARY KEY (reminder_id, occurrence_ts)
    );
    CREATE INDEX idx_reminders_event ON reminders(event_id);
    CREATE INDEX idx_firings_time ON reminder_firings(fired_at);
    """,
]


@dataclass(frozen=True)
class Reminder:
    id: int
    event_id: int
    offset_min: int
    fired_at: int | None = None


@dataclass(frozen=True)
class RecurrenceException:
    event_id: int
    occurrence_ts: int
    kind: str
    override_event: Event | None = None


class Database:
    def __init__(self, path: Path | str, backup_dir: Path | str | None = None):
        self.path = Path(path)
        self.backup_dir = (
            Path(backup_dir) if backup_dir else self.path.parent / "backups"
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def close(self) -> None:
        self.conn.close()

    # ---- migration -------------------------------------------------------
    def _migrate(self) -> None:
        current = self.conn.execute("PRAGMA user_version").fetchone()[0]
        target = len(MIGRATIONS)
        if current > target:
            raise RuntimeError(
                f"DB version {current} is newer than this app ({target})"
            )
        if current == target:
            return
        if current > 0:
            self._backup(current)
        for version in range(current, target):
            script = (
                "BEGIN;\n"
                f"{MIGRATIONS[version]}\n"
                f"PRAGMA user_version = {version + 1};\n"
                "COMMIT;"
            )
            try:
                self.conn.executescript(script)
            except sqlite3.Error:
                if self.conn.in_transaction:
                    self.conn.rollback()
                log.exception("Migration to v%d failed", version + 1)
                raise
            log.info("Migrated DB to v%d", version + 1)

    def _backup(self, version: int) -> Path:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = self.backup_dir / f"{self.path.stem}-v{version}-{stamp}.db"
        dst = sqlite3.connect(dest)
        try:
            self.conn.backup(dst)
        finally:
            dst.close()
        log.info("Backup written: %s", dest)
        return dest

    # ---- CRUD ------------------------------------------------------------
    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> Event:
        return Event(
            id=row["id"],
            title=row["title"],
            start_ts=row["start_ts"],
            end_ts=row["end_ts"],
            all_day=bool(row["all_day"]),
            notes=row["notes"],
            rrule=row["rrule"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def add_event(self, ev: Event) -> int:
        now = int(time.time())
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO events (title, start_ts, end_ts, all_day, notes,"
                " rrule, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (ev.title, ev.start_ts, ev.end_ts, int(ev.all_day), ev.notes,
                 ev.rrule, now, now),
            )
        new_id = cur.lastrowid
        assert new_id is not None
        ev.id, ev.created_at, ev.updated_at = new_id, now, now
        return new_id

    def restore_event(self, ev: Event) -> None:
        """Reinsert a deleted event snapshot with its original identity."""
        if ev.id is None:
            raise ValueError("Event has no id")
        with self.conn:
            self.conn.execute(
                "INSERT INTO events (id, title, start_ts, end_ts, all_day, notes,"
                " rrule, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (ev.id, ev.title, ev.start_ts, ev.end_ts, int(ev.all_day),
                 ev.notes, ev.rrule, ev.created_at, ev.updated_at),
            )

    def get_event(self, event_id: int) -> Event | None:
        row = self.conn.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
        return self._row_to_event(row) if row else None

    def update_event(self, ev: Event) -> None:
        if ev.id is None:
            raise ValueError("Event has no id")
        now = int(time.time())
        with self.conn:
            cur = self.conn.execute(
                "UPDATE events SET title=?, start_ts=?, end_ts=?, all_day=?,"
                " notes=?, rrule=?, updated_at=? WHERE id=?",
                (ev.title, ev.start_ts, ev.end_ts, int(ev.all_day), ev.notes,
                 ev.rrule, now, ev.id),
            )
        if cur.rowcount == 0:
            raise KeyError(ev.id)
        ev.updated_at = now

    def delete_event(self, event_id: int) -> bool:
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM events WHERE id = ?", (event_id,)
            )
        return cur.rowcount > 0

    def events_in_range(self, start_ts: int, end_ts: int) -> list[Event]:
        """Event giao với [start_ts, end_ts), cộng mọi event lặp bắt đầu
        trước end_ts (việc mở rộng các lần lặp làm ở recurrence, M5)."""
        rows = self.conn.execute(
            "SELECT * FROM events WHERE start_ts < :e AND"
            " (rrule IS NOT NULL OR end_ts > :s OR start_ts >= :s)"
            " ORDER BY start_ts, id",
            {"s": start_ts, "e": end_ts},
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def all_events(self) -> list[Event]:
        rows = self.conn.execute("SELECT * FROM events ORDER BY start_ts, id").fetchall()
        return [self._row_to_event(row) for row in rows]

    # ---- recurrence exceptions ----------------------------------------
    @staticmethod
    def _event_json(event: Event) -> str:
        data = asdict(event)
        data.pop("series_id", None)
        data.pop("occurrence_ts", None)
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    @staticmethod
    def _event_from_json(value: str | None) -> Event | None:
        if not value:
            return None
        data = json.loads(value)
        allowed = Event.__dataclass_fields__.keys()
        return Event(**{key: item for key, item in data.items() if key in allowed})

    def set_exception(
        self,
        event_id: int,
        occurrence_ts: int,
        kind: str,
        override_event: Event | None = None,
    ) -> None:
        if kind not in {"skip", "override"}:
            raise ValueError("kind must be 'skip' or 'override'")
        if kind == "override" and override_event is None:
            raise ValueError("override requires an event")
        payload = self._event_json(override_event) if override_event else None
        with self.conn:
            self.conn.execute(
                "INSERT INTO exceptions(event_id, occurrence_ts, kind, override_event)"
                " VALUES(?,?,?,?) ON CONFLICT(event_id, occurrence_ts) DO UPDATE SET"
                " kind=excluded.kind, override_event=excluded.override_event",
                (event_id, occurrence_ts, kind, payload),
            )

    def delete_exception(self, event_id: int, occurrence_ts: int) -> bool:
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM exceptions WHERE event_id=? AND occurrence_ts=?",
                (event_id, occurrence_ts),
            )
        return cursor.rowcount > 0

    def exceptions_for_events(
        self, event_ids: list[int], start_ts: int, end_ts: int,
    ) -> list[RecurrenceException]:
        if not event_ids:
            return []
        placeholders = ",".join("?" for _ in event_ids)
        rows = self.conn.execute(
            f"SELECT * FROM exceptions WHERE event_id IN ({placeholders})"
            " AND occurrence_ts>=? AND occurrence_ts<? ORDER BY occurrence_ts",
            (*event_ids, start_ts, end_ts),
        ).fetchall()
        return [
            RecurrenceException(
                row["event_id"], row["occurrence_ts"], row["kind"],
                self._event_from_json(row["override_event"]),
            )
            for row in rows
        ]

    def exceptions_for_event(self, event_id: int) -> list[RecurrenceException]:
        rows = self.conn.execute(
            "SELECT * FROM exceptions WHERE event_id=? ORDER BY occurrence_ts",
            (event_id,),
        ).fetchall()
        return [
            RecurrenceException(
                row["event_id"], row["occurrence_ts"], row["kind"],
                self._event_from_json(row["override_event"]),
            )
            for row in rows
        ]

    # ---- reminders ----------------------------------------------------
    def add_reminder(self, event_id: int, offset_min: int) -> int:
        if self.get_event(event_id) is None:
            raise KeyError(event_id)
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO reminders(event_id, offset_min) VALUES(?,?)",
                (event_id, offset_min),
            )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def reminders_for_event(self, event_id: int) -> list[Reminder]:
        rows = self.conn.execute(
            "SELECT * FROM reminders WHERE event_id=? ORDER BY offset_min DESC, id",
            (event_id,),
        ).fetchall()
        return [Reminder(row["id"], row["event_id"], row["offset_min"], row["fired_at"])
                for row in rows]

    def delete_reminder(self, reminder_id: int) -> bool:
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM reminders WHERE id=?", (reminder_id,))
        return cursor.rowcount > 0

    def reminder_fired(self, reminder_id: int, occurrence_ts: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM reminder_firings WHERE reminder_id=? AND occurrence_ts=?",
            (reminder_id, occurrence_ts),
        ).fetchone()
        return row is not None

    def mark_reminder_fired(
        self, reminder_id: int, occurrence_ts: int, fired_at: int | None = None,
    ) -> None:
        fired_at = int(time.time()) if fired_at is None else fired_at
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO reminder_firings"
                "(reminder_id, occurrence_ts, fired_at) VALUES(?,?,?)",
                (reminder_id, occurrence_ts, fired_at),
            )
            self.conn.execute(
                "UPDATE reminders SET fired_at=? WHERE id=?", (fired_at, reminder_id))

    def add_snooze(
        self, reminder_id: int, occurrence_ts: int, due_ts: int,
    ) -> int:
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO reminder_snoozes(reminder_id, occurrence_ts, due_ts)"
                " VALUES(?,?,?)", (reminder_id, occurrence_ts, due_ts))
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def due_snoozes(self, now_ts: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT s.*, r.event_id, r.offset_min FROM reminder_snoozes s"
            " JOIN reminders r ON r.id=s.reminder_id"
            " WHERE s.dismissed_at IS NULL AND s.due_ts<=? ORDER BY s.due_ts",
            (now_ts,),
        ).fetchall()

    def dismiss_snooze(self, snooze_id: int, dismissed_at: int | None = None) -> None:
        dismissed_at = int(time.time()) if dismissed_at is None else dismissed_at
        with self.conn:
            self.conn.execute(
                "UPDATE reminder_snoozes SET dismissed_at=? WHERE id=?",
                (dismissed_at, snooze_id),
            )

    def backup(self) -> Path:
        """Create an explicit backup of the current database."""
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        return self._backup(version)

    def backup_if_due(self, interval_hours: int, now: float | None = None) -> Path | None:
        now = time.time() if now is None else now
        newest = max(
            (path.stat().st_mtime for path in self.backup_dir.glob("*.db")),
            default=0.0,
        ) if self.backup_dir.exists() else 0.0
        if newest and now - newest < interval_hours * 3600:
            return None
        return self.backup()
