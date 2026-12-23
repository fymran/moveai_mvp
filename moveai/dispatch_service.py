"""Role-enforced vehicle fleet, route assignment, and driver trip workflow service."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from numbers import Integral
from typing import Any

from moveai.dispatch_repository import DispatchRepository
from moveai.planning_repository import PlanningRepository
from moveai.request_service import RideRequestService
from moveai.routing import distance, travel_minutes


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _json_dump(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


class DispatchService:
    """Coordinates Phase 3 fleet management, operator dispatch, and driver trip execution."""

    def __init__(
        self,
        request_service: RideRequestService,
        planning_repository: PlanningRepository,
        dispatch_repository: DispatchRepository,
    ):
        self.request_service = request_service
        self.planning_repository = planning_repository
        self.repository = dispatch_repository

    def _require_actor(self, actor_id: str, expected_role: str) -> dict[str, Any]:
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id must be a non-empty string")
        actor = self.repository.get_actor(actor_id.strip())
        if actor is None or not actor["active"]:
            raise PermissionError(f"Actor {actor_id!r} is unknown or inactive")
        if actor["role"] != expected_role:
            raise PermissionError(
                f"Action requires role {expected_role!r}, not {actor['role']!r}"
            )
        return actor

    def list_actors(self, role: str | None = None) -> list[dict[str, Any]]:
        return self.repository.list_actors(role=role, active_only=True)

    def list_vehicles(self, active_only: bool = False) -> list[dict[str, Any]]:
        vehicles = self.repository.list_vehicles(active_only=active_only)
        active_assignments = {
            item["vehicle_id"]: item
            for item in self.repository.list_assignments(active_only=True)
        }
        enriched = []
        for vehicle in vehicles:
            busy_with = active_assignments.get(vehicle["vehicle_id"])
            enriched.append(
                {
                    **vehicle,
                    "available": bool(vehicle["active"]) and busy_with is None,
                    "active_assignment_id": busy_with["assignment_id"] if busy_with else None,
                    "active_route_id": busy_with["route_id"] if busy_with else None,
                }
            )
        return enriched

    def list_drivers_with_availability(self) -> list[dict[str, Any]]:
        drivers = self.repository.list_actors(role="driver", active_only=True)
        active_assignments = {
            item["driver_id"]: item
            for item in self.repository.list_assignments(active_only=True)
        }
        enriched = []
        for driver in drivers:
            busy_with = active_assignments.get(driver["actor_id"])
            enriched.append(
                {
                    **driver,
                    "available": busy_with is None,
                    "active_assignment_id": busy_with["assignment_id"] if busy_with else None,
                    "active_route_id": busy_with["route_id"] if busy_with else None,
                }
            )
        return enriched

    def create_vehicle(
        self, actor_id: str, vehicle_id: str, label: str, seat_capacity: Any
    ) -> dict[str, Any]:
        self._require_actor(actor_id, "operator")
        if not isinstance(vehicle_id, str) or not vehicle_id.strip():
            raise ValueError("vehicle_id must be a non-empty string")
        if not isinstance(label, str) or not label.strip():
            raise ValueError("label must be a non-empty string")
        if isinstance(seat_capacity, bool) or not isinstance(seat_capacity, Integral) or seat_capacity <= 0:
            raise ValueError("seat_capacity must be a positive integer")
        return self.repository.insert_vehicle(
            {
                "vehicle_id": vehicle_id.strip().upper(),
                "label": label.strip(),
                "seat_capacity": int(seat_capacity),
                "active": True,
                "created_at": _utc_timestamp(),
            }
        )

    def set_vehicle_active(self, actor_id: str, vehicle_id: str, active: bool) -> dict[str, Any]:
        self._require_actor(actor_id, "operator")
        if not isinstance(vehicle_id, str) or not vehicle_id.strip():
            raise ValueError("vehicle_id must be a non-empty string")
        return self.repository.set_vehicle_active(vehicle_id.strip(), bool(active))

    @staticmethod
    def _build_ordered_stops(route: dict[str, Any]) -> list[dict[str, Any]]:
        requests = route["requests"]
        pickup_times = route.get("pickup_times") or []
        stops: list[dict[str, Any]] = []
        last_clock = 0.0
        last_location = requests[0]["pickup"]
        for idx, req in enumerate(requests):
            planned_min = (
                float(pickup_times[idx])
                if idx < len(pickup_times)
                else float(req["departure_min"])
            )
            stops.append(
                {
                    "stop_order": idx,
                    "stop_type": "pickup",
                    "location": req["pickup"],
                    "request_id": req["request_id"],
                    "planned_time_min": round(planned_min, 2),
                    "passenger_delta": int(req["passengers"]),
                }
            )
            last_clock = planned_min
            last_location = req["pickup"]

        station_arrival = last_clock + travel_minutes(distance(last_location, "Transit Station"))
        stops.append(
            {
                "stop_order": len(requests),
                "stop_type": "dropoff",
                "location": "Transit Station",
                "request_id": None,
                "planned_time_min": round(station_arrival, 2),
                "passenger_delta": -int(route["passengers"]),
            }
        )
        return stops

    def assign_route(
        self,
        operator_id: str,
        run_id: str,
        route_id: str,
        vehicle_id: str,
        driver_id: str,
    ) -> dict[str, Any]:
        self._require_actor(operator_id, "operator")
        for field, value in (
            ("run_id", run_id),
            ("route_id", route_id),
            ("vehicle_id", vehicle_id),
            ("driver_id", driver_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")

        run = self.planning_repository.get_run(run_id.strip())
        if run is None:
            raise ValueError("Planning run was not found")
        if run["status"] != "approved":
            raise ValueError("Only approved planning runs can be dispatched")

        result = json.loads(run["result_json"])
        routes_by_id = {r["route_id"]: r for r in result.get("routes", [])}
        route = routes_by_id.get(route_id.strip())
        if route is None:
            raise ValueError(f"Route {route_id!r} was not found in approved planning run")

        request_ids = [req["request_id"] for req in route["requests"]]
        stops = self._build_ordered_stops(route)
        now = _utc_timestamp()
        assignment_record = {
            "assignment_id": str(uuid.uuid4()),
            "run_id": run["run_id"],
            "route_id": route["route_id"],
            "vehicle_id": vehicle_id.strip(),
            "driver_id": driver_id.strip(),
            "assigned_by": operator_id.strip(),
            "passenger_total": int(route["passengers"]),
            "vehicle_km": float(route["vehicle_km"]),
            "route_snapshot_json": _json_dump(route),
        }
        return self.repository.create_assignment(
            assignment=assignment_record,
            stops=stops,
            request_ids=request_ids,
            assigned_at=now,
        )

    def list_assignments_for_operator(
        self, operator_id: str, run_id: str | None = None
    ) -> list[dict[str, Any]]:
        self._require_actor(operator_id, "operator")
        return self.repository.list_assignments(run_id=run_id)

    def list_assignments_for_driver(self, driver_id: str) -> list[dict[str, Any]]:
        self._require_actor(driver_id, "driver")
        return self.repository.list_assignments(driver_id=driver_id.strip())

    def get_assignment_details(self, actor_id: str, assignment_id: str) -> dict[str, Any]:
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id must be a non-empty string")
        actor = self.repository.get_actor(actor_id.strip())
        if actor is None or not actor["active"]:
            raise PermissionError("Unknown or inactive actor")

        assignment = self.repository.get_assignment(assignment_id)
        if assignment is None:
            raise ValueError("Assignment was not found")

        if actor["role"] == "driver" and assignment["driver_id"] != actor["actor_id"]:
            raise PermissionError("Drivers can only view their own assigned routes")
        if actor["role"] == "passenger":
            route = json.loads(assignment["route_snapshot_json"])
            req_ids = {r["request_id"] for r in route["requests"]}
            own_ids = {
                r["request_id"]
                for r in self.request_service.list_for_passenger(actor["actor_id"])
            }
            if not (req_ids & own_ids):
                raise PermissionError("Passengers can only inspect assignments serving their request")

        return {
            "assignment": assignment,
            "route": json.loads(assignment["route_snapshot_json"]),
            "stops": self.repository.list_stops(assignment_id),
            "events": self.repository.list_events(assignment_id),
        }

    def get_request_dispatch_info(self, passenger_id: str, request_id: str) -> dict[str, Any] | None:
        self._require_actor(passenger_id, "passenger")
        own_requests = {
            r["request_id"] for r in self.request_service.list_for_passenger(passenger_id)
        }
        if request_id not in own_requests:
            raise PermissionError("You can only view dispatch details for your own requests")
        return self.repository.get_assignment_for_request(request_id)

    def start_trip(self, driver_id: str, assignment_id: str) -> dict[str, Any]:
        self._require_actor(driver_id, "driver")
        assignment = self.repository.get_assignment(assignment_id)
        if assignment is None:
            raise ValueError("Assignment was not found")
        route = json.loads(assignment["route_snapshot_json"])
        request_ids = [r["request_id"] for r in route["requests"]]
        return self.repository.start_trip(
            assignment_id=assignment_id,
            driver_id=driver_id.strip(),
            request_ids=request_ids,
            started_at=_utc_timestamp(),
        )

    def complete_next_stop(
        self, driver_id: str, assignment_id: str, note: str = ""
    ) -> dict[str, Any]:
        self._require_actor(driver_id, "driver")
        assignment = self.repository.get_assignment(assignment_id)
        if assignment is None:
            raise ValueError("Assignment was not found")
        route = json.loads(assignment["route_snapshot_json"])
        request_ids = [r["request_id"] for r in route["requests"]]
        clean_note = note.strip() if isinstance(note, str) else ""
        return self.repository.complete_next_stop(
            assignment_id=assignment_id,
            driver_id=driver_id.strip(),
            request_ids=request_ids,
            completed_at=_utc_timestamp(),
            note=clean_note,
        )

    def seed_sample_morning_requests(self, operator_id: str) -> list[dict[str, Any]]:
        """Insert a balanced set of synthetic morning-commute requests for quick demos."""
        self._require_actor(operator_id, "operator")
        samples = (
            ("demo-passenger-1", "North Homes", 7 * 60 + 30, 2),
            ("demo-passenger-2", "Central Residences", 7 * 60 + 33, 2),
            ("demo-passenger-3", "Park Residences", 7 * 60 + 35, 1),
            ("demo-passenger-1", "Lake Residences", 7 * 60 + 42, 2),
            ("demo-passenger-3", "West Homes", 7 * 60 + 45, 2),
            ("demo-passenger-2", "South Homes", 7 * 60 + 48, 1),
        )
        created = []
        for passenger_id, pickup, departure_min, count in samples:
            created.append(
                self.request_service.create_request(
                    passenger_id=passenger_id,
                    pickup=pickup,
                    destination="Transit Station",
                    departure_min=departure_min,
                    passenger_count=count,
                )
            )
        return created
