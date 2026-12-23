"""SQLite persistence for MoveAI vehicles, demo actors, route assignments, stops, and trip events."""
from __future__ import annotations

from typing import Any

from moveai.request_repository import RideRequestRepository


DEFAULT_DEMO_ACTORS: tuple[tuple[str, str, str], ...] = (
    ("demo-passenger-1", "Aisyah (Resident · North/Lake)", "passenger"),
    ("demo-passenger-2", "Daniel (Resident · Park/Central)", "passenger"),
    ("demo-passenger-3", "Mei Ling (Resident · East/West)", "passenger"),
    ("demo-operator-1", "Hafiy (Township Dispatch Operator)", "operator"),
    ("demo-driver-1", "Encik Kamal (Shuttle Driver 01)", "driver"),
    ("demo-driver-2", "Puan Suraya (Shuttle Driver 02)", "driver"),
    ("demo-driver-3", "Encik Rajan (Shuttle Driver 03)", "driver"),
)

DEFAULT_VEHICLES: tuple[tuple[str, str, int], ...] = (
    ("SHUTTLE-01", "Elmina Green Van 01", 6),
    ("SHUTTLE-02", "Elmina Green Van 02", 6),
    ("SHUTTLE-03", "Elmina Mini-Shuttle 03", 8),
    ("SHUTTLE-04", "Elmina Transit Coaster 04", 12),
)


