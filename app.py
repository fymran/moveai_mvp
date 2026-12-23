"""MoveAI — Multi-role demand-responsive township shuttle coordination prototype."""
from __future__ import annotations

import json
import sqlite3
from datetime import time

import pandas as pd
import streamlit as st

from moveai.dispatch_repository import DispatchRepository
from moveai.dispatch_service import DispatchService
from moveai.planning_repository import PlanningRepository
from moveai.planning_service import PlanningService
from moveai.request_repository import RideRequestRepository, configured_database_path
from moveai.request_service import RideRequestService
from moveai.routing import NODES, baseline, distance, make_requests, metrics, plan_routes, travel_minutes
from moveai.ui_charts import (
    build_distance_comparison_spec,
    build_route_network_spec,
    build_routes_and_occupancy_spec,
    format_minutes_hhmm,
)

st.set_page_config(
    page_title="MoveAI | Township shared-shuttle coordination",
    page_icon=":material/directions_bus:",
    layout="wide",
)

# Initialize repositories and services
db_path = configured_database_path()
request_repository = RideRequestRepository(db_path)
request_repository.initialize()
request_service = RideRequestService(request_repository)

planning_repository = PlanningRepository(request_repository)
planning_repository.initialize()
planning_service = PlanningService(request_service, planning_repository)

dispatch_repository = DispatchRepository(request_repository)
dispatch_repository.initialize()
dispatch_service = DispatchService(
    request_service, planning_repository, dispatch_repository
)

STATUS_BADGES = {
    "submitted": ("Submitted", "blue", ":material/schedule:"),
    "planned": ("Planned", "violet", ":material/route:"),
    "assigned": ("Shuttle assigned", "orange", ":material/directions_bus:"),
    "in_progress": ("On the way", "green", ":material/navigation:"),
    "completed": ("Completed", "green", ":material/check_circle:"),
    "cancelled": ("Cancelled", "gray", ":material/cancel:"),
}

WORKSPACES = [
    "Simulation benchmark",
    "Passenger portal",
    "Operator console",
    "Driver manifest",
]
WORKSPACE_LABELS = {
    "Simulation benchmark": ":material/analytics: Simulation benchmark",
    "Passenger portal": ":material/person: Passenger portal",
    "Operator console": ":material/hub: Operator console",
    "Driver manifest": ":material/directions_bus: Driver manifest",
}

# Gather live database summary counts for sidebar status panel
all_persisted_requests = request_service.list_for_operator()
status_counts: dict[str, int] = {}
for item in all_persisted_requests:
    status_counts[item["status"]] = status_counts.get(item["status"], 0) + 1
active_trips_count = len(dispatch_repository.list_assignments(active_only=True))

# Top header bar
title_col, nav_col = st.columns([1.1, 1.4], vertical_alignment="bottom")
with title_col:
    st.title("MoveAI", anchor=False)
    st.caption(
        "Coordinating shared home-to-transit shuttle rides · "
        "ISP624 / Sime Darby Property Green Transport prototype"
    )
with nav_col:
    selected_view = st.segmented_control(
        "Workspace role",
        options=WORKSPACES,
        default="Simulation benchmark",
        format_func=lambda opt: WORKSPACE_LABELS[opt],
        selection_mode="single",
        key="workspace_selector",
        width="stretch",
    )

view = selected_view or "Simulation benchmark"

# Sidebar: contextual controls + live operational state
with st.sidebar:
    st.subheader(":material/monitoring: Operational snapshot", anchor=False)
    snap_a, snap_b = st.columns(2)
    snap_a.metric("Submitted", status_counts.get("submitted", 0), border=True)
    snap_b.metric("Planned", status_counts.get("planned", 0), border=True)
    snap_c, snap_d = st.columns(2)
    snap_c.metric("Active shuttles", active_trips_count, border=True)
    snap_d.metric("Completed rides", status_counts.get("completed", 0), border=True)
    st.caption(
        "Synthetic locations, Manhattan distance proxy (1.2 km/unit, 24 km/h), "
        "and demo role selectors (not production authentication)."
    )

    if view == "Simulation benchmark":
        st.subheader(":material/tune: Scenario controls", anchor=False)
        n_requests = st.slider("Passenger requests", 8, 60, 24, 4, key="sim_n_requests")
        capacity = st.selectbox(
            "Shuttle capacity (seats)", [4, 6, 8, 12], index=1, key="sim_capacity"
        )
        window = st.slider(
            "Departure compatibility window (min)", 3, 20, 8, key="sim_window"
        )
        wait_limit = st.slider(
            "Maximum pickup wait (min)", 1, 20, 10, key="sim_wait_limit"
        )
        detour_limit = st.slider(
            "Maximum passenger detour (synthetic km)",
            0.0,
            8.0,
            2.5,
            0.5,
            key="sim_detour_limit",
        )
        seed = st.number_input("Scenario seed", 1, 9999, 42, 1, key="sim_seed")
        st.caption("Same seed + settings reproduce identical deterministic routes.")


