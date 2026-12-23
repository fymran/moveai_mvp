# Ubiquitous MoveAI — Multi-Role Township Shuttle Coordination Prototype

A modular Streamlit + SQLite decision-support and multi-role workflow prototype for coordinating shared home-to-transit-station shuttle rides. Built by **Team Ubiquitous** (UiTM Shah Alam) for **ISP624 (Special Topic in Artificial Intelligence)** and the **Sime Darby Property University Hackathon 2026 (Theme: Planet · Green Transport)**.

> **Live Interactive Prototype:** https://moveaimvp.streamlit.app/  
> **Scope notice:** MoveAI is an educational prototype and synthetic simulation benchmark. Locations, Manhattan grid distances (1.2 synthetic km per coordinate unit), and constant 24 km/h travel times are illustrative assumptions, not observed road-network or field results. Demo role selectors are clearly labelled educational profiles, not production authentication.

---

## Core system workspaces

MoveAI integrates both deterministic routing simulation and a complete persistent multi-role operational lifecycle:

1. **Simulation benchmark:** Configure passenger demand, shuttle seat capacity, departure compatibility window, maximum pickup wait, maximum passenger detour, and scenario seed. Inspect interactive Apache ECharts shuttle corridor maps, ordered stop timelines, and fair side-by-side comparisons against a one-vehicle-per-request baseline.
2. **Passenger portal:** Submit home-to-station ride requests under demo resident profiles, cancel eligible `submitted` requests, and track live shuttle assignment, driver details, scheduled pickup ETA, and boarding progress.
3. **Operator console:** Review incoming resident requests (or load 6 sample morning requests in one click), generate immutable versioned route plan drafts, audit served/unserved request accounting, explicitly approve plans, manage the township shuttle fleet inventory, and dispatch capacity- and conflict-checked vehicles and drivers.
4. **Driver manifest:** View only routes assigned to the active driver profile, start trips, confirm sequential passenger pickups and final `Transit Station` arrival with optional driver notes, and record chronological audit events.

### Request & trip lifecycle

```text
Passenger submits ──► [submitted] ──(Passenger cancels)──► [cancelled]
                           │
             (Operator approves draft plan)
                           ▼
                       [planned]
                           │
       (Operator assigns available shuttle & driver)
                           ▼
                      [assigned]
                           │
               (Driver starts shuttle trip)
                           ▼
                     [in_progress]
                           │
         (Driver completes pickups & station drop-off)
                           ▼
                      [completed]
```

---

## Architecture & module layout

```text
moveai-mvp/
├── app.py                              # Root Streamlit 1.69 entrypoint (Simulation, Passenger, Operator, Driver)
├── moveai/                             # Core application package
│   ├── routing.py                      # Deterministic greedy route heuristic, baseline comparator, and metrics
│   ├── ui_charts.py                    # Apache ECharts network map & baseline comparison chart specs
│   ├── request_repository.py           # SQLite persistence & schema migration for ride_requests
│   ├── request_service.py              # Validation, ownership scoping, and cancellation rules
│   ├── planning_repository.py          # Immutable SQLite triggers & transactions for planning_runs
│   ├── planning_service.py             # Versioned draft creation, staleness checks, and atomic approval
│   ├── dispatch_repository.py          # SQLite persistence for demo_actors, vehicles, assignments, stops, events
│   └── dispatch_service.py             # Role-enforced fleet management, conflict checks, and driver progression
├── tests/                              # Automated verification suite (61 unit, DB-trigger, and AppTest UI tests)
│   ├── test_routing.py                 # 35 deterministic routing & metric invariant tests
│   ├── test_request_service.py         # 9 passenger request persistence & validation tests
│   ├── test_planning_service.py        # 10 draft planning, immutability, migration, and rollback tests
│   ├── test_dispatch_service.py        # 5 fleet capacity, conflict, role-permission, and lifecycle tests
│   └── test_app_ui.py                  # 2 end-to-end headless Streamlit AppTest UI workflow tests
├── docs/                               # Project & ISP624 Design Thinking documentation
│   ├── ISP624_Design_Thinking_Portfolio.md
│   ├── DEVELOPMENT_PLAN.md
│   ├── PROJECT_BRIEF.md
│   └── demo_video/                     # 5-minute demo script, verified results, and checklists
├── .streamlit/config.toml              # MoveAI Green Transport dual-mode theme configuration
├── pyproject.toml & uv.lock            # Reproducible Python 3.11+ package manifest
└── requirements.txt                    # Streamlit Community Cloud deployment requirements
```

---

## Windows setup and run

Use Python 3.11+ (with `uv` or standard `venv`) in PowerShell from the project folder:

```powershell
# Option A: Using uv (recommended)
uv sync
uv run streamlit run app.py

# Option B: Using standard Python venv
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

By default, SQLite stores local operational records in `data/moveai.db` (git-ignored). Override the database location via the `MOVEAI_DB_PATH` environment variable if needed.

## Run automated test suite

```powershell
uv run python -m unittest discover -v
```

All tests use Python's built-in `unittest` and Streamlit's headless `AppTest` framework with temporary SQLite databases.

---

## Routing algorithm & metric definitions

- **Routing heuristic (`routing.py`):** Requests are sorted deterministically by desired departure time. Starting from the earliest ungrouped request, nearby candidates are evaluated and added only if the full trial route satisfies shuttle seat capacity, departure-time spread, every passenger's maximum pickup wait, and every passenger's maximum detour. Pickup stops precede the common `Transit Station` drop-off. Over-capacity requests are explicitly recorded as unserved.
- **Vehicle kilometres:** Sum of Manhattan grid leg distances (× 1.2 synthetic km/unit) along each vehicle's stop sequence, starting at its first pickup (depot repositioning omitted).
- **Routes / vehicles:** One shuttle per planned route; the baseline uses one direct vehicle trip per request under identical distance and capacity assumptions.
- **Passenger waiting:** Pickup arrival time minus requested departure time (at 24 km/h constant synthetic speed). Reported as total passenger-minutes and passenger-weighted average minutes.
- **Passenger detour:** Shared in-vehicle distance from a passenger's pickup to `Transit Station` minus that passenger's direct synthetic distance.
- **Vehicle occupancy:** Total passenger-kilometres divided by total capacity seat-kilometres across routes.

## Limitations and next steps toward a field pilot

1. **Synthetic network:** Coordinates, Manhattan grid scaling, and constant 24 km/h travel times are illustrative proxies; a pilot requires road-network travel-time matrices (e.g., OSRM/GTFS) and station train schedules.
2. **Heuristic optimality:** Greedy insertion is fast, transparent, and reproducible, but order-dependent rather than globally optimal.
3. **Authentication & multi-tenancy:** Local demo profile selectors enforce role boundaries in the service layer for demonstration; production hosting requires OIDC authentication (`st.login`) and managed PostgreSQL.
4. **Evidence gate:** Simulation outputs demonstrate coordination trade-offs under explicit constraints and must not be cited as measured carbon, cost, or congestion reductions until validated with township operators and residents.
