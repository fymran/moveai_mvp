import math
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from moveai.request_repository import RideRequestRepository
from moveai.request_service import RideRequestService


class RideRequestServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test_moveai.db"
        self.repository = RideRequestRepository(self.database_path)
        self.repository.initialize()
        self.service = RideRequestService(self.repository)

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
        return self.service.create_request(**values)

    def test_schema_initialization_is_idempotent(self):
        first = self.create_request()
        self.repository.initialize()
        self.repository.initialize()
        self.assertEqual(
            [item["request_id"] for item in self.service.list_for_operator()],
            [first["request_id"]],
        )

    def test_request_persists_after_repository_reinitialization(self):
        request = self.create_request(departure_min=465, passenger_count=2)
        reopened_repository = RideRequestRepository(self.database_path)
        reopened_repository.initialize()
        reopened_service = RideRequestService(reopened_repository)

        stored = reopened_service.list_for_passenger("demo-passenger-1")
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["request_id"], request["request_id"])
        self.assertEqual(stored[0]["departure_min"], 465.0)
        self.assertEqual(stored[0]["passenger_count"], 2)
        self.assertEqual(stored[0]["status"], "submitted")
        self.assertEqual(stored[0]["created_at"], request["created_at"])
        self.assertEqual(datetime.fromisoformat(stored[0]["created_at"]).utcoffset().total_seconds(), 0)

    def test_lists_are_scoped_and_stable_in_creation_order(self):
        first = self.create_request()
        second = self.create_request(pickup="West Homes")
        other = self.create_request(passenger_id="demo-passenger-2")

        self.assertEqual(
            [item["request_id"] for item in self.service.list_for_passenger("demo-passenger-1")],
            [first["request_id"], second["request_id"]],
        )
        self.assertEqual(
            [item["request_id"] for item in self.service.list_for_operator()],
            [first["request_id"], second["request_id"], other["request_id"]],
        )

    def test_invalid_pickup_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "pickup must be one of the supported nodes"):
            self.create_request(pickup="Unknown Homes")

    def test_destination_must_be_transit_station(self):
        with self.assertRaisesRegex(ValueError, "destination must be 'Transit Station'"):
            self.create_request(destination="North Homes")
        with self.assertRaisesRegex(ValueError, "unknown destination node"):
            self.create_request(destination="Unknown Place")

    def test_invalid_departure_time_is_rejected(self):
        invalid_values = (None, "07:30", True, -1, 1440, float("nan"), float("inf"))
        for departure in invalid_values:
            with self.subTest(departure=departure), self.assertRaisesRegex(
                ValueError, "departure_min must be a finite numeric minute"
            ):
                self.create_request(departure_min=departure)

    def test_invalid_passenger_count_is_rejected(self):
        invalid_values = (0, -1, 1.5, 2.0, True, "2")
        for passenger_count in invalid_values:
            with self.subTest(passenger_count=passenger_count), self.assertRaisesRegex(
                ValueError, "passenger_count must be a positive integer"
            ):
                self.create_request(passenger_count=passenger_count)

    def test_cancellation_is_a_persistent_status_transition(self):
        request = self.create_request()
        self.service.cancel_request(request["request_id"], "demo-passenger-1")

        stored = self.service.list_for_passenger("demo-passenger-1")
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["request_id"], request["request_id"])
        self.assertEqual(stored[0]["status"], "cancelled")
        self.assertGreaterEqual(stored[0]["updated_at"], stored[0]["created_at"])

    def test_repeated_or_other_passenger_cancellation_is_rejected(self):
        request = self.create_request()
        with self.assertRaisesRegex(ValueError, "Only your submitted ride requests"):
            self.service.cancel_request(request["request_id"], "demo-passenger-2")

        self.service.cancel_request(request["request_id"], "demo-passenger-1")
        with self.assertRaisesRegex(ValueError, "Only your submitted ride requests"):
            self.service.cancel_request(request["request_id"], "demo-passenger-1")


if __name__ == "__main__":
    unittest.main()