# =====================================================================
# VIEW 1: SIMULATION BENCHMARK
# =====================================================================
if view == "Simulation benchmark":
    requests = make_requests(int(n_requests), int(seed))
    for req in requests:
        req["max_wait_min"] = wait_limit

    result = plan_routes(
        requests,
        capacity=capacity,
        time_window=window,
        max_detour_km=detour_limit,
    )
    routes, unserved = result["routes"], result["unserved"]
    base = baseline(requests, capacity)
    bm = metrics(requests, base["routes"], base["unserved"], capacity)
    mm = metrics(requests, routes, unserved, capacity)

    km_delta_pct = (
        round((mm["vehicle_km"] - bm["vehicle_km"]) / bm["vehicle_km"] * 100, 1)
        if bm["vehicle_km"]
        else 0.0
    )
    routes_delta_pct = (
        round((mm["routes"] - bm["routes"]) / bm["routes"] * 100, 1)
        if bm["routes"]
        else 0.0
    )
    served_pct = round(mm["served"] / len(requests) * 100) if requests else 0

    kpi_cols = st.columns(4)
    kpi_cols[0].metric(
        "Passenger requests",
        f"{len(requests)}",
        f"Seed #{int(seed)} morning peak",
        delta_color="off",
        icon=":material/groups:",
        border=True,
        height="stretch",
    )
    kpi_cols[1].metric(
        "Shuttle routes generated",
        f"{mm['routes']}",
        f"{routes_delta_pct:+.0f}% vs {bm['routes']} individual trips",
        delta_color="inverse",
        icon=":material/directions_bus:",
        border=True,
        height="stretch",
    )
    kpi_cols[2].metric(
        "Requests served",
        f"{mm['served']} ({served_pct}%)",
        f"{mm['unserved']} unserved under limits",
        delta_color="off",
        icon=":material/task_alt:",
        border=True,
        height="stretch",
    )
    kpi_cols[3].metric(
        "Total vehicle distance",
        f"{mm['vehicle_km']:.2f} km",
        f"{km_delta_pct:+.1f}% vs {bm['vehicle_km']:.2f} km baseline",
        delta_color="inverse",
        icon=":material/route:",
        border=True,
        height="stretch",
    )

    sim_tab_overview, sim_tab_ledger, sim_tab_method = st.tabs(
        [
            ":material/map: Route map & baseline comparison",
            ":material/table_chart: Requests & route ledger",
            ":material/menu_book: Methodology & limitations",
        ]
    )

    with sim_tab_overview:
        map_col, detail_col = st.columns([1.35, 1.0])
        route_filter_options = ["All routes"] + [r["route_id"] for r in routes]

        with detail_col:
            with st.card(
                "Route timeline inspector",
                icon=":material/format_list_numbered:",
                caption="Inspect ordered stops, passenger load, waiting, and detour",
            ):
                if routes:
                    inspected_id = st.selectbox(
                        "Inspect shuttle route",
                        options=[r["route_id"] for r in routes],
                        format_func=lambda rid: next(
                            f"{r['route_id']} · {r['passengers']}/{r['capacity']} pax · "
                            f"{len(r['stops'])} stops · {r['vehicle_km']:.2f} km"
                            for r in routes
                            if r["route_id"] == rid
                        ),
                        key="sim_inspect_route",
                    )
                    highlight_choice = st.checkbox(
                        "Highlight selected route on network map",
                        value=False,
                        key="sim_highlight_toggle",
                    )
                    inspected_route = next(
                        r for r in routes if r["route_id"] == inspected_id
                    )
                    stop_rows = []
                    pickup_times = inspected_route.get("pickup_times", [])
                    last_clock = 0.0
                    last_loc = inspected_route["requests"][0]["pickup"]
                    for idx, req in enumerate(inspected_route["requests"]):
                        p_time = (
                            pickup_times[idx]
                            if idx < len(pickup_times)
                            else req["departure_min"]
                        )
                        stop_rows.append(
                            {
                                "Stop": f"{idx + 1}. {req['pickup']}",
                                "ETA": format_minutes_hhmm(p_time),
                                "Action": f"+{req['passengers']} pax ({req['request_id']})",
                                "Wait / Detour": (
                                    f"{inspected_route['waits'][req['request_id']]:.1f}m / "
                                    f"{inspected_route['detours'][req['request_id']]:.2f}km"
                                ),
                            }
                        )
                        last_clock = p_time
                        last_loc = req["pickup"]
                    station_eta = last_clock + travel_minutes(
                        distance(last_loc, "Transit Station")
                    )
                    stop_rows.append(
                        {
                            "Stop": f"{len(stop_rows) + 1}. Transit Station",
                            "ETA": format_minutes_hhmm(station_eta),
                            "Action": f"Drop-off ({inspected_route['passengers']} pax)",
                            "Wait / Detour": "Hub arrival",
                        }
                    )
                    st.dataframe(
                        pd.DataFrame(stop_rows),
                        hide_index=True,
                        alt=f"Ordered stop schedule for shuttle {inspected_id}",
                    )
                else:
                    inspected_id = None
                    highlight_choice = False
                    st.caption("No feasible routes generated for current settings.")

        with map_col:
            with st.card(
                "Proposed shared shuttle routes",
                icon=":material/hub:",
                caption="Illustrative coordinate grid · Click legend items to toggle routes",
            ):
                active_highlight = (
                    inspected_id if (highlight_choice and inspected_id) else "All routes"
                )
                st.echarts_chart(
                    build_route_network_spec(NODES, routes, active_highlight),
                    height=370,
                    key="sim_network_chart",
                    alt="Network map connecting residential pickup zones to the central Transit Station hub",
                )

        chart_col_1, chart_col_2 = st.columns(2)
        with chart_col_1:
            with st.card(
                "Total vehicle distance comparison",
                icon=":material/straighten:",
                caption="Same request set and synthetic Manhattan distance model",
            ):
                st.echarts_chart(
                    build_distance_comparison_spec(bm, mm),
                    height=260,
                    key="sim_dist_chart",
                    alt=(
                        f"Total synthetic distance drops from {bm['vehicle_km']} km "
                        f"in baseline to {mm['vehicle_km']} km with MoveAI"
                    ),
                )
        with chart_col_2:
            with st.card(
                "Vehicles used & seat occupancy",
                icon=":material/pie_chart:",
                caption="Routes dispatched vs distance-weighted seat utilization (%)",
            ):
                st.echarts_chart(
                    build_routes_and_occupancy_spec(bm, mm),
                    height=260,
                    key="sim_occ_chart",
                    alt=(
                        f"MoveAI uses {mm['routes']} routes at {mm['occupancy_pct']}% occupancy "
                        f"versus {bm['routes']} baseline routes at {bm['occupancy_pct']}% occupancy"
                    ),
                )

        with st.card(
            "Auditable baseline versus MoveAI scorecard",
            icon=":material/fact_check:",
            caption="All figures are deterministic synthetic simulation outputs, not field measurements",
        ):
            comparison = pd.DataFrame(
                [
                    {
                        "Metric": "Total vehicle distance (synthetic km)",
                        "Individual-trip baseline": bm["vehicle_km"],
                        "MoveAI shared heuristic": mm["vehicle_km"],
                    },
                    {
                        "Metric": "Vehicles / routes required",
                        "Individual-trip baseline": bm["routes"],
                        "MoveAI shared heuristic": mm["routes"],
                    },
                    {
                        "Metric": "Requests served",
                        "Individual-trip baseline": bm["served"],
                        "MoveAI shared heuristic": mm["served"],
                    },
                    {
                        "Metric": "Requests unserved",
                        "Individual-trip baseline": bm["unserved"],
                        "MoveAI shared heuristic": mm["unserved"],
                    },
                    {
                        "Metric": "Total passenger waiting (synthetic passenger-minutes)",
                        "Individual-trip baseline": bm["total_wait_min"],
                        "MoveAI shared heuristic": mm["total_wait_min"],
                    },
                    {
                        "Metric": "Average passenger waiting (synthetic minutes)",
                        "Individual-trip baseline": bm["average_wait_min"],
                        "MoveAI shared heuristic": mm["average_wait_min"],
                    },
                    {
                        "Metric": "Average passenger detour (synthetic km)",
                        "Individual-trip baseline": bm["average_detour_km"],
                        "MoveAI shared heuristic": mm["average_detour_km"],
                    },
                    {
                        "Metric": "Distance-weighted vehicle occupancy (%)",
                        "Individual-trip baseline": bm["occupancy_pct"],
                        "MoveAI shared heuristic": mm["occupancy_pct"],
                    },
                ]
            )
            st.dataframe(
                comparison,
                hide_index=True,
                alt="Metric comparison table between individual-trip baseline and MoveAI heuristic",
            )

    with sim_tab_ledger:
        st.subheader("Planned shuttle stop sequences", anchor=False)
        route_rows = [
            {
                "Vehicle": r["route_id"],
                "Requests": ", ".join(x["request_id"] for x in r["requests"]),
                "Passengers / capacity": f"{r['passengers']} / {r['capacity']}",
                "Stop sequence": " → ".join(r["stops"]),
                "Distance (synthetic km)": r["vehicle_km"],
                "Waits (min)": ", ".join(f"{k}: {v:.1f}" for k, v in r["waits"].items()),
                "Detours (km)": ", ".join(f"{k}: {v:.2f}" for k, v in r["detours"].items()),
            }
            for r in routes
        ]
        st.dataframe(
            pd.DataFrame(route_rows),
            hide_index=True,
            alt="Full table of generated shuttle routes, stop orders, waits, and detours",
        )

        st.subheader("Synthetic passenger request set", anchor=False)
        req_df = pd.DataFrame(requests)
        if not req_df.empty:
            req_df["Requested departure"] = req_df["departure_min"].map(format_minutes_hhmm)
            st.dataframe(
                req_df.drop(columns="departure_min"),
                hide_index=True,
                alt="Generated synthetic morning commute requests",
            )
        if unserved:
            st.warning(
                f"{len(unserved)} request(s) could not be served under the selected constraints.",
                title="Unserved requests",
                icon=":material/warning:",
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Request": x["request"]["request_id"], "Reason": x["reason"]}
                        for x in unserved
                    ]
                ),
                hide_index=True,
                alt="Unserved requests and constraint reasons",
            )
        else:
            st.success(
                "Every request in this scenario was assigned to exactly one feasible route.",
                title="Complete request accounting",
                icon=":material/check_circle:",
            )
        st.download_button(
            "Download synthetic requests (CSV)",
            pd.DataFrame(requests).to_csv(index=False).encode("utf-8"),
            "moveai_synthetic_requests.csv",
            "text/csv",
            icon=":material/download:",
        )

    with sim_tab_method:
        m_col1, m_col2 = st.columns(2)
        with m_col1:
            with st.card("Routing heuristic & metric formulas", icon=":material/functions:"):
                st.markdown(
                    "- **Deterministic greedy grouping:** Requests are sorted by desired departure time. "
                    "Starting from the earliest ungrouped request, nearby compatible candidates are "
                    "tested and added only if the entire route satisfies seat capacity, departure spread, "
                    "maximum pickup wait, and maximum passenger detour.\n"
                    "- **Vehicle distance:** Sum of Manhattan grid distances (× 1.2 synthetic km/unit) "
                    "along the stop sequence; omits depot repositioning.\n"
                    "- **Passenger waiting & detour:** Pickup arrival minus requested departure (at 24 km/h "
                    "synthetic speed), and actual in-vehicle distance to station minus direct distance.\n"
                    "- **Occupancy:** Total passenger-km divided by total seat-capacity-km.\n"
                    "- **Fair baseline:** One direct vehicle trip per request under identical assumptions."
                )
        with m_col2:
            with st.card("Honest scope & prototype limitations", icon=":material/verified_user:"):
                st.markdown(
                    "- **Synthetic network:** Coordinates, 1.2 km grid scale, and constant 24 km/h speed "
                    "are illustrative proxies, not road-network GIS or live GPS data.\n"
                    "- **Not globally optimal:** Greedy insertion is fast, explainable, and deterministic, "
                    "but order-dependent compared to exact MILP/VRPTW solvers.\n"
                    "- **Human-in-the-loop:** MoveAI proposes shared routes; a township operator reviews "
                    "unserved trade-offs before approving and dispatching vehicles.\n"
                    "- **No unverified claims:** Simulation metrics do not prove real-world resident "
                    "adoption, operating cost savings, or carbon reductions without a field pilot."
                )


