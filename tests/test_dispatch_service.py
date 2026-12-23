import sqlite3
import tempfile
import unittest
from pathlib import Path

from moveai.dispatch_repository import DispatchRepository
from moveai.dispatch_service import DispatchService
from moveai.planning_repository import PlanningRepository
from moveai.planning_service import PlanningService
from moveai.request_repository import RideRequestRepository
from moveai.request_service import RideRequestService


class DispatchServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "dispatch_test.db"
        self.request_repository = RideRequestRepository(self.database_path)
        self.request_repository.initialize()
        self.request_service = RideRequestService(self.request_repository)
        self.planning_repository = PlanningRepository(self.request_repository)
        self.planning_repository.initialize()
        self.planning_service = PlanningService(
            self.request_service, self.planning_repository
        )
        self.dispatch_repository = DispatchRepository(self.request_repository)
        self.dispatch_repository.initialize()
        self.dispatch_service = DispatchService(
            self.request_service, self.planning_repository, self.dispatch_repository
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_and_approve_plan(self, requests_spec, capacity=6):
        created_ids = []
        for passenger_id, pickup, departure_min, count in requests_spec:
            req = self.request_service.create_request(
                passenger_id=passenger_id,
                pickup=pickup,
                destination="Transit Station",
                departure_min=departure_min,
                passenger_count=count,
            )
            created_ids.append(req["request_id"])
        draft = self.planning_service.create_draft(
            created_ids,
            {
                "capacity": capacity,
                "time_window": 8,
                "max_wait_min": 10,
                "max_detour_km": 3.0,
            },
        )
        approved = self.planning_service.approve_run(draft["run_id"])
        return approved, created_ids

    def test_phase2_database_with_foreign_keys_migrates_cleanly(self):
        phase2_db = Path(self.temp_dir.name) / "phase2.db"
        conn = sqlite3.connect(phase2_db)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            """
            CREATE TABLE ride_requests (
                row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL UNIQUE,
                passenger_id TEXT NOT NULL CHECK (length(trim(passenger_id)) > 0),
                pickup TEXT NOT NULL,
                destination TEXT NOT NULL CHECK (destination = 'Transit Station'),
                departure_min REAL NOT NULL CHECK (departure_min >= 0 AND departure_min < 1440),
                passenger_count INTEGER NOT NULL CHECK (passenger_count > 0),
                status TEXT NOT NULL CHECK (status IN ('submitted', 'cancelled', 'planned')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE planning_runs (
                run_id TEXT PRIMARY KEY,
                status TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE planning_run_requests (
                run_id TEXT NOT NULL REFERENCES planning_runs(run_id),
                request_id TEXT NOT NULL REFERENCES ride_requests(request_id),
                PRIMARY KEY (run_id, request_id)
            )
            """
        )
        conn.execute(
            "INSERT INTO ride_requests VALUES (1, 'req-1', 'demo-passenger-1', 'North Homes', "
            "'Transit Station', 450.0, 2, 'planned', '2026-10-26T00:00:00+00:00', '2026-10-26T00:01:00+00:00')"
        )
        conn.execute("INSERT INTO planning_runs VALUES ('run-1', 'approved')")
        conn.execute("INSERT INTO planning_run_requests VALUES ('run-1', 'req-1')")
        conn.commit()
        conn.close()

        migrated_repo = RideRequestRepository(phase2_db)
        migrated_repo.initialize()
        rows = migrated_repo.list_requests()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["request_id"], "req-1")
        self.assertEqual(rows[0]["status"], "planned")

    def test_role_permissions_are_enforced_in_service_layer(self):
        approved, _ = self.create_and_approve_plan(
            [("demo-passenger-1", "North Homes", 450, 2)]
        )
        with self.assertRaises(PermissionError):
            self.dispatch_service.assign_route(
                operator_id="demo-passenger-1",
                run_id=approved["run_id"],
                route_id="V01",
                vehicle_id="SHUTTLE-01",
                driver_id="demo-driver-1",
            )
        with self.assertRaises(PermissionError):
            self.dispatch_service.create_vehicle(
                actor_id="demo-driver-1",
                vehicle_id="SHUTTLE-99",
                label="Unauthorized Van",
                seat_capacity=6,
            )

        assignment = self.dispatch_service.assign_route(
            operator_id="demo-operator-1",
            run_id=approved["run_id"],
            route_id="V01",
            vehicle_id="SHUTTLE-01",
            driver_id="demo-driver-1",
        )
        # Other driver cannot view details, start, or complete stops on driver-1's route
        self.assertEqual(
            self.dispatch_service.list_assignments_for_driver("demo-driver-2"), []
        )
        with self.assertRaises(PermissionError):
            self.dispatch_service.get_assignment_details(
                "demo-driver-2", assignment["assignment_id"]
            )
        with self.assertRaises(PermissionError):
            self.dispatch_service.start_trip(
                "demo-driver-2", assignment["assignment_id"]
            )
        # Unrelated passenger cannot view passenger-1's dispatch details
        with self.assertRaises(PermissionError):
            self.dispatch_service.get_assignment_details(
                "demo-passenger-2", assignment["assignment_id"]
            )

    def test_draft_run_cannot_be_dispatched(self):
        req = self.request_service.create_request(
            "demo-passenger-1", "North Homes", "Transit Station", 450, 2
        )
        draft = self.planning_service.create_draft(
            [req["request_id"]],
            {"capacity": 6, "time_window": 8, "max_wait_min": 10, "max_detour_km": 2.5},
        )
        with self.assertRaisesRegex(ValueError, "Only approved planning runs"):
            self.dispatch_service.assign_route(
                "demo-operator-1", draft["run_id"], "V01", "SHUTTLE-01", "demo-driver-1"
            )

    def test_vehicle_capacity_and_active_conflicts_are_rejected(self):
        approved_large, _ = self.create_and_approve_plan(
            [
                ("demo-passenger-1", "North Homes", 450, 4),
                ("demo-passenger-2", "North Homes", 451, 4),
            ],
            capacity=8,
        )
        # SHUTTLE-01 only has 6 seats, route has 8 passengers
        with self.assertRaisesRegex(ValueError, "Vehicle capacity .* is insufficient"):
            self.dispatch_service.assign_route(
                "demo-operator-1",
                approved_large["run_id"],
                "V01",
                "SHUTTLE-01",
                "demo-driver-1",
            )

        # SHUTTLE-03 has 8 seats -> succeeds
        self.dispatch_service.assign_route(
            "demo-operator-1",
            approved_large["run_id"],
            "V01",
            "SHUTTLE-03",
            "demo-driver-1",
        )
        # Cannot deactivate vehicle with active assignment
        with self.assertRaisesRegex(ValueError, "Cannot deactivate a vehicle"):
            self.dispatch_service.set_vehicle_active("demo-operator-1", "SHUTTLE-03", False)

        # Create a second approved run and verify double-booking rejections
        approved_second, _ = self.create_and_approve_plan(
            [("demo-passenger-3", "East Homes", 460, 2)]
        )
        with self.assertRaisesRegex(ValueError, "Vehicle SHUTTLE-03 already has an active assignment"):
            self.dispatch_service.assign_route(
                "demo-operator-1",
                approved_second["run_id"],
                "V01",
                "SHUTTLE-03",
                "demo-driver-2",
            )
        with self.assertRaisesRegex(ValueError, "Driver demo-driver-1 already has an active assignment"):
            self.dispatch_service.assign_route(
                "demo-operator-1",
                approved_second["run_id"],
                "V01",
                "SHUTTLE-01",
                "demo-driver-1",
            )

    def test_end_to_end_lifecycle_from_request_to_completed_trip(self):
        approved, req_ids = self.create_and_approve_plan(
            [
                ("demo-passenger-1", "North Homes", 450, 2),
                ("demo-passenger-2", "Central Residences", 453, 1),
            ],
            capacity=6,
        )
        assignment = self.dispatch_service.assign_route(
            operator_id="demo-operator-1",
            run_id=approved["run_id"],
            route_id="V01",
            vehicle_id="SHUTTLE-01",
            driver_id="demo-driver-1",
        )
        self.assertEqual(assignment["status"], "assigned")

        # Requests are now 'assigned' and cannot be cancelled by passenger
        for req_id in req_ids:
            info = self.dispatch_service.get_request_dispatch_info(
                "demo-passenger-1" if req_id == req_ids[0] else "demo-passenger-2",
                req_id,
            )
            self.assertEqual(info["vehicle_id"], "SHUTTLE-01")
            self.assertEqual(info["status"], "assigned")
        with self.assertRaisesRegex(ValueError, "Only your submitted ride requests"):
            self.request_service.cancel_request(req_ids[0], "demo-passenger-1")

        # Cannot complete stops before starting trip
        with self.assertRaisesRegex(ValueError, "Trip must be 'in_progress'"):
            self.dispatch_service.complete_next_stop(
                "demo-driver-1", assignment["assignment_id"]
            )

        # Start trip -> assignment and requests move to 'in_progress'
        started = self.dispatch_service.start_trip(
            "demo-driver-1", assignment["assignment_id"]
        )
        self.assertEqual(started["status"], "in_progress")
        req_statuses = {
            r["request_id"]: r["status"] for r in self.request_service.list_for_operator()
        }
        self.assertEqual(req_statuses[req_ids[0]], "in_progress")
        self.assertEqual(req_statuses[req_ids[1]], "in_progress")

        # Stop 0 (pickup 1), Stop 1 (pickup 2), Stop 2 (Transit Station drop-off)
        after_stop_0 = self.dispatch_service.complete_next_stop(
            "demo-driver-1", assignment["assignment_id"], note="2 passengers boarded"
        )
        self.assertEqual(after_stop_0["status"], "in_progress")
        after_stop_1 = self.dispatch_service.complete_next_stop(
            "demo-driver-1", assignment["assignment_id"], note="1 passenger boarded"
        )
        self.assertEqual(after_stop_1["status"], "in_progress")
        completed = self.dispatch_service.complete_next_stop(
            "demo-driver-1", assignment["assignment_id"], note="Arrived at MRT feeder bay"
        )
        self.assertEqual(completed["status"], "completed")
        self.assertIsNotNone(completed["completed_at"])

        # Requests are now 'completed'
        req_statuses = {
            r["request_id"]: r["status"] for r in self.request_service.list_for_operator()
        }
        self.assertEqual(req_statuses[req_ids[0]], "completed")
        self.assertEqual(req_statuses[req_ids[1]], "completed")

        # Audit trail has 5 events: assigned, started, 3 stops, completed -> 6 events
        details = self.dispatch_service.get_assignment_details(
            "demo-operator-1", assignment["assignment_id"]
        )
        self.assertEqual(
            [e["event_type"] for e in details["events"]],
            [
                "route_assigned",
                "trip_started",
                "stop_completed",
                "stop_completed",
                "stop_completed",
                "trip_completed",
            ],
        )

        # Vehicle and driver are now free again for new assignments
        vehicles = {
            v["vehicle_id"]: v for v in self.dispatch_service.list_vehicles()
        }
        self.assertTrue(vehicles["SHUTTLE-01"]["available"])
        drivers = {
            d["actor_id"]: d for d in self.dispatch_service.list_drivers_with_availability()
        }
        self.assertTrue(drivers["demo-driver-1"]["available"])


if __name__ == "__main__":
    unittest.main()
