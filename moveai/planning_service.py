"""Draft creation and explicit operator approval for synthetic route plans."""
from __future__ import annotations

import json
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Mapping

from moveai.planning_repository import PlanningRepository
from moveai.request_service import RideRequestService
from moveai.routing import metrics, plan_routes


PLANNER_VERSION = "greedy-v1"
CONFIG_FIELDS = {"capacity", "time_window", "max_wait_min", "max_detour_km"}


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _json_dump(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


class PlanningService:
    def __init__(
        self,
        request_service: RideRequestService,
        planning_repository: PlanningRepository,
    ):
        self.request_service = request_service
        self.repository = planning_repository

    @staticmethod
    def _normalize_config(config: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(config, Mapping):
            raise ValueError("Planning configuration must be a mapping")
        missing = CONFIG_FIELDS - set(config)
        extra = set(config) - CONFIG_FIELDS
        if missing or extra:
            details = []
            if missing:
                details.append(f"missing fields: {', '.join(sorted(missing))}")
            if extra:
                details.append(f"unsupported fields: {', '.join(sorted(extra))}")
            raise ValueError("Invalid planning configuration (" + "; ".join(details) + ")")
        return dict(config)

    @staticmethod
    def _build_result(
        planner_requests: list[dict[str, Any]], config: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, str]]:
        plan = plan_routes(
            planner_requests,
            capacity=config["capacity"],
            time_window=config["time_window"],
            max_detour_km=config["max_detour_km"],
        )
        summary = metrics(
            planner_requests,
            plan["routes"],
            plan["unserved"],
            config["capacity"],
        )

        routed_ids = [
            request["request_id"]
            for route in plan["routes"]
            for request in route["requests"]
        ]
        unserved_ids = [
            entry["request"]["request_id"] for entry in plan["unserved"]
        ]
        selected_ids = [request["request_id"] for request in planner_requests]
        if Counter(routed_ids + unserved_ids) != Counter(selected_ids):
            raise ValueError("Planner result must account for each selected request exactly once")
        if set(plan["served_ids"]) != set(routed_ids):
            raise ValueError("Planner served_ids does not match its route assignments")

        outcomes = {request_id: "served" for request_id in routed_ids}
        outcomes.update({request_id: "unserved" for request_id in unserved_ids})
        serialized_result = {
            "routes": plan["routes"],
            "unserved": plan["unserved"],
            "served_ids": sorted(plan["served_ids"]),
            "metrics": summary,
        }
        return serialized_result, outcomes

    def list_plannable_requests(self) -> list[dict[str, Any]]:
        return self.request_service.list_for_planning()

    def create_draft(
        self, selected_request_ids: list[str], config: Mapping[str, Any]
    ) -> dict[str, Any]:
        if not isinstance(selected_request_ids, (list, tuple)) or not selected_request_ids:
            raise ValueError("Select at least one submitted request")
        if any(not isinstance(request_id, str) or not request_id.strip()
               for request_id in selected_request_ids):
            raise ValueError("Selected request IDs must be non-empty strings")
        if len(selected_request_ids) != len(set(selected_request_ids)):
            raise ValueError("Selected request IDs must be unique")
        selected_ids = list(selected_request_ids)
        normalized_config = self._normalize_config(config)

        eligible_rows = self.list_plannable_requests()
        eligible_by_id = {request["request_id"]: request for request in eligible_rows}
        missing_ids = set(selected_ids) - set(eligible_by_id)
        if missing_ids:
            raise ValueError(
                "Selected requests are missing, cancelled, planned, or otherwise ineligible: "
                + ", ".join(sorted(missing_ids))
            )

        source_requests = [eligible_by_id[request_id] for request_id in selected_ids]
        planner_requests = [
            {
                "request_id": request["request_id"],
                "pickup": request["pickup"],
                "destination": request["destination"],
                "departure_min": request["departure_min"],
                "passengers": request["passenger_count"],
                "max_wait_min": normalized_config["max_wait_min"],
            }
            for request in source_requests
        ]
        result, outcomes = self._build_result(planner_requests, normalized_config)

        # Save canonical, validated values alongside the exact inputs used.
        stored_config = {
            "capacity": int(normalized_config["capacity"]),
            "time_window": float(normalized_config["time_window"]),
            "max_wait_min": float(normalized_config["max_wait_min"]),
            "max_detour_km": float(normalized_config["max_detour_km"]),
        }
        snapshot = {
            "source_requests": source_requests,
            "planner_requests": planner_requests,
        }
        run = {
            "run_id": str(uuid.uuid4()),
            "created_at": _utc_timestamp(),
            "planner_version": PLANNER_VERSION,
            "config_json": _json_dump(stored_config),
            "selected_request_ids_json": _json_dump(selected_ids),
            "request_snapshot_json": _json_dump(snapshot),
            "result_json": _json_dump(result),
        }
        return self.repository.create_draft(run, source_requests, outcomes)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        return self.repository.get_run(run_id)

    def list_runs(self) -> list[dict[str, Any]]:
        return self.repository.list_runs()

    def list_run_requests(self, run_id: str) -> list[dict[str, Any]]:
        return self.repository.list_run_requests(run_id)

    def approve_run(self, run_id: str) -> dict[str, Any]:
        run = self.repository.get_run(run_id)
        if run is None:
            raise ValueError("Planning run was not found")
        if run["status"] != "draft":
            raise ValueError("Only a draft planning run can be approved")
        if run["planner_version"] != PLANNER_VERSION:
            raise ValueError("Planning run uses a different planner version and cannot be approved")

        try:
            snapshot = json.loads(run["request_snapshot_json"])
            config = json.loads(run["config_json"])
            saved_result = json.loads(run["result_json"])
            selected_ids = json.loads(run["selected_request_ids_json"])
        except (TypeError, json.JSONDecodeError):
            raise ValueError("Planning run contains invalid serialized data") from None
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("planner_requests"), list):
            raise ValueError("Planning run contains an invalid request snapshot")
        planner_requests = snapshot["planner_requests"]
        expected_ids = [request.get("request_id") for request in planner_requests]
        if expected_ids != selected_ids or len(expected_ids) != len(set(expected_ids)):
            raise ValueError("Planning run snapshot does not match its selected request IDs")

        current_result, outcomes = self._build_result(planner_requests, config)
        if _json_dump(current_result) != _json_dump(saved_result):
            raise ValueError("Saved draft no longer matches the planner output")
        linked_outcomes = {
            item["request_id"]: item["outcome"]
            for item in self.repository.list_run_requests(run_id)
        }
        if linked_outcomes != outcomes:
            raise ValueError("Saved request outcomes do not match the draft results")

        return self.repository.approve_draft(
            run_id=run_id,
            expected_snapshot_json=run["request_snapshot_json"],
            expected_result_json=run["result_json"],
            expected_outcomes=outcomes,
            served_ids=set(current_result["served_ids"]),
            approved_at=_utc_timestamp(),
        )