# =====================================================================
# VIEW 2: PASSENGER PORTAL
# =====================================================================
elif view == "Passenger portal":
    passengers = dispatch_service.list_actors(role="passenger")
    passenger_map = {p["actor_id"]: p["display_name"] for p in passengers}

    top_p_col1, top_p_col2 = st.columns([1.0, 1.5], vertical_alignment="bottom")
    with top_p_col1:
        demo_passenger = st.selectbox(
            "Active resident demo profile (not authentication)",
            options=list(passenger_map),
            format_func=lambda pid: f"{passenger_map[pid]} ({pid})",
            key="passenger_actor_select",
        )
    with top_p_col2:
        st.caption(
            "Submit a morning feeder ride request to the Transit Station, then track it live as "
            "the operator approves a route plan and your shuttle driver completes pickups."
        )

    form_col, map_preview_col = st.columns([1.05, 1.25])
    with form_col:
        with st.card(
            "Book a shared shuttle to Transit Station",
            icon=":material/hail:",
            caption="Requests are persisted in SQLite and validated before planning",
        ):
            with st.form("passenger_request_form"):
                pickup_options = [node for node in NODES if node != "Transit Station"]
                pickup = st.selectbox("Residential pickup zone", pickup_options)
                dep_col, pax_col = st.columns(2)
                departure_time = dep_col.time_input(
                    "Requested departure", value=time(7, 30), step=300
                )
                passenger_count = pax_col.number_input(
                    "Passengers", min_value=1, max_value=12, value=1, step=1
                )
                direct_km = distance(pickup, "Transit Station")
                st.caption(
                    f"Destination: **Transit Station** · Direct synthetic distance: **{direct_km:.2f} km** "
                    f"(~{travel_minutes(direct_km):.0f} min direct)"
                )
                submitted = st.form_submit_button(
                    "Submit ride request",
                    type="primary",
                    icon=":material/send:",
                    width="stretch",
                )

            if submitted:
                try:
                    created_req = request_service.create_request(
                        passenger_id=demo_passenger,
                        pickup=pickup,
                        destination="Transit Station",
                        departure_min=departure_time.hour * 60 + departure_time.minute,
                        passenger_count=int(passenger_count),
                    )
                    st.success(
                        f"Request `{created_req['request_id'][:8]}` submitted for "
                        f"{pickup} at {departure_time.strftime('%H:%M')}.",
                        title="Ride request saved",
                        icon=":material/check_circle:",
                    )
                except ValueError as error:
                    st.error(str(error), title="Validation error", icon=":material/error:")

    with map_preview_col:
        with st.card(
            "Township feeder zones",
            icon=":material/location_city:",
            caption="Supported residential pickup nodes surrounding the central Transit Station",
        ):
            st.echarts_chart(
                build_route_network_spec(NODES, []),
                height=310,
                key="passenger_zone_map",
                alt="Map of seven residential pickup zones around the central Transit Station",
            )

    st.subheader("Your ride requests & live shuttle status", anchor=False)
    my_requests = list(reversed(request_service.list_for_passenger(demo_passenger)))
    if not my_requests:
        st.info(
            "No ride requests stored for this resident profile yet. Submit a request above "
            "or load sample morning requests in the Operator console.",
            title="No requests yet",
            icon=":material/info:",
        )
    else:
        for req in my_requests:
            badge_text, badge_color, badge_icon = STATUS_BADGES.get(
                req["status"], (req["status"], "gray", ":material/info:")
            )
            dep_str = format_minutes_hhmm(req["departure_min"])
            with st.container(border=True):
                row_left, row_mid, row_right = st.columns(
                    [1.5, 1.6, 0.8], vertical_alignment="center"
                )
                with row_left:
                    st.markdown(
                        f"**{req['pickup']} → {req['destination']}** · `{req['request_id'][:8]}`"
                    )
                    st.caption(
                        f"Requested departure: **{dep_str}** · "
                        f"**{req['passenger_count']}** passenger(s)"
                    )
                with row_mid:
                    st.badge(badge_text, color=badge_color, icon=badge_icon)
                    if req["status"] in ("assigned", "in_progress", "completed"):
                        dispatch_info = dispatch_service.get_request_dispatch_info(
                            demo_passenger, req["request_id"]
                        )
                        if dispatch_info:
                            eta_str = format_minutes_hhmm(dispatch_info["pickup_time_min"])
                            stop_state = (
                                "Boarded"
                                if dispatch_info["pickup_stop_status"] == "completed"
                                else f"Scheduled pickup {eta_str}"
                            )
                            st.caption(
                                f"Shuttle **{dispatch_info['vehicle_id']}** ({dispatch_info['vehicle_label']}) · "
                                f"Driver: **{dispatch_info['driver_name']}** · {stop_state}"
                            )
                    elif req["status"] == "planned":
                        st.caption("Included in an approved route plan; awaiting shuttle & driver assignment.")
                    elif req["status"] == "submitted":
                        st.caption("Waiting for operator route planning.")
                with row_right:
                    if req["status"] == "submitted":
                        if st.button(
                            "Cancel request",
                            key=f"cancel_{req['request_id']}",
                            icon=":material/cancel:",
                            width="stretch",
                        ):
                            try:
                                request_service.cancel_request(
                                    req["request_id"], demo_passenger
                                )
                                st.rerun()
                            except ValueError as error:
                                st.error(str(error))


