"""Pure chart-spec and formatting helpers for the MoveAI Streamlit dashboard."""
from __future__ import annotations

from typing import Any, Mapping

import pandas as pd


ROUTE_PALETTE = (
    "#059669",
    "#1D4ED8",
    "#D97706",
    "#7C3AED",
    "#DC2626",
    "#0284C7",
    "#4F46E5",
    "#EA580C",
)


def format_minutes_hhmm(minutes: float) -> str:
    """Convert numeric minute-of-day into HH:MM string."""
    whole = int(round(float(minutes)))
    hours = (whole // 60) % 24
    mins = whole % 60
    return f"{hours:02d}:{mins:02d}"


def build_route_network_spec(
    nodes: Mapping[str, tuple[float, float]],
    routes: list[dict[str, Any]],
    highlight_route_id: str | None = None,
) -> dict[str, Any]:
    """Build an Apache ECharts 6.1 cartesian network map of nodes and shared shuttle routes."""
    residential_points = [
        [ float(coords[0]), float(coords[1]), place ]
        for place, coords in nodes.items()
        if place != "Transit Station"
    ]
    station_coords = nodes.get("Transit Station", (3.0, 3.0))
    station_points = [[float(station_coords[0]), float(station_coords[1]), "Transit Station"]]

    series: list[dict[str, Any]] = []

    for index, route in enumerate(routes):
        route_id = route["route_id"]
        is_dimmed = (
            highlight_route_id is not None
            and highlight_route_id != "All routes"
            and route_id != highlight_route_id
        )
        color = ROUTE_PALETTE[index % len(ROUTE_PALETTE)]
        coords_list = []
        for stop_idx, stop_name in enumerate(route.get("stops", []), start=1):
            if stop_name in nodes:
                sx, sy = nodes[stop_name]
                coords_list.append(
                    [
                        float(sx),
                        float(sy),
                        f"{route_id} · Stop {stop_idx}: {stop_name}",
                    ]
                )
        series.append(
            {
                "name": f"{route_id} ({route['passengers']}/{route['capacity']} pax)",
                "type": "line",
                "data": coords_list,
                "symbol": "circle",
                "symbolSize": 8 if not is_dimmed else 5,
                "z": 4 if not is_dimmed else 2,
                "itemStyle": {"color": color},
                "lineStyle": {
                    "width": 4 if not is_dimmed else 1.5,
                    "opacity": 0.92 if not is_dimmed else 0.22,
                    "color": color,
                },
                "tooltip": {"formatter": "{@[2]}"},
            }
        )

    series.append(
        {
            "name": "Residential zones",
            "type": "scatter",
            "data": residential_points,
            "symbol": "circle",
            "symbolSize": 14,
            "z": 5,
            "itemStyle": {"color": "#475569"},
            "label": {
                "show": True,
                "formatter": "{@[2]}",
                "position": "top",
                "fontSize": 11,
            },
            "tooltip": {"formatter": "Pickup zone: {@[2]} ({@[0]}, {@[1]})"},
        }
    )
    series.append(
        {
            "name": "Transit Station hub",
            "type": "scatter",
            "data": station_points,
            "symbol": "diamond",
            "symbolSize": 22,
            "z": 6,
            "itemStyle": {"color": "#DC2626"},
            "label": {
                "show": True,
                "formatter": "{@[2]}",
                "position": "bottom",
                "fontWeight": "bold",
                "fontSize": 12,
            },
            "tooltip": {"formatter": "Central hub: {@[2]} ({@[0]}, {@[1]})"},
        }
    )

    return {
        "legend": {"top": 0, "type": "scroll"},
        "tooltip": {"trigger": "item"},
        "grid": {"left": 44, "right": 32, "top": 48, "bottom": 38},
        "xAxis": {
            "type": "value",
            "min": 0.0,
            "max": 6.4,
            "name": "Synthetic X",
            "nameLocation": "middle",
            "nameGap": 24,
            "splitLine": {"lineStyle": {"type": "dashed"}},
        },
        "yAxis": {
            "type": "value",
            "min": 0.0,
            "max": 6.4,
            "name": "Synthetic Y",
            "splitLine": {"lineStyle": {"type": "dashed"}},
        },
        "series": series,
    }


def build_distance_comparison_spec(
    baseline_metrics: Mapping[str, Any], moveai_metrics: Mapping[str, Any]
) -> dict[str, Any]:
    """Compare total synthetic vehicle distance between individual trips and MoveAI."""
    df = pd.DataFrame(
        {
            "Plan": ["Baseline (individual trips)", "MoveAI (shared routes)"],
            "Synthetic distance (km)": [
                float(baseline_metrics["vehicle_km"]),
                float(moveai_metrics["vehicle_km"]),
            ],
        }
    )
    return {
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 48, "right": 20, "top": 24, "bottom": 36},
        "dataset": {"source": df},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value", "name": "Synthetic km"},
        "series": [
            {
                "type": "bar",
                "name": "Synthetic distance (km)",
                "encode": {"x": "Plan", "y": "Synthetic distance (km)"},
                "barMaxWidth": 56,
                "label": {"show": True, "position": "top"},
            }
        ],
    }


def build_routes_and_occupancy_spec(
    baseline_metrics: Mapping[str, Any], moveai_metrics: Mapping[str, Any]
) -> dict[str, Any]:
    """Compare vehicles/routes used and seat occupancy (%) between baseline and MoveAI."""
    df = pd.DataFrame(
        {
            "Metric": ["Vehicles / routes", "Seat occupancy (%)"],
            "Baseline (individual)": [
                float(baseline_metrics["routes"]),
                float(baseline_metrics["occupancy_pct"]),
            ],
            "MoveAI (shared)": [
                float(moveai_metrics["routes"]),
                float(moveai_metrics["occupancy_pct"]),
            ],
        }
    )
    return {
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 48, "right": 20, "top": 36, "bottom": 36},
        "dataset": {"source": df},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value"},
        "series": [
            {
                "type": "bar",
                "name": "Baseline (individual)",
                "encode": {"x": "Metric", "y": "Baseline (individual)"},
                "barMaxWidth": 44,
                "label": {"show": True, "position": "top"},
            },
            {
                "type": "bar",
                "name": "MoveAI (shared)",
                "encode": {"x": "Metric", "y": "MoveAI (shared)"},
                "barMaxWidth": 44,
                "label": {"show": True, "position": "top"},
            },
        ],
    }
