import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from moveai.planning_repository import PlanningRepository
from moveai.planning_service import PLANNER_VERSION, PlanningService
from moveai.request_repository import RideRequestRepository
from moveai.request_service import RideRequestService


class PlanningServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "planning_test.db"
        self.request_repository = RideRequestRepository(self.database_path)
        self.request_repository.initialize()
        self.request_service = RideRequestService(self.request_repository)
        self.planning_repository = PlanningRepository(self.request_repository)
        self.planning_repository.initialize()
        self.planning_service = PlanningService(
            self.request_service, self.planning_repository
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_request(self, **overrides):
        values = {
            "passenger_id": "demo-passenger-1",
            "pickup": "North Homes",
            "destination": "Transit Station",
            "departure_min": 450,
            "passenger_count": 1,
        }
        values.update(overrides)
        return self.request_service.create_request(**values)

    @staticmethod
    def config(**overrides):
        values = {
            "capacity": 6,
            "time_window": 8,
            "max_wait_min": 10,
            "max_detour_km": 2.5,
        }
        values.update(overrides)
        return values

    def make_draft(self, request_ids, **config_overrides):
        return self.planning_service.create_draft(
            request_ids, self.config(**config_overrides)
        )

    def test_migration_preserves_legacy_rows_ids_timestamps_order_and_constraints(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.db"
        connection = sqlite3.connect(legacy_path)
        connection.execute(
            """
            CREATE TABLE ride_requests (
                row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL UNIQUE,
                passenger_id TEXT NOT NULL CHECK (length(trim(passenger_id)) > 0),
                pickup TEXT NOT NULL,
                destination TEXT NOT NULL CHECK (destination = 'Transit Station'),
                departure_min REAL NOT NULL CHECK (departure_min >= 0 AND departure_min < 1440),
                passenger_count INTEGER NOT NULL CHECK (passenger_count > 0),
                status TEXT NOT NULL CHECK (status IN ('submitted', 'cancelled')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX idx_ride_requests_passenger_order "
            "ON ride_requests (passenger_id, row_id)"
        )
        records = [
            (4, "legacy-submitted", "demo-a", "North Homes", "Transit Station", 450.0, 2,
             "submitted", "2026-01-01T00:00:01+00:00", "2026-01-01T00:00:02+00:00"),
            (9, "legacy-cancelled", "demo-b", "West Homes", "Transit Station", 480.0, 1,
             "cancelled", "2026-01-02T00:00:01+00:00", "2026-01-02T00:00:02+00:00"),
        ]
        connection.executemany(
            "INSERT INTO ride_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", records
        )
        connection.commit()
        connection.close()

        migrated_repository = RideRequestRepository(legacy_path)
        migrated_repository.initialize()
        migrated_repository.initialize()
        preserved = migrated_repository.list_requests()
        self.assertEqual([row["request_id"] for row in preserved],
                         ["legacy-submitted", "legacy-cancelled"])
        for record, row in zip(records, preserved):
            self.assertEqual(row["request_id"], record[1])
            self.assertEqual(row["passenger_id"], record[2])
            self.assertEqual(row["pickup"], record[3])
            self.assertEqual(row["destination"], record[4])
            self.assertEqual(row["departure_min"], record[5])
            self.assertEqual(row["passenger_count"], record[6])
            self.assertEqual(row["status"], record[7])
            self.assertEqual(row["created_at"], record[8])
            self.assertEqual(row["updated_at"], record[9])
        with migrated_repository.transaction() as migrated:
            row_ids = [row[0] for row in migrated.execute(
                "SELECT row_id FROM ride_requests ORDER BY row_id"
            )]
            indexes = {row[1] for row in migrated.execute("PRAGMA index_list(ride_requests)")}
        self.assertEqual(row_ids, [4, 9])
        self.assertIn("idx_ride_requests_passenger_order", indexes)

        with migrated_repository.transaction() as migrated:
            migrated.execute(
                "UPDATE ride_requests SET status = 'planned' WHERE request_id = ?",
                ("legacy-submitted",),
            )
        with self.assertRaises(sqlite3.IntegrityError):
            with migrated_repository.transaction() as migrated:
                migrated.execute(
                    "UPDATE ride_requests SET status = 'unknown' WHERE request_id = ?",
                    ("legacy-submitted",),
                )
        with self.assertRaises(sqlite3.IntegrityError):
            with migrated_repository.transaction() as migrated:
                migrated.execute(
                    "UPDATE ride_requests SET passenger_count = 0 WHERE request_id = ?",
                    ("legacy-submitted",),
                )
        migrated_service = RideRequestService(migrated_repository)
        appended = migrated_service.create_request(
            "demo-c", "East Homes", "Transit Station", 500, 1
        )
        with migrated_repository.transaction() as migrated:
            appended_row_id = migrated.execute(
                "SELECT row_id FROM ride_requests WHERE request_id = ?",
                (appended["request_id"],),
            ).fetchone()[0]
        self.assertEqual(appended_row_id, 10)

    def test_draft_persists_ids_config_inputs_and_results(self):
        first = self.create_request(passenger_count=2)
        second = self.create_request(pickup="West Homes", departure_min=452)
        draft = self.make_draft([first["request_id"], second["request_id"]], max_wait_min=7)

        self.assertEqual(draft["status"], "draft")
        self.assertIsNone(draft["approved_at"])
        self.assertEqual(draft["planner_version"], PLANNER_VERSION)
        self.assertEqual(json.loads(draft["selected_request_ids_json"]),
                         [first["request_id"], second["request_id"]])
        config = json.loads(draft["config_json"])
        self.assertEqual(config["max_wait_min"], 7.0)
        snapshot = json.loads(draft["request_snapshot_json"])
        self.assertEqual(snapshot["planner_requests"][0], {
            "request_id": first["request_id"],
            "pickup": "North Homes",
            "destination": "Transit Station",
            "departure_min": 450.0,
            "passengers": 2,
            "max_wait_min": 7,
        })
        result = json.loads(draft["result_json"])
        self.assertEqual(result["metrics"]["served"], 2)
        self.assertEqual({row["outcome"] for row in
                          self.planning_service.list_run_requests(draft["run_id"])},
                         {"served"})

        reopened_repository = PlanningRepository(self.request_repository)
        reopened_repository.initialize()
        reopened = reopened_repository.get_run(draft["run_id"])
        self.assertEqual(reopened, draft)

    def test_cancelled_requests_are_excluded_and_cannot_be_selected(self):
        submitted = self.create_request()
        cancelled = self.create_request(pickup="West Homes")
        self.request_service.cancel_request(cancelled["request_id"], "demo-passenger-1")
        self.assertEqual(
            [row["request_id"] for row in self.planning_service.list_plannable_requests()],
            [submitted["request_id"]],
        )
        with self.assertRaisesRegex(ValueError, "cancelled, planned, or otherwise ineligible"):
            self.make_draft([submitted["request_id"], cancelled["request_id"]])
        self.assertEqual(self.planning_service.list_runs(), [])

    def test_empty_duplicate_and_missing_selections_are_rejected(self):
        request = self.create_request()
        with self.assertRaisesRegex(ValueError, "Select at least one"):
            self.make_draft([])
        with self.assertRaisesRegex(ValueError, "must be unique"):
            self.make_draft([request["request_id"], request["request_id"]])
        with self.assertRaisesRegex(ValueError, "missing, cancelled, planned"):
            self.make_draft(["missing-request"])

    def test_served_and_unserved_requests_are_accounted_for_once(self):
        served = self.create_request(passenger_count=2)
        too_large = self.create_request(pickup="West Homes", passenger_count=7)
        draft = self.make_draft(
            [served["request_id"], too_large["request_id"]], capacity=6
        )
        result = json.loads(draft["result_json"])
        self.assertEqual(result["metrics"]["served"], 1)
        self.assertEqual(result["metrics"]["unserved"], 1)
        self.assertEqual(result["served_ids"], [served["request_id"]])
        self.assertEqual(
            [entry["request"]["request_id"] for entry in result["unserved"]],
            [too_large["request_id"]],
        )
        outcomes = self.planning_service.list_run_requests(draft["run_id"])
        self.assertEqual({item["request_id"]: item["outcome"] for item in outcomes}, {
            served["request_id"]: "served",
            too_large["request_id"]: "unserved",
        })

    def test_stale_draft_after_cancellation_cannot_be_approved(self):
        served = self.create_request()
        other = self.create_request(pickup="West Homes", departure_min=452)
        draft = self.make_draft([served["request_id"], other["request_id"]])
        self.request_service.cancel_request(other["request_id"], "demo-passenger-1")

        with self.assertRaisesRegex(ValueError, "changed or is no longer eligible"):
            self.planning_service.approve_run(draft["run_id"])
        self.assertEqual(self.planning_service.get_run(draft["run_id"])["status"], "draft")
        self.assertEqual(
            {row["request_id"]: row["status"] for row in self.request_service.list_for_operator()},
            {served["request_id"]: "submitted", other["request_id"]: "cancelled"},
        )

    def test_changed_request_invalidates_draft(self):
        request = self.create_request()
        draft = self.make_draft([request["request_id"]])
        with self.request_repository.transaction(immediate=True) as connection:
            connection.execute(
                "UPDATE ride_requests SET departure_min = ?, updated_at = ? WHERE request_id = ?",
                (451.0, "2026-10-27T00:00:00+00:00", request["request_id"]),
            )
        with self.assertRaisesRegex(ValueError, "changed or is no longer eligible"):
            self.planning_service.approve_run(draft["run_id"])
        self.assertEqual(self.planning_service.get_run(draft["run_id"])["status"], "draft")

    def test_partial_plan_approval_is_atomic_and_repeat_approval_fails(self):
        served = self.create_request(passenger_count=2)
        unserved = self.create_request(pickup="West Homes", passenger_count=7)
        draft = self.make_draft(
            [served["request_id"], unserved["request_id"]], capacity=6
        )
        approved = self.planning_service.approve_run(draft["run_id"])
        self.assertEqual(approved["status"], "approved")
        self.assertIsNotNone(approved["approved_at"])
        statuses = {
            row["request_id"]: row["status"]
            for row in self.request_service.list_for_operator()
        }
        self.assertEqual(statuses[served["request_id"]], "planned")
        self.assertEqual(statuses[unserved["request_id"]], "submitted")
        self.assertEqual(
            [row["request_id"] for row in self.planning_service.list_plannable_requests()],
            [unserved["request_id"]],
        )
        with self.assertRaisesRegex(ValueError, "Only a draft"):
            self.planning_service.approve_run(draft["run_id"])

    def test_approval_failure_rolls_back_run_and_request_updates(self):
        request = self.create_request()
        draft = self.make_draft([request["request_id"]])
        with self.request_repository.transaction(immediate=True) as connection:
            connection.execute(
                """
                CREATE TRIGGER fail_planned_request_update
                BEFORE UPDATE OF status ON ride_requests
                WHEN NEW.status = 'planned'
                BEGIN
                    SELECT RAISE(ABORT, 'forced test failure');
                END
                """
            )

        with self.assertRaises(sqlite3.IntegrityError):
            self.planning_service.approve_run(draft["run_id"])
        self.assertEqual(self.planning_service.get_run(draft["run_id"])["status"], "draft")
        self.assertEqual(
            self.request_service.list_for_operator()[0]["status"], "submitted"
        )

    def test_prior_approved_run_is_unchanged_and_planned_requests_are_ineligible(self):
        first_request = self.create_request()
        first_draft = self.make_draft([first_request["request_id"]])
        first_approved = self.planning_service.approve_run(first_draft["run_id"])
        immutable_fields = {
            key: first_approved[key]
            for key in (
                "run_id", "status", "created_at", "approved_at", "planner_version",
                "config_json", "selected_request_ids_json", "request_snapshot_json", "result_json",
            )
        }
        next_request = self.create_request(pickup="West Homes")
        second_draft = self.make_draft([next_request["request_id"]])
        second_approved = self.planning_service.approve_run(second_draft["run_id"])

        self.assertNotEqual(first_approved["run_id"], second_approved["run_id"])
        self.assertEqual(self.planning_service.get_run(first_approved["run_id"]), first_approved)
        self.assertEqual(
            {key: self.planning_service.get_run(first_approved["run_id"])[key]
             for key in immutable_fields},
            immutable_fields,
        )
        with self.assertRaisesRegex(ValueError, "missing, cancelled, planned"):
            self.make_draft([first_request["request_id"]])
        with self.request_repository.transaction() as connection:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                connection.execute(
                    "UPDATE planning_runs SET result_json = '{}' WHERE run_id = ?",
                    (first_approved["run_id"],),
                )


if __name__ == "__main__":
    unittest.main()