# =====================================================================
# VIEW 3: OPERATOR CONSOLE
# =====================================================================
elif view == "Operator console":
    OPERATOR_ID = "demo-operator-1"

    op_head_1, op_head_2 = st.columns([1.8, 1.0], vertical_alignment="center")
    with op_head_1:
        st.caption(
            "Acting as **Hafiy (Township Dispatch Operator · demo-operator-1)** · "
            "Human-in-the-loop planning, explicit run approval, and capacity-checked vehicle dispatch."
        )
    with op_head_2:
        if st.button(
            "Load 6 sample morning requests",
            icon=":material/playlist_add:",
            key="seed_sample_btn",
            width="stretch",
        ):
            created_samples = dispatch_service.seed_sample_morning_requests(OPERATOR_ID)
            st.session_state["op_plan_multiselect"] = [
                r["request_id"] for r in planning_service.list_plannable_requests()
            ]
            st.toast(f"Added {len(created_samples)} sample morning requests.")
            st.rerun()

    vehicles_all = dispatch_service.list_vehicles()
    drivers_all = dispatch_service.list_drivers_with_availability()
    avail_vehicles = [v for v in vehicles_all if v["available"]]
    avail_drivers = [d for d in drivers_all if d["available"]]

    op_kpis = st.columns(4)
    op_kpis[0].metric(
        "Submitted queue",
        status_counts.get("submitted", 0),
        "Eligible for draft planning",
        delta_color="off",
        icon=":material/inbox:",
        border=True,
        height="stretch",
    )
    op_kpis[1].metric(
        "Approved & awaiting shuttle",
        status_counts.get("planned", 0),
        "Ready for vehicle dispatch",
        delta_color="off",
        icon=":material/assignment_turned_in:",
        border=True,
        height="stretch",
    )
    op_kpis[2].metric(
        "Available shuttles",
        f"{len(avail_vehicles)} / {len(vehicles_all)}",
        f"{active_trips_count} currently dispatched",
        delta_color="off",
        icon=":material/local_shipping:",
        border=True,
        height="stretch",
    )
    op_kpis[3].metric(
        "Available drivers",
        f"{len(avail_drivers)} / {len(drivers_all)}",
        "Conflict-checked roster",
        delta_color="off",
        icon=":material/badge:",
        border=True,
        height="stretch",
    )

    op_tab_plan, op_tab_dispatch, op_tab_fleet = st.tabs(
        [
            ":material/route: 1. Request queue & route planning",
            ":material/send_time_extension: 2. Vehicle & driver dispatch",
            ":material/garage: 3. Shuttle fleet inventory",
        ]
    )

    # --- TAB 1: REQUEST QUEUE & PLANNING ---
    with op_tab_plan:
        operator_requests = request_service.list_for_operator()
        with st.card(
            "All resident ride requests",
            icon=":material/list_alt:",
            caption="Live SQLite ledger across all resident profiles and lifecycle states",
        ):
            if operator_requests:
                op_rows = [
                    {
                        "Request ID": r["request_id"][:8],
                        "Full ID": r["request_id"],
                        "Passenger": r["passenger_id"],
                        "Pickup": r["pickup"],
                        "Departure": format_minutes_hhmm(r["departure_min"]),
                        "Pax": r["passenger_count"],
                        "Status": r["status"],
                        "Created (UTC)": r["created_at"][:19],
                    }
                    for r in operator_requests
                ]
                st.dataframe(
                    pd.DataFrame(op_rows).drop(columns=["Full ID"]),
                    hide_index=True,
                    alt="All persisted passenger ride requests and their current workflow statuses",
                )
            else:
                st.caption(
                    "No persisted requests yet. Click 'Load 6 sample morning requests' above "
                    "or submit one in the Passenger portal."
                )

        plannable_requests = planning_service.list_plannable_requests()
        with st.card(
            "Generate a versioned route plan draft",
            icon=":material/auto_awesome_motion:",
            caption="Runs deterministic greedy grouping on selected 'submitted' requests",
        ):
            created_run_id = None
            if plannable_requests:
                request_by_id = {r["request_id"]: r for r in plannable_requests}
                selected_request_ids = st.multiselect(
                    "Select submitted requests to include in draft",
                    options=list(request_by_id),
                    default=list(request_by_id),
                    format_func=lambda rid: (
                        f"{rid[:8]} · {request_by_id[rid]['pickup']} @ "
                        f"{format_minutes_hhmm(request_by_id[rid]['departure_min'])} · "
                        f"{request_by_id[rid]['passenger_count']} pax"
                    ),
                    key="op_plan_multiselect",
                )
                cfg_cols = st.columns(4)
                plan_capacity = cfg_cols[0].selectbox(
                    "Planning capacity (seats)",
                    [4, 6, 8, 12],
                    index=1,
                    key="plan_capacity",
                )
                plan_window = cfg_cols[1].slider(
                    "Departure window (min)", 3, 20, 12, key="plan_window"
                )
                plan_wait = cfg_cols[2].slider(
                    "Max pickup wait (min)", 1, 20, 10, key="plan_wait"
                )
                plan_detour = cfg_cols[3].slider(
                    "Max detour (synthetic km)",
                    0.0,
                    8.0,
                    3.0,
                    0.5,
                    key="plan_detour",
                )
                if st.button(
                    "Generate draft route plan",
                    type="primary",
                    icon=":material/play_arrow:",
                    key="gen_draft_btn",
                ):
                    try:
                        created = planning_service.create_draft(
                            selected_request_ids,
                            {
                                "capacity": plan_capacity,
                                "time_window": plan_window,
                                "max_wait_min": plan_wait,
                                "max_detour_km": plan_detour,
                            },
                        )
                        created_run_id = created["run_id"]
                        st.success(
                            f"Draft `{created_run_id[:8]}` saved. Review routes and unserved checks below to approve.",
                            title="Draft created",
                            icon=":material/check_circle:",
                        )
                    except ValueError as error:
                        st.error(str(error), title="Cannot create draft", icon=":material/error:")
            else:
                st.caption("No 'submitted' requests are currently waiting for planning.")

        planning_runs = planning_service.list_runs()
        if planning_runs:
            run_by_id = {run["run_id"]: run for run in planning_runs}
            default_run_id = created_run_id or planning_runs[0]["run_id"]
            with st.card(
                "Review & approve saved planning runs",
                icon=":material/grading:",
                caption="Immutable snapshots ensure stale or altered requests cannot be approved",
            ):
                selected_run_id = st.selectbox(
                    "Select planning run",
                    options=list(run_by_id),
                    index=list(run_by_id).index(default_run_id),
                    format_func=lambda rid: (
                        f"[{run_by_id[rid]['status'].upper()}] {rid[:8]} · "
                        f"created {run_by_id[rid]['created_at'][:19]} UTC"
                    ),
                    key="op_run_selector",
                )
                selected_run = run_by_id[selected_run_id]
                run_config = json.loads(selected_run["config_json"])
                run_result = json.loads(selected_run["result_json"])
                run_metrics = run_result["metrics"]

                rev_map_col, rev_stat_col = st.columns([1.2, 1.0])
                with rev_map_col:
                    st.echarts_chart(
                        build_route_network_spec(NODES, run_result["routes"]),
                        height=300,
                        key=f"run_map_{selected_run_id}",
                        alt="Proposed shuttle routes for the selected planning run",
                    )
                with rev_stat_col:
                    st.markdown(
                        f"**Run `{selected_run['run_id'][:8]}`** · Status: **{selected_run['status']}** · "
                        f"Planner: `{selected_run['planner_version']}`"
                    )
                    st.caption(
                        f"Capacity: {run_config['capacity']} seats · Window: {run_config['time_window']} min · "
                        f"Max wait: {run_config['max_wait_min']} min · Max detour: {run_config['max_detour_km']} km"
                    )
                    m_df = pd.DataFrame(
                        [
                            {"Metric": "Routes generated", "Value": run_metrics["routes"]},
                            {"Metric": "Requests served", "Value": run_metrics["served"]},
                            {"Metric": "Requests unserved", "Value": run_metrics["unserved"]},
                            {"Metric": "Vehicle distance (km)", "Value": run_metrics["vehicle_km"]},
                            {"Metric": "Avg wait (min)", "Value": run_metrics["average_wait_min"]},
                            {"Metric": "Avg detour (km)", "Value": run_metrics["average_detour_km"]},
                            {"Metric": "Seat occupancy (%)", "Value": run_metrics["occupancy_pct"]},
                        ]
                    )
                    st.dataframe(
                        m_df,
                        hide_index=True,
                        alt="Summary metrics for the selected planning run",
                    )

                if run_result["routes"]:
                    r_rows = [
                        {
                            "Route": r["route_id"],
                            "Requests": ", ".join(req["request_id"][:8] for req in r["requests"]),
                            "Load": f"{r['passengers']} / {r['capacity']} pax",
                            "Stops": " → ".join(r["stops"]),
                            "Distance (km)": r["vehicle_km"],
                        }
                        for r in run_result["routes"]
                    ]
                    st.dataframe(
                        pd.DataFrame(r_rows),
                        hide_index=True,
                        alt="Routes proposed in the selected planning run",
                    )

                if run_result["unserved"]:
                    st.warning(
                        f"{len(run_result['unserved'])} selected request(s) remain unserved in this plan.",
                        title="Partial plan notice",
                        icon=":material/warning:",
                    )
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Request": item["request"]["request_id"][:8],
                                    "Reason": item["reason"],
                                }
                                for item in run_result["unserved"]
                            ]
                        ),
                        hide_index=True,
                        alt="Unserved requests in the selected planning run",
                    )

                if selected_run["status"] == "draft":
                    reviewed = st.checkbox(
                        "I reviewed the constraints, route stop sequences, unserved outcomes, and metrics.",
                        key=f"review_plan_{selected_run_id}",
                    )
                    if st.button(
                        "Approve planning run for dispatch",
                        type="primary",
                        icon=":material/verified:",
                        disabled=not reviewed,
                        key=f"approve_btn_{selected_run_id}",
                    ):
                        try:
                            planning_service.approve_run(selected_run_id)
                            st.toast("Planning run approved! Switch to tab 2 to assign shuttles & drivers.")
                            st.rerun()
                        except (ValueError, sqlite3.Error) as error:
                            st.error(str(error), title="Approval rejected", icon=":material/error:")
                else:
                    st.success(
                        f"Approved at {selected_run['approved_at'][:19]} UTC. Ready for vehicle & driver dispatch in Tab 2.",
                        title="Approved planning run",
                        icon=":material/verified:",
                    )

    # --- TAB 2: VEHICLE & DRIVER DISPATCH ---
    with op_tab_dispatch:
        approved_runs = [r for r in planning_service.list_runs() if r["status"] == "approved"]
        if not approved_runs:
            st.info(
                "No approved planning runs yet. Create and approve a draft plan in Tab 1 first.",
                title="Awaiting approved route plan",
                icon=":material/info:",
            )
        else:
            approved_by_id = {r["run_id"]: r for r in approved_runs}
            dispatch_run_id = st.selectbox(
                "Select approved planning run to dispatch",
                options=list(approved_by_id),
                format_func=lambda rid: (
                    f"Run {rid[:8]} · approved {approved_by_id[rid]['approved_at'][:19]} UTC"
                ),
                key="dispatch_run_select",
            )
            dispatch_run = approved_by_id[dispatch_run_id]
            dispatch_routes = json.loads(dispatch_run["result_json"]).get("routes", [])
            existing_assignments = {
                a["route_id"]: a
                for a in dispatch_service.list_assignments_for_operator(
                    OPERATOR_ID, run_id=dispatch_run_id
                )
            }

            for route in dispatch_routes:
                rid = route["route_id"]
                assigned = existing_assignments.get(rid)
                with st.card(
                    f"Route {rid} · {route['passengers']} passenger(s) · {route['vehicle_km']:.2f} km",
                    icon=":material/directions_bus:",
                    caption=" → ".join(route["stops"]),
                ):
                    if assigned:
                        st.badge(
                            f"Status: {assigned['status']} · Vehicle {assigned['vehicle_id']} · Driver {assigned['driver_id']}",
                            color="green" if assigned["status"] == "completed" else "orange",
                            icon=":material/check_circle:",
                        )
                    else:
                        eligible_vehicles = [
                            v
                            for v in avail_vehicles
                            if int(v["seat_capacity"]) >= int(route["passengers"])
                        ]
                        if not eligible_vehicles or not avail_drivers:
                            st.warning(
                                "No available active vehicle with sufficient seat capacity or no free driver right now.",
                                title="Resource unavailable",
                                icon=":material/warning:",
                            )
                        else:
                            d_col1, d_col2, d_col3 = st.columns(
                                [1.2, 1.2, 0.8], vertical_alignment="bottom"
                            )
                            chosen_vehicle = d_col1.selectbox(
                                "Assign shuttle vehicle",
                                options=[v["vehicle_id"] for v in eligible_vehicles],
                                format_func=lambda vid: next(
                                    f"{v['vehicle_id']} · {v['label']} ({v['seat_capacity']} seats)"
                                    for v in eligible_vehicles
                                    if v["vehicle_id"] == vid
                                ),
                                key=f"veh_sel_{dispatch_run_id}_{rid}",
                            )
                            chosen_driver = d_col2.selectbox(
                                "Assign shuttle driver",
                                options=[d["actor_id"] for d in avail_drivers],
                                format_func=lambda did: next(
                                    f"{d['display_name']}"
                                    for d in avail_drivers
                                    if d["actor_id"] == did
                                ),
                                key=f"drv_sel_{dispatch_run_id}_{rid}",
                            )
                            if d_col3.button(
                                "Dispatch shuttle",
                                type="primary",
                                icon=":material/send:",
                                key=f"assign_btn_{dispatch_run_id}_{rid}",
                                width="stretch",
                            ):
                                try:
                                    dispatch_service.assign_route(
                                        operator_id=OPERATOR_ID,
                                        run_id=dispatch_run_id,
                                        route_id=rid,
                                        vehicle_id=chosen_vehicle,
                                        driver_id=chosen_driver,
                                    )
                                    st.toast(
                                        f"Dispatched {rid} to {chosen_vehicle} ({chosen_driver})!"
                                    )
                                    st.rerun()
                                except (ValueError, PermissionError) as error:
                                    st.error(str(error), title="Dispatch failed", icon=":material/error:")

        all_assignments = dispatch_service.list_assignments_for_operator(OPERATOR_ID)
        if all_assignments:
            with st.card(
                "Active & historical dispatch log",
                icon=":material/history:",
                caption="Audit trail across all dispatched shuttle trips",
            ):
                a_rows = [
                    {
                        "Assignment": a["assignment_id"][:8],
                        "Plan Run": a["run_id"][:8],
                        "Route": a["route_id"],
                        "Vehicle": a["vehicle_id"],
                        "Driver": a["driver_id"],
                        "Pax": a["passenger_total"],
                        "Status": a["status"],
                        "Assigned (UTC)": a["assigned_at"][:19],
                    }
                    for a in all_assignments
                ]
                st.dataframe(
                    pd.DataFrame(a_rows),
                    hide_index=True,
                    alt="Operator log of all assigned, in-progress, and completed shuttle trips",
                )

    # --- TAB 3: FLEET INVENTORY ---
    with op_tab_fleet:
        fleet_col, add_veh_col = st.columns([1.4, 1.0])
        with fleet_col:
            with st.card(
                "Managed township shuttle fleet",
                icon=":material/directions_bus_filled:",
                caption="Vehicles with active assignments cannot be deactivated mid-trip",
            ):
                for veh in vehicles_all:
                    with st.container(border=True):
                        vc1, vc2, vc3 = st.columns([1.4, 1.0, 0.8], vertical_alignment="center")
                        vc1.markdown(f"**{veh['vehicle_id']}** · {veh['label']}")
                        vc1.caption(f"Capacity: **{veh['seat_capacity']} seats**")
                        if not veh["active"]:
                            vc2.badge("Maintenance / inactive", color="gray", icon=":material/build:")
                        elif veh["available"]:
                            vc2.badge("Available", color="green", icon=":material/check_circle:")
                        else:
                            vc2.badge(
                                f"On route {veh['active_route_id']}",
                                color="orange",
                                icon=":material/navigation:",
                            )
                        toggle_label = "Deactivate" if veh["active"] else "Activate"
                        if vc3.button(
                            toggle_label,
                            key=f"veh_toggle_{veh['vehicle_id']}",
                            disabled=(veh["active"] and not veh["available"]),
                            width="stretch",
                        ):
                            try:
                                dispatch_service.set_vehicle_active(
                                    OPERATOR_ID, veh["vehicle_id"], not bool(veh["active"])
                                )
                                st.rerun()
                            except ValueError as error:
                                st.error(str(error))

        with add_veh_col:
            with st.card(
                "Register new shuttle vehicle",
                icon=":material/add_circle:",
                caption="Add capacity to the local demo fleet",
            ):
                with st.form("add_vehicle_form"):
                    new_vid = st.text_input("Vehicle code", placeholder="SHUTTLE-05")
                    new_vlabel = st.text_input(
                        "Vehicle description", placeholder="Elmina Electric Van 05"
                    )
                    new_vcap = st.selectbox("Seat capacity", [4, 6, 8, 12, 16], index=1)
                    add_v_sub = st.form_submit_button(
                        "Register shuttle",
                        type="primary",
                        icon=":material/add:",
                        width="stretch",
                    )
                if add_v_sub:
                    try:
                        created_v = dispatch_service.create_vehicle(
                            OPERATOR_ID, new_vid, new_vlabel, new_vcap
                        )
                        st.success(
                            f"Registered `{created_v['vehicle_id']}` ({created_v['seat_capacity']} seats).",
                            title="Vehicle added",
                        )
                        st.rerun()
                    except (ValueError, PermissionError) as error:
                        st.error(str(error), title="Could not add vehicle")


