"""SQLite persistence and transactional status changes for planning runs."""
from __future__ import annotations

import json
from typing import Any

from moveai.request_repository import RideRequestRepository


class PlanningRepository:
    def __init__(self, request_repository: RideRequestRepository):
        self.request_repository = request_repository

    def initialize(self) -> None:
        with self.request_repository.transaction(immediate=True) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS planning_runs (
                    run_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK (status IN ('draft', 'approved')),
                    created_at TEXT NOT NULL,
                    approved_at TEXT,
                    planner_version TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    selected_request_ids_json TEXT NOT NULL,
                    request_snapshot_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    CHECK (
                        (status = 'draft' AND approved_at IS NULL) OR
                        (status = 'approved' AND approved_at IS NOT NULL)
                    )
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS planning_run_requests (
                    run_id TEXT NOT NULL REFERENCES planning_runs(run_id),
                    request_id TEXT NOT NULL REFERENCES ride_requests(request_id),
                    selection_order INTEGER NOT NULL,
                    outcome TEXT NOT NULL CHECK (outcome IN ('served', 'unserved')),
                    PRIMARY KEY (run_id, request_id),
                    UNIQUE (run_id, selection_order)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_planning_runs_created "
                "ON planning_runs (created_at DESC)"
            )
            triggers = (
                """
                CREATE TRIGGER IF NOT EXISTS planning_runs_no_insert_approved
                BEFORE INSERT ON planning_runs
                WHEN NEW.status <> 'draft' OR NEW.approved_at IS NOT NULL
                BEGIN
                    SELECT RAISE(ABORT, 'planning runs must be inserted as drafts');
                END
                """,
                """
                CREATE TRIGGER IF NOT EXISTS planning_runs_immutable_data
                BEFORE UPDATE ON planning_runs
                WHEN NEW.run_id IS NOT OLD.run_id
                  OR NEW.created_at IS NOT OLD.created_at
                  OR NEW.planner_version IS NOT OLD.planner_version
                  OR NEW.config_json IS NOT OLD.config_json
                  OR NEW.selected_request_ids_json IS NOT OLD.selected_request_ids_json
                  OR NEW.request_snapshot_json IS NOT OLD.request_snapshot_json
                  OR NEW.result_json IS NOT OLD.result_json
                  OR (OLD.status = 'approved' AND
                      (NEW.status IS NOT OLD.status OR NEW.approved_at IS NOT OLD.approved_at))
                  OR (OLD.status = 'draft' AND NEW.status NOT IN ('draft', 'approved'))
                BEGIN
                    SELECT RAISE(ABORT, 'planning run records are immutable');
                END
                """,
                """
                CREATE TRIGGER IF NOT EXISTS planning_runs_no_delete
                BEFORE DELETE ON planning_runs
                BEGIN
                    SELECT RAISE(ABORT, 'planning runs cannot be deleted');
                END
                """,
                """
                CREATE TRIGGER IF NOT EXISTS planning_run_requests_no_update
                BEFORE UPDATE ON planning_run_requests
                BEGIN
                    SELECT RAISE(ABORT, 'planning run request records are immutable');
                END
                """,
                """
                CREATE TRIGGER IF NOT EXISTS planning_run_requests_draft_only_insert
                BEFORE INSERT ON planning_run_requests
                WHEN COALESCE(
                    (SELECT status FROM planning_runs WHERE run_id = NEW.run_id), ''
                ) <> 'draft'
                BEGIN
                    SELECT RAISE(ABORT, 'request outcomes can only be added to draft runs');
                END
                """,
                """
                CREATE TRIGGER IF NOT EXISTS planning_run_requests_no_delete
                BEFORE DELETE ON planning_run_requests
                BEGIN
                    SELECT RAISE(ABORT, 'planning run request records cannot be deleted');
                END
                """,
            )
            for statement in triggers:
                connection.execute(statement)

    @staticmethod
    def _current_request_rows(connection, request_ids: list[str]) -> dict[str, dict[str, Any]]:
        placeholders = ",".join("?" for _ in request_ids)
        rows = connection.execute(
            """
            SELECT request_id, passenger_id, pickup, destination, departure_min,
                   passenger_count, status, created_at, updated_at
            FROM ride_requests
            WHERE request_id IN (""" + placeholders + ")",
            request_ids,
        ).fetchall()
        return {row["request_id"]: dict(row) for row in rows}

    def create_draft(
        self,
        run: dict[str, Any],
        source_requests: list[dict[str, Any]],
        outcomes: dict[str, str],
    ) -> dict[str, Any]:
        selected_ids = json.loads(run["selected_request_ids_json"])
        if not selected_ids or len(selected_ids) != len(set(selected_ids)):
            raise ValueError("A planning draft requires unique selected request IDs")
        source_by_id = {request["request_id"]: request for request in source_requests}
        if set(source_by_id) != set(selected_ids) or set(outcomes) != set(selected_ids):
            raise ValueError("Planning draft request snapshots and outcomes must match its selected IDs")

        with self.request_repository.transaction(immediate=True) as connection:
            current = self._current_request_rows(connection, selected_ids)
            if set(current) != set(selected_ids):
                raise ValueError("A selected request no longer exists")
            for request_id in selected_ids:
                if current[request_id] != source_by_id[request_id]:
                    raise ValueError("A selected request changed or is no longer eligible")
                if current[request_id]["status"] != "submitted":
                    raise ValueError("Only submitted requests can be planned")

            connection.execute(
                """
                INSERT INTO planning_runs (
                    run_id, status, created_at, approved_at, planner_version,
                    config_json, selected_request_ids_json, request_snapshot_json, result_json
                ) VALUES (?, 'draft', ?, NULL, ?, ?, ?, ?, ?)
                """,
                (
                    run["run_id"], run["created_at"], run["planner_version"],
                    run["config_json"], run["selected_request_ids_json"],
                    run["request_snapshot_json"], run["result_json"],
                ),
            )
            connection.executemany(
                """
                INSERT INTO planning_run_requests (run_id, request_id, selection_order, outcome)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (run["run_id"], request_id, order, outcomes[request_id])
                    for order, request_id in enumerate(selected_ids)
                ],
            )
        return self.get_run(run["run_id"])

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.request_repository.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM planning_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_runs(self) -> list[dict[str, Any]]:
        with self.request_repository.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM planning_runs ORDER BY created_at DESC, rowid DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def list_run_requests(self, run_id: str) -> list[dict[str, Any]]:
        with self.request_repository.transaction() as connection:
            rows = connection.execute(
                """
                SELECT request_id, selection_order, outcome
                FROM planning_run_requests WHERE run_id = ? ORDER BY selection_order ASC
                """,
                (run_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def approve_draft(
        self,
        run_id: str,
        expected_snapshot_json: str,
        expected_result_json: str,
        expected_outcomes: dict[str, str],
        served_ids: set[str],
        approved_at: str,
    ) -> dict[str, Any]:
        with self.request_repository.transaction(immediate=True) as connection:
            run_row = connection.execute(
                "SELECT * FROM planning_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if run_row is None:
                raise ValueError("Planning run was not found")
            run = dict(run_row)
            if run["status"] != "draft":
                raise ValueError("Only a draft planning run can be approved")
            if (run["request_snapshot_json"] != expected_snapshot_json or
                    run["result_json"] != expected_result_json):
                raise ValueError("Planning run changed during approval; refresh and review it again")

            selected_ids = json.loads(run["selected_request_ids_json"])
            if not selected_ids or len(selected_ids) != len(set(selected_ids)):
                raise ValueError("Planning run has invalid selected request IDs")
            links = connection.execute(
                """
                SELECT request_id, outcome FROM planning_run_requests
                WHERE run_id = ? ORDER BY selection_order ASC
                """,
                (run_id,),
            ).fetchall()
            actual_outcomes = {item["request_id"]: item["outcome"] for item in links}
            if ([item["request_id"] for item in links] != selected_ids or
                    actual_outcomes != expected_outcomes):
                raise ValueError("Planning run accounting changed; approval was rejected")
            if set(expected_outcomes) != set(selected_ids):
                raise ValueError("Planning run does not account for every selected request")

            snapshot = json.loads(expected_snapshot_json)
            source_requests = snapshot.get("source_requests")
            if not isinstance(source_requests, list):
                raise ValueError("Planning run has an invalid request snapshot")
            source_by_id = {item.get("request_id"): item for item in source_requests}
            if set(source_by_id) != set(selected_ids):
                raise ValueError("Planning run snapshot does not match its selected request IDs")
            current = self._current_request_rows(connection, selected_ids)
            if set(current) != set(selected_ids):
                raise ValueError("A selected request no longer exists")
            for request_id in selected_ids:
                if current[request_id] != source_by_id[request_id]:
                    raise ValueError("A selected request changed or is no longer eligible")
                if current[request_id]["status"] != "submitted":
                    raise ValueError("A selected request is no longer submitted")

            if set(expected_outcomes) != served_ids | {
                request_id for request_id, outcome in expected_outcomes.items()
                if outcome == "unserved"
            }:
                raise ValueError("Served and unserved request IDs do not match the selection")
            for request_id, outcome in expected_outcomes.items():
                if outcome not in ("served", "unserved"):
                    raise ValueError("Planning run contains an invalid request outcome")
                if (outcome == "served") != (request_id in served_ids):
                    raise ValueError("Planning run outcome does not match its route results")

            cursor = connection.execute(
                """
                UPDATE planning_runs SET status = 'approved', approved_at = ?
                WHERE run_id = ? AND status = 'draft'
                """,
                (approved_at, run_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Planning run is no longer a draft")
            for request_id in served_ids:
                cursor = connection.execute(
                    """
                    UPDATE ride_requests SET status = 'planned', updated_at = ?
                    WHERE request_id = ? AND status = 'submitted'
                    """,
                    (approved_at, request_id),
                )
                if cursor.rowcount != 1:
                    raise ValueError("A served request is no longer eligible; approval was rolled back")

            approved = connection.execute(
                "SELECT * FROM planning_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        return dict(approved)