class DispatchRepository:
    """Transactional persistence for vehicle fleet, driver assignments, and trip execution."""

    def __init__(self, request_repository: RideRequestRepository):
        self.request_repository = request_repository

    def initialize(self, seed_defaults: bool = True, now_utc: str = "2026-10-27T00:00:00+00:00") -> None:
        with self.request_repository.transaction(immediate=True) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS demo_actors (
                    actor_id TEXT PRIMARY KEY CHECK (length(trim(actor_id)) > 0),
                    display_name TEXT NOT NULL CHECK (length(trim(display_name)) > 0),
                    role TEXT NOT NULL CHECK (role IN ('passenger', 'operator', 'driver')),
                    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS vehicles (
                    vehicle_id TEXT PRIMARY KEY CHECK (length(trim(vehicle_id)) > 0),
                    label TEXT NOT NULL CHECK (length(trim(label)) > 0),
                    seat_capacity INTEGER NOT NULL CHECK (seat_capacity > 0),
                    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS route_assignments (
                    assignment_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES planning_runs(run_id),
                    route_id TEXT NOT NULL CHECK (length(trim(route_id)) > 0),
                    vehicle_id TEXT NOT NULL REFERENCES vehicles(vehicle_id),
                    driver_id TEXT NOT NULL REFERENCES demo_actors(actor_id),
                    assigned_by TEXT NOT NULL REFERENCES demo_actors(actor_id),
                    status TEXT NOT NULL CHECK (status IN ('assigned', 'in_progress', 'completed')),
                    passenger_total INTEGER NOT NULL CHECK (passenger_total > 0),
                    vehicle_km REAL NOT NULL CHECK (vehicle_km >= 0),
                    route_snapshot_json TEXT NOT NULL,
                    assigned_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    updated_at TEXT NOT NULL,
                    UNIQUE (run_id, route_id),
                    CHECK (
                        (status = 'assigned' AND started_at IS NULL AND completed_at IS NULL) OR
                        (status = 'in_progress' AND started_at IS NOT NULL AND completed_at IS NULL) OR
                        (status = 'completed' AND started_at IS NOT NULL AND completed_at IS NOT NULL)
                    )
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS assignment_stops (
                    assignment_id TEXT NOT NULL REFERENCES route_assignments(assignment_id),
                    stop_order INTEGER NOT NULL CHECK (stop_order >= 0),
                    stop_type TEXT NOT NULL CHECK (stop_type IN ('pickup', 'dropoff')),
                    location TEXT NOT NULL,
                    request_id TEXT REFERENCES ride_requests(request_id),
                    planned_time_min REAL NOT NULL CHECK (planned_time_min >= 0),
                    passenger_delta INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('pending', 'completed')),
                    completed_at TEXT,
                    PRIMARY KEY (assignment_id, stop_order),
                    CHECK (
                        (status = 'pending' AND completed_at IS NULL) OR
                        (status = 'completed' AND completed_at IS NOT NULL)
                    )
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS trip_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    assignment_id TEXT NOT NULL REFERENCES route_assignments(assignment_id),
                    run_id TEXT NOT NULL REFERENCES planning_runs(run_id),
                    request_id TEXT REFERENCES ride_requests(request_id),
                    actor_id TEXT NOT NULL REFERENCES demo_actors(actor_id),
                    actor_role TEXT NOT NULL CHECK (actor_role IN ('passenger', 'operator', 'driver')),
                    event_type TEXT NOT NULL CHECK (
                        event_type IN ('route_assigned', 'trip_started', 'stop_completed', 'trip_completed')
                    ),
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_assignments_driver_status "
                "ON route_assignments (driver_id, status, assigned_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_assignments_vehicle_status "
                "ON route_assignments (vehicle_id, status)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_trip_events_assignment "
                "ON trip_events (assignment_id, event_id ASC)"
            )

            if seed_defaults:
                for actor_id, display_name, role in DEFAULT_DEMO_ACTORS:
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO demo_actors (actor_id, display_name, role, active, created_at)
                        VALUES (?, ?, ?, 1, ?)
                        """,
                        (actor_id, display_name, role, now_utc),
                    )
                for vehicle_id, label, seat_capacity in DEFAULT_VEHICLES:
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO vehicles (vehicle_id, label, seat_capacity, active, created_at)
                        VALUES (?, ?, ?, 1, ?)
                        """,
                        (vehicle_id, label, seat_capacity, now_utc),
                    )

    def get_actor(self, actor_id: str) -> dict[str, Any] | None:
        with self.request_repository.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM demo_actors WHERE actor_id = ?", (actor_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_actors(self, role: str | None = None, active_only: bool = True) -> list[dict[str, Any]]:
        query = "SELECT * FROM demo_actors WHERE 1=1"
        params: list[Any] = []
        if role is not None:
            query += " AND role = ?"
            params.append(role)
        if active_only:
            query += " AND active = 1"
        query += " ORDER BY actor_id ASC"
        with self.request_repository.transaction() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def list_vehicles(self, active_only: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM vehicles"
        if active_only:
            query += " WHERE active = 1"
        query += " ORDER BY seat_capacity ASC, vehicle_id ASC"
        with self.request_repository.transaction() as connection:
            rows = connection.execute(query).fetchall()
        return [dict(row) for row in rows]

    def get_vehicle(self, vehicle_id: str) -> dict[str, Any] | None:
        with self.request_repository.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM vehicles WHERE vehicle_id = ?", (vehicle_id,)
            ).fetchone()
        return dict(row) if row else None

    def insert_vehicle(self, vehicle: dict[str, Any]) -> dict[str, Any]:
        with self.request_repository.transaction(immediate=True) as connection:
            existing = connection.execute(
                "SELECT 1 FROM vehicles WHERE vehicle_id = ?", (vehicle["vehicle_id"],)
            ).fetchone()
            if existing:
                raise ValueError(f"Vehicle {vehicle['vehicle_id']!r} already exists")
            connection.execute(
                """
                INSERT INTO vehicles (vehicle_id, label, seat_capacity, active, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    vehicle["vehicle_id"],
                    vehicle["label"],
                    vehicle["seat_capacity"],
                    1 if vehicle.get("active", True) else 0,
                    vehicle["created_at"],
                ),
            )
            row = connection.execute(
                "SELECT * FROM vehicles WHERE vehicle_id = ?", (vehicle["vehicle_id"],)
            ).fetchone()
        return dict(row)

    def set_vehicle_active(self, vehicle_id: str, active: bool) -> dict[str, Any]:
        with self.request_repository.transaction(immediate=True) as connection:
            row = connection.execute(
                "SELECT * FROM vehicles WHERE vehicle_id = ?", (vehicle_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"Vehicle {vehicle_id!r} was not found")
            if not active:
                active_assignment = connection.execute(
                    """
                    SELECT assignment_id FROM route_assignments
                    WHERE vehicle_id = ? AND status IN ('assigned', 'in_progress')
                    """,
                    (vehicle_id,),
                ).fetchone()
                if active_assignment:
                    raise ValueError(
                        "Cannot deactivate a vehicle while it has an active route assignment"
                    )
            connection.execute(
                "UPDATE vehicles SET active = ? WHERE vehicle_id = ?",
                (1 if active else 0, vehicle_id),
            )
            updated = connection.execute(
                "SELECT * FROM vehicles WHERE vehicle_id = ?", (vehicle_id,)
            ).fetchone()
        return dict(updated)

    def create_assignment(
        self,
        assignment: dict[str, Any],
        stops: list[dict[str, Any]],
        request_ids: list[str],
        assigned_at: str,
    ) -> dict[str, Any]:
        with self.request_repository.transaction(immediate=True) as connection:
            run_row = connection.execute(
                "SELECT status FROM planning_runs WHERE run_id = ?",
                (assignment["run_id"],),
            ).fetchone()
            if run_row is None:
                raise ValueError("Planning run was not found")
            if run_row["status"] != "approved":
                raise ValueError("Only approved planning runs can be dispatched")

            duplicate = connection.execute(
                "SELECT 1 FROM route_assignments WHERE run_id = ? AND route_id = ?",
                (assignment["run_id"], assignment["route_id"]),
            ).fetchone()
            if duplicate:
                raise ValueError(
                    f"Route {assignment['route_id']} in this planning run is already assigned"
                )

            vehicle_row = connection.execute(
                "SELECT * FROM vehicles WHERE vehicle_id = ?",
                (assignment["vehicle_id"],),
            ).fetchone()
            if vehicle_row is None or not vehicle_row["active"]:
                raise ValueError("Selected vehicle does not exist or is inactive")
            if int(vehicle_row["seat_capacity"]) < int(assignment["passenger_total"]):
                raise ValueError(
                    f"Vehicle capacity ({vehicle_row['seat_capacity']}) is insufficient "
                    f"for route passengers ({assignment['passenger_total']})"
                )

            vehicle_busy = connection.execute(
                """
                SELECT assignment_id FROM route_assignments
                WHERE vehicle_id = ? AND status IN ('assigned', 'in_progress')
                """,
                (assignment["vehicle_id"],),
            ).fetchone()
            if vehicle_busy:
                raise ValueError(
                    f"Vehicle {assignment['vehicle_id']} already has an active assignment"
                )

            driver_row = connection.execute(
                "SELECT * FROM demo_actors WHERE actor_id = ?",
                (assignment["driver_id"],),
            ).fetchone()
            if driver_row is None or not driver_row["active"] or driver_row["role"] != "driver":
                raise ValueError("Selected driver does not exist or is not an active driver")

            driver_busy = connection.execute(
                """
                SELECT assignment_id FROM route_assignments
                WHERE driver_id = ? AND status IN ('assigned', 'in_progress')
                """,
                (assignment["driver_id"],),
            ).fetchone()
            if driver_busy:
                raise ValueError(
                    f"Driver {assignment['driver_id']} already has an active assignment"
                )

            placeholders = ",".join("?" for _ in request_ids)
            req_rows = connection.execute(
                f"SELECT request_id, status FROM ride_requests WHERE request_id IN ({placeholders})",
                request_ids,
            ).fetchall()
            req_status = {row["request_id"]: row["status"] for row in req_rows}
            if set(req_status) != set(request_ids):
                raise ValueError("One or more route requests no longer exist")
            non_planned = [rid for rid, st in req_status.items() if st != "planned"]
            if non_planned:
                raise ValueError(
                    "All requests in the route must be in 'planned' status before assignment"
                )

            connection.execute(
                """
                INSERT INTO route_assignments (
                    assignment_id, run_id, route_id, vehicle_id, driver_id, assigned_by,
                    status, passenger_total, vehicle_km, route_snapshot_json,
                    assigned_at, started_at, completed_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'assigned', ?, ?, ?, ?, NULL, NULL, ?)
                """,
                (
                    assignment["assignment_id"],
                    assignment["run_id"],
                    assignment["route_id"],
                    assignment["vehicle_id"],
                    assignment["driver_id"],
                    assignment["assigned_by"],
                    assignment["passenger_total"],
                    assignment["vehicle_km"],
                    assignment["route_snapshot_json"],
                    assigned_at,
                    assigned_at,
                ),
            )
            connection.executemany(
                """
                INSERT INTO assignment_stops (
                    assignment_id, stop_order, stop_type, location, request_id,
                    planned_time_min, passenger_delta, status, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', NULL)
                """,
                [
                    (
                        assignment["assignment_id"],
                        stop["stop_order"],
                        stop["stop_type"],
                        stop["location"],
                        stop["request_id"],
                        stop["planned_time_min"],
                        stop["passenger_delta"],
                    )
                    for stop in stops
                ],
            )
            for request_id in request_ids:
                cursor = connection.execute(
                    """
                    UPDATE ride_requests SET status = 'assigned', updated_at = ?
                    WHERE request_id = ? AND status = 'planned'
                    """,
                    (assigned_at, request_id),
                )
                if cursor.rowcount != 1:
                    raise ValueError("Failed to transition planned request to assigned")

            connection.execute(
                """
                INSERT INTO trip_events (
                    assignment_id, run_id, request_id, actor_id, actor_role,
                    event_type, note, created_at
                ) VALUES (?, ?, NULL, ?, 'operator', 'route_assigned', ?, ?)
                """,
                (
                    assignment["assignment_id"],
                    assignment["run_id"],
                    assignment["assigned_by"],
                    f"Assigned route {assignment['route_id']} to {assignment['vehicle_id']} "
                    f"and driver {assignment['driver_id']}",
                    assigned_at,
                ),
            )
        return self.get_assignment(assignment["assignment_id"])

    def get_assignment(self, assignment_id: str) -> dict[str, Any] | None:
        with self.request_repository.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM route_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_assignments(
        self,
        driver_id: str | None = None,
        run_id: str | None = None,
        active_only: bool = False,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM route_assignments WHERE 1=1"
        params: list[Any] = []
        if driver_id is not None:
            query += " AND driver_id = ?"
            params.append(driver_id)
        if run_id is not None:
            query += " AND run_id = ?"
            params.append(run_id)
        if active_only:
            query += " AND status IN ('assigned', 'in_progress')"
        query += " ORDER BY assigned_at DESC, route_id ASC"
        with self.request_repository.transaction() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def list_stops(self, assignment_id: str) -> list[dict[str, Any]]:
        with self.request_repository.transaction() as connection:
            rows = connection.execute(
                """
                SELECT * FROM assignment_stops
                WHERE assignment_id = ? ORDER BY stop_order ASC
                """,
                (assignment_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_events(self, assignment_id: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM trip_events"
        params: list[Any] = []
        if assignment_id is not None:
            query += " WHERE assignment_id = ?"
            params.append(assignment_id)
        query += " ORDER BY event_id ASC"
        with self.request_repository.transaction() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def get_assignment_for_request(self, request_id: str) -> dict[str, Any] | None:
        with self.request_repository.transaction() as connection:
            row = connection.execute(
                """
                SELECT ra.*, v.label AS vehicle_label, v.seat_capacity AS vehicle_capacity,
                       da.display_name AS driver_name,
                       s.planned_time_min AS pickup_time_min,
                       s.status AS pickup_stop_status,
                       s.completed_at AS pickup_completed_at
                FROM assignment_stops s
                JOIN route_assignments ra ON ra.assignment_id = s.assignment_id
                JOIN vehicles v ON v.vehicle_id = ra.vehicle_id
                JOIN demo_actors da ON da.actor_id = ra.driver_id
                WHERE s.request_id = ? AND s.stop_type = 'pickup'
                ORDER BY ra.assigned_at DESC LIMIT 1
                """,
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def start_trip(
        self, assignment_id: str, driver_id: str, request_ids: list[str], started_at: str
    ) -> dict[str, Any]:
        with self.request_repository.transaction(immediate=True) as connection:
            row = connection.execute(
                "SELECT * FROM route_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Assignment was not found")
            if row["driver_id"] != driver_id:
                raise PermissionError("Only the assigned driver can start this trip")
            if row["status"] != "assigned":
                raise ValueError("Only an 'assigned' route can be started")

            cursor = connection.execute(
                """
                UPDATE route_assignments
                SET status = 'in_progress', started_at = ?, updated_at = ?
                WHERE assignment_id = ? AND status = 'assigned'
                """,
                (started_at, started_at, assignment_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Assignment could not be started")

            for request_id in request_ids:
                req_cursor = connection.execute(
                    """
                    UPDATE ride_requests SET status = 'in_progress', updated_at = ?
                    WHERE request_id = ? AND status = 'assigned'
                    """,
                    (started_at, request_id),
                )
                if req_cursor.rowcount != 1:
                    raise ValueError("Route request is not in 'assigned' status")

            connection.execute(
                """
                INSERT INTO trip_events (
                    assignment_id, run_id, request_id, actor_id, actor_role,
                    event_type, note, created_at
                ) VALUES (?, ?, NULL, ?, 'driver', 'trip_started', ?, ?)
                """,
                (
                    assignment_id,
                    row["run_id"],
                    driver_id,
                    f"Driver started route {row['route_id']} on {row['vehicle_id']}",
                    started_at,
                ),
            )
        return self.get_assignment(assignment_id)

    def complete_next_stop(
        self,
        assignment_id: str,
        driver_id: str,
        request_ids: list[str],
        completed_at: str,
        note: str = "",
    ) -> dict[str, Any]:
        with self.request_repository.transaction(immediate=True) as connection:
            row = connection.execute(
                "SELECT * FROM route_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Assignment was not found")
            if row["driver_id"] != driver_id:
                raise PermissionError("Only the assigned driver can update stops on this trip")
            if row["status"] != "in_progress":
                raise ValueError("Trip must be 'in_progress' to record stop completion")

            stops = connection.execute(
                """
                SELECT * FROM assignment_stops
                WHERE assignment_id = ? ORDER BY stop_order ASC
                """,
                (assignment_id,),
            ).fetchall()
            pending = [stop for stop in stops if stop["status"] == "pending"]
            if not pending:
                raise ValueError("All stops on this assignment are already completed")

            next_stop = dict(pending[0])
            connection.execute(
                """
                UPDATE assignment_stops
                SET status = 'completed', completed_at = ?
                WHERE assignment_id = ? AND stop_order = ? AND status = 'pending'
                """,
                (completed_at, assignment_id, next_stop["stop_order"]),
            )
            stop_label = (
                f"Pickup at {next_stop['location']} ({next_stop['request_id'][:8]})"
                if next_stop["stop_type"] == "pickup" and next_stop["request_id"]
                else f"Final drop-off at {next_stop['location']}"
            )
            event_note = f"{stop_label}" + (f" — {note}" if note else "")
            connection.execute(
                """
                INSERT INTO trip_events (
                    assignment_id, run_id, request_id, actor_id, actor_role,
                    event_type, note, created_at
                ) VALUES (?, ?, ?, ?, 'driver', 'stop_completed', ?, ?)
                """,
                (
                    assignment_id,
                    row["run_id"],
                    next_stop["request_id"],
                    driver_id,
                    event_note,
                    completed_at,
                ),
            )

            is_final_stop = len(pending) == 1
            if is_final_stop:
                connection.execute(
                    """
                    UPDATE route_assignments
                    SET status = 'completed', completed_at = ?, updated_at = ?
                    WHERE assignment_id = ? AND status = 'in_progress'
                    """,
                    (completed_at, completed_at, assignment_id),
                )
                for request_id in request_ids:
                    req_cursor = connection.execute(
                        """
                        UPDATE ride_requests SET status = 'completed', updated_at = ?
                        WHERE request_id = ? AND status = 'in_progress'
                        """,
                        (completed_at, request_id),
                    )
                    if req_cursor.rowcount != 1:
                        raise ValueError("Route request could not be marked completed")
                connection.execute(
                    """
                    INSERT INTO trip_events (
                        assignment_id, run_id, request_id, actor_id, actor_role,
                        event_type, note, created_at
                    ) VALUES (?, ?, NULL, ?, 'driver', 'trip_completed', ?, ?)
                    """,
                    (
                        assignment_id,
                        row["run_id"],
                        driver_id,
                        f"Completed route {row['route_id']} at Transit Station; vehicle {row['vehicle_id']} released",
                        completed_at,
                    ),
                )
            else:
                connection.execute(
                    "UPDATE route_assignments SET updated_at = ? WHERE assignment_id = ?",
                    (completed_at, assignment_id),
                )
        return self.get_assignment(assignment_id)