# =====================================================================
# VIEW 4: DRIVER MANIFEST
# =====================================================================
elif view == "Driver manifest":
    drivers = dispatch_service.list_actors(role="driver")
    driver_map = {d["actor_id"]: d["display_name"] for d in drivers}

    drv_col1, drv_col2 = st.columns([1.0, 1.5], vertical_alignment="bottom")
    with drv_col1:
        active_driver = st.selectbox(
            "Active driver demo profile (not authentication)",
            options=list(driver_map),
            format_func=lambda did: f"{driver_map[did]} ({did})",
            key="driver_actor_select",
        )
    with drv_col2:
        st.caption(
            "Drivers only see routes assigned to them. Starting a trip and completing each ordered "
            "stop automatically updates passenger and operator statuses."
        )

    my_assignments = dispatch_service.list_assignments_for_driver(active_driver)
    active_list = [a for a in my_assignments if a["status"] in ("assigned", "in_progress")]
    completed_list = [a for a in my_assignments if a["status"] == "completed"]

    if not active_list:
        st.info(
            "No active route assigned to this driver right now. Approve a plan and dispatch a "
            "shuttle in the Operator console.",
            title="Standing by for dispatch",
            icon=":material/directions_bus:",
        )
    else:
        current = active_list[0]
        details = dispatch_service.get_assignment_details(
            active_driver, current["assignment_id"]
        )
        route_obj = details["route"]
        stops = details["stops"]
        events = details["events"]
        done_count = sum(1 for s in stops if s["status"] == "completed")
        total_stops = len(stops)

        manifest_left, manifest_right = st.columns([1.15, 1.15])
        with manifest_left:
            with st.card(
                f"Active trip · Route {current['route_id']} on {current['vehicle_id']}",
                icon=":material/navigation:",
                caption=(
                    f"{current['passenger_total']} total passenger(s) · "
                    f"{current['vehicle_km']:.2f} synthetic km · Status: {current['status']}"
                ),
            ):
                st.progress(
                    int(round(done_count / total_stops * 100)) if total_stops else 0,
                    text=f"Stop progress: {done_count} of {total_stops} stops completed",
                )

                for stop in stops:
                    eta = format_minutes_hhmm(stop["planned_time_min"])
                    is_done = stop["status"] == "completed"
                    action_desc = (
                        f"Pick up {stop['passenger_delta']} pax (req `{stop['request_id'][:8]}`)"
                        if stop["stop_type"] == "pickup" and stop["request_id"]
                        else f"Final hub drop-off ({abs(stop['passenger_delta'])} pax)"
                    )
                    prefix = ":green-badge[Done]" if is_done else ":orange-badge[Next / Pending]"
                    st.markdown(
                        f"{prefix} **Stop {stop['stop_order'] + 1}: {stop['location']}** "
                        f"({eta}) — {action_desc}"
                    )

                if current["status"] == "assigned":
                    if st.button(
                        "Start shuttle trip",
                        type="primary",
                        icon=":material/play_arrow:",
                        key=f"start_trip_{current['assignment_id']}",
                        width="stretch",
                    ):
                        try:
                            dispatch_service.start_trip(
                                active_driver, current["assignment_id"]
                            )
                            st.toast("Trip started! Passengers now see 'On the way'.")
                            st.rerun()
                        except (ValueError, PermissionError) as error:
                            st.error(str(error))
                elif current["status"] == "in_progress":
                    next_pending = next(
                        (s for s in stops if s["status"] == "pending"), None
                    )
                    if next_pending:
                        with st.form(f"complete_stop_form_{current['assignment_id']}"):
                            note_input = st.text_input(
                                f"Driver note for Stop {next_pending['stop_order'] + 1} ({next_pending['location']})",
                                placeholder="Optional note, e.g., Passengers boarded safely",
                            )
                            btn_text = (
                                f"Confirm final arrival at {next_pending['location']}"
                                if next_pending["stop_type"] == "dropoff"
                                else f"Confirm pickup at {next_pending['location']}"
                            )
                            sub_stop = st.form_submit_button(
                                btn_text,
                                type="primary",
                                icon=":material/check:",
                                width="stretch",
                            )
                        if sub_stop:
                            try:
                                updated_a = dispatch_service.complete_next_stop(
                                    active_driver,
                                    current["assignment_id"],
                                    note=note_input,
                                )
                                if updated_a["status"] == "completed":
                                    st.toast("Route completed at Transit Station!")
                                else:
                                    st.toast(f"Completed stop at {next_pending['location']}.")
                                st.rerun()
                            except (ValueError, PermissionError) as error:
                                st.error(str(error))

        with manifest_right:
            with st.card(
                "Assigned shuttle corridor map",
                icon=":material/map:",
                caption="Ordered pickup sequence ending at Transit Station",
            ):
                st.echarts_chart(
                    build_route_network_spec(NODES, [route_obj]),
                    height=310,
                    key=f"drv_map_{current['assignment_id']}",
                    alt=f"Assigned route map for {current['route_id']}",
                )
            with st.card("Trip event log", icon=":material/receipt_long:"):
                ev_rows = [
                    {
                        "Time (UTC)": e["created_at"][11:19],
                        "Event": e["event_type"],
                        "Details": e["note"],
                    }
                    for e in events
                ]
                st.dataframe(
                    pd.DataFrame(ev_rows),
                    hide_index=True,
                    alt="Chronological trip events recorded for this route assignment",
                )

    if completed_list:
        with st.expander(
            f"Completed trips for {driver_map[active_driver]} ({len(completed_list)})",
            icon=":material/task_alt:",
        ):
            c_rows = [
                {
                    "Assignment": c["assignment_id"][:8],
                    "Route": c["route_id"],
                    "Vehicle": c["vehicle_id"],
                    "Passengers": c["passenger_total"],
                    "Distance (km)": c["vehicle_km"],
                    "Completed (UTC)": (c["completed_at"] or "")[:19],
                }
                for c in completed_list
            ]
            st.dataframe(
                pd.DataFrame(c_rows),
                hide_index=True,
                alt="Completed shuttle trips for the selected driver",
            )
