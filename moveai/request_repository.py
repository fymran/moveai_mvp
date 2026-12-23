"""SQLite persistence for the local MoveAI passenger-request prototype."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "moveai.db"


def configured_database_path() -> Path:
    """Return MOVEAI_DB_PATH, or the ignored local data/moveai.db default.

    Relative override paths are resolved from the project root.
    """
    configured = os.environ.get("MOVEAI_DB_PATH", "").strip()
    if not configured:
        return DEFAULT_DATABASE_PATH
    path = Path(configured).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


class RideRequestRepository:
    """Small, connection-per-operation repository using parameterized SQL."""

    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(str(self.database_path), timeout=10.0)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            if immediate:
                connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _migrate_ride_requests_table(self) -> None:
        """Rebuild ride_requests safely even when child foreign-key tables exist."""
        connection = sqlite3.connect(str(self.database_path), timeout=10.0)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = OFF")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                CREATE TABLE ride_requests_migration (
                    row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id TEXT NOT NULL UNIQUE,
                    passenger_id TEXT NOT NULL CHECK (length(trim(passenger_id)) > 0),
                    pickup TEXT NOT NULL,
                    destination TEXT NOT NULL CHECK (destination = 'Transit Station'),
                    departure_min REAL NOT NULL CHECK (departure_min >= 0 AND departure_min < 1440),
                    passenger_count INTEGER NOT NULL CHECK (passenger_count > 0),
                    status TEXT NOT NULL CHECK (
                        status IN (
                            'submitted', 'cancelled', 'planned',
                            'assigned', 'in_progress', 'completed'
                        )
                    ),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                INSERT INTO ride_requests_migration (
                    row_id, request_id, passenger_id, pickup, destination,
                    departure_min, passenger_count, status, created_at, updated_at
                )
                SELECT row_id, request_id, passenger_id, pickup, destination,
                       departure_min, passenger_count, status, created_at, updated_at
                FROM ride_requests ORDER BY row_id ASC
                """
            )
            connection.execute("DROP TABLE ride_requests")
            connection.execute(
                "ALTER TABLE ride_requests_migration RENAME TO ride_requests"
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_ride_requests_passenger_order
                    ON ride_requests (passenger_id, row_id)
                """
            )
            fk_issues = connection.execute("PRAGMA foreign_key_check").fetchall()
            if fk_issues:
                raise RuntimeError("Foreign key integrity check failed during ride_requests migration")
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        with self.transaction() as connection:
            yield connection

    def initialize(self) -> None:
        """Create schema and migrate the request status constraint safely."""
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        needs_migration = False
        with self.transaction(immediate=True) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS ride_requests (
                    row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id TEXT NOT NULL UNIQUE,
                    passenger_id TEXT NOT NULL CHECK (length(trim(passenger_id)) > 0),
                    pickup TEXT NOT NULL,
                    destination TEXT NOT NULL CHECK (destination = 'Transit Station'),
                    departure_min REAL NOT NULL CHECK (departure_min >= 0 AND departure_min < 1440),
                    passenger_count INTEGER NOT NULL CHECK (passenger_count > 0),
                    status TEXT NOT NULL CHECK (
                        status IN (
                            'submitted', 'cancelled', 'planned',
                            'assigned', 'in_progress', 'completed'
                        )
                    ),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            schema = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'ride_requests'"
            ).fetchone()["sql"]
            lowered = schema.lower()
            if not all(
                token in lowered
                for token in ("'planned'", "'assigned'", "'in_progress'", "'completed'")
            ):
                if "'submitted'" not in lowered or "'cancelled'" not in lowered:
                    raise RuntimeError("Unsupported ride_requests schema; refusing automatic migration")
                needs_migration = True
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_ride_requests_passenger_order
                    ON ride_requests (passenger_id, row_id)
                """
            )
        if needs_migration:
            self._migrate_ride_requests_table()

    def insert_request(self, request: dict[str, Any]) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO ride_requests (
                    request_id, passenger_id, pickup, destination, departure_min,
                    passenger_count, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request["request_id"], request["passenger_id"], request["pickup"],
                    request["destination"], request["departure_min"],
                    request["passenger_count"], request["status"],
                    request["created_at"], request["updated_at"],
                ),
            )

    def list_requests(self, passenger_id: str | None = None) -> list[dict[str, Any]]:
        columns = (
            "request_id, passenger_id, pickup, destination, departure_min, "
            "passenger_count, status, created_at, updated_at"
        )
        with self._connection() as connection:
            if passenger_id is None:
                rows = connection.execute(
                    f"SELECT {columns} FROM ride_requests ORDER BY row_id ASC"
                ).fetchall()
            else:
                rows = connection.execute(
                    f"SELECT {columns} FROM ride_requests "
                    "WHERE passenger_id = ? ORDER BY row_id ASC",
                    (passenger_id,),
                ).fetchall()
        return [dict(row) for row in rows]

    def list_submitted_requests(self) -> list[dict[str, Any]]:
        columns = (
            "request_id, passenger_id, pickup, destination, departure_min, "
            "passenger_count, status, created_at, updated_at"
        )
        with self._connection() as connection:
            rows = connection.execute(
                f"SELECT {columns} FROM ride_requests "
                "WHERE status = ? ORDER BY row_id ASC",
                ("submitted",),
            ).fetchall()
        return [dict(row) for row in rows]

    def cancel_submitted_request(
        self, request_id: str, passenger_id: str, updated_at: str
    ) -> bool:
        """Atomically transition an owner's submitted request to cancelled."""
        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE ride_requests
                SET status = ?, updated_at = ?
                WHERE request_id = ? AND passenger_id = ? AND status = ?
                """,
                ("cancelled", updated_at, request_id, passenger_id, "submitted"),
            )
            return cursor.rowcount == 1
