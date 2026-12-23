"""Validation and workflow rules for persisted passenger ride requests."""
from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from numbers import Integral, Real
from typing import Any

from moveai.routing import NODES
from moveai.request_repository import RideRequestRepository


TRANSIT_STATION = "Transit Station"


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class RideRequestService:
    def __init__(self, repository: RideRequestRepository):
        self.repository = repository

    @staticmethod
    def _required_text(value: Any, field: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string")
        return value.strip()

    @staticmethod
    def _departure_minute(value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
            raise ValueError(
                "departure_min must be a finite numeric minute of day from 0 up to (but not including) 1440"
            )
        try:
            result = float(value)
        except (OverflowError, ValueError):
            raise ValueError(
                "departure_min must be a finite numeric minute of day from 0 up to (but not including) 1440"
            ) from None
        if not math.isfinite(result) or not 0 <= result < 1440:
            raise ValueError(
                "departure_min must be a finite numeric minute of day from 0 up to (but not including) 1440"
            )
        return result

    @staticmethod
    def _passenger_count(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, Integral) or value <= 0:
            raise ValueError("passenger_count must be a positive integer")
        return int(value)

    def create_request(
        self,
        passenger_id: str,
        pickup: str,
        destination: str,
        departure_min: Any,
        passenger_count: Any,
    ) -> dict[str, Any]:
        passenger_id = self._required_text(passenger_id, "passenger_id")
        pickup = self._required_text(pickup, "pickup")
        destination = self._required_text(destination, "destination")
        if pickup not in NODES:
            raise ValueError(f"pickup must be one of the supported nodes: {', '.join(NODES)}")
        if destination not in NODES:
            raise ValueError(f"unknown destination node {destination!r}")
        if destination != TRANSIT_STATION:
            raise ValueError("destination must be 'Transit Station'")

        now = _utc_timestamp()
        request = {
            "request_id": str(uuid.uuid4()),
            "passenger_id": passenger_id,
            "pickup": pickup,
            "destination": destination,
            "departure_min": self._departure_minute(departure_min),
            "passenger_count": self._passenger_count(passenger_count),
            "status": "submitted",
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert_request(request)
        return request

    def list_for_passenger(self, passenger_id: str) -> list[dict[str, Any]]:
        passenger_id = self._required_text(passenger_id, "passenger_id")
        return self.repository.list_requests(passenger_id)

    def list_for_operator(self) -> list[dict[str, Any]]:
        """Return all requests for the local demo operator view (not access control)."""
        return self.repository.list_requests()

    def list_for_planning(self) -> list[dict[str, Any]]:
        """Requests eligible for a new draft; cancelled/planned rows are excluded."""
        return self.repository.list_submitted_requests()

    def cancel_request(self, request_id: str, passenger_id: str) -> None:
        request_id = self._required_text(request_id, "request_id")
        passenger_id = self._required_text(passenger_id, "passenger_id")
        if not self.repository.cancel_submitted_request(
            request_id, passenger_id, _utc_timestamp()
        ):
            raise ValueError("Only your submitted ride requests can be cancelled")
