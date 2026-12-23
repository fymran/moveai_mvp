# MoveAI Development Plan

**Purpose:** Evolve the existing hackathon prototype into a demonstrable
multi-user web prototype for passengers, operators, and drivers. This
plan is based on the repository audit supplied on 26 October 2026;
update it as the code changes.

## 1. Product goal

MoveAI coordinates proposed shared shuttle trips between residential
areas and public transport stations.

-   **Passenger:** submits and tracks ride requests.
-   **Operator/dispatcher:** reviews requests, generates and approves
    routes, assigns vehicles/drivers, and monitors service.
-   **Driver:** views assigned stops and updates trip progress.
-   **Administrator/township management:** optional later role for
    configuration and reporting.

The target is a functional educational/portfolio prototype, not a
production transport service.

## 2. Current implementation status (Updated 23 December 2026)

Repository: `c:\Users\Hafiy Imran\Projects\active\moveai-mvp`

Implemented modules (Phases 0–4 completed):
- `app.py` & `ui_charts.py` --- Multi-role Streamlit 1.69 web application (`Simulation benchmark`, `Passenger portal`, `Operator console`, `Driver manifest`) with Apache ECharts corridor maps, baseline comparison charts, and `.streamlit/config.toml` dual-mode Green Transport theming.
- `routing.py` --- Deterministic greedy route-planning heuristic, fair individual-trip baseline, and hand-verifiable service/operating metrics.
- `request_repository.py` & `request_service.py` --- Phase 1 SQLite passenger request persistence, validation, ownership scoping, cancellation rules, and safe foreign-key-aware schema migration.
- `planning_repository.py` & `planning_service.py` --- Phase 2 immutable planning run drafts, staleness protection, served/unserved accounting, and atomic operator approval.
- `dispatch_repository.py` & `dispatch_service.py` --- Phase 3 managed shuttle fleet inventory, driver roster availability, role-enforced route dispatch, capacity/conflict checks, sequential stop completion, and trip event logging.
- `test_routing.py`, `test_request_service.py`, `test_planning_service.py`, `test_dispatch_service.py`, `test_app_ui.py` --- Automated unit, integration, migration, authorization, and headless Streamlit `AppTest` UI tests.

### Checks reported as passed

-   `python -B -m unittest -v test_routing.py`: 35 tests passed.
-   AST parsing and imports passed.
-   Headless Streamlit `AppTest`: zero app exceptions.
-   These checks do not establish manual browser, hosting, concurrency,
    or deployment correctness.

### Existing routing behavior and limitations

-   Deterministic greedy route-planning heuristic.
-   Illustrative coordinates and Manhattan distance scaled to synthetic
    kilometres; constant 24 km/h travel-time estimate.
-   Planner checks capacity, departure-time spread, pickup-wait, and
    passenger-detour constraints.
-   Baseline creates one direct vehicle trip per request and shares the
    request set, capacity parameter, and synthetic distance function.
-   The comparison does not model a finite shared fleet, driver shifts,
    or schedule conflicts. Baseline wait and detour are zero by
    construction.
-   Metrics include route distance/count, served/unserved requests,
    passenger-weighted waiting, passenger-weighted average detour, and
    distance-weighted occupancy.
-   Metrics validate accounting and route data consistency but do not
    independently recompute every feasibility constraint from arbitrary
    external route data.
-   Synthetic results must not be presented as proven real-world
    distance, cost, emissions, or service improvements.

### Missing capabilities

The audit found no authentication, role-specific workflows, persistent
database, durable ride requests, managed fleet inventory, route
approval, driver assignment, trip-status workflow, or shared multi-user
operational state.

## 3. Architecture recommendation

Start with a **modular Streamlit application and SQLite** for the local
prototype. Preserve the existing routing module and separate
domain/service logic from UI code. This keeps the first version
manageable while allowing a future API and independent frontends.

Possible structure (adapt to the existing repository; do not create all
files at once):

``` text
moveai_mvp/
├── app.py
├── pages/
│   ├── passenger.py
│   ├── operator.py
│   └── driver.py
├── routing.py
├── services/
├── repositories/
├── db/
│   ├── connection.py
│   ├── schema.sql
│   └── migrations/
├── tests/
├── requirements.txt
├── README.md
└── MOVEAI_DEVELOPMENT_PLAN.md
```

This is a target direction, not a mandate to restructure immediately.
SQLite suits a local demonstration; consider PostgreSQL for a hosted
multi-user deployment. Introduce FastAPI only if separate clients or
integrations justify it.

### Security direction

-   Enforce role permissions in service functions, not only by hiding UI
    controls.
-   Use an established identity provider if hosted authentication is
    needed.
-   A local demo-user selector can be used temporarily if clearly
    labelled as a demo---not secure authentication.
-   Never store plaintext passwords or commit secrets, tokens, or
    private passenger data.
-   Use synthetic records until privacy, consent, and operational
    requirements are understood.

## 4. Core data model

Start with the smallest relational schema that supports the complete
workflow:

-   **User:** id, display name, role, active status, created timestamp;
    external identity subject when using an identity provider.
-   **RideRequest:** id, passenger id, pickup, destination, requested
    time, passenger count, status, created timestamp.
-   **Vehicle:** id, identifier, seat capacity, active status.
-   **DriverAssignment:** driver id, vehicle id, route-plan id,
    assignment status.
-   **RoutePlan:** id, version, status, timestamps, planner version,
    request set and assumptions.
-   **RouteStop:** route-plan id, sequence, stop type, relevant request
    id, location, planned time.
-   **TripEvent:** route-plan/request reference, actor, event type,
    timestamp, optional note.
-   **AuditEvent:** actor, action, entity reference, timestamp, minimal
    change summary.

Use stable identifiers, database constraints, and transactions where
appropriate. Define status transitions centrally.

## 5. Main workflow

1.  Passenger submits a request; the system validates and persists it as
    `submitted`.
2.  Operator reviews submitted requests and selects eligible requests
    for planning.
3.  The routing engine proposes a draft plan; record the request set and
    assumptions.
4.  Operator reviews routes, unserved requests, constraints, and
    metrics.
5.  Operator approves the versioned plan. Reject stale plans or plans
    whose requests have changed.
6.  Operator assigns a vehicle and driver, checking capacity and
    availability.
7.  Driver views ordered stops and updates trip progress.
8.  Passenger and operator see status updates.
9.  Completion is recorded and results can be reviewed.

Suggested request states: `submitted`, `accepted_for_planning`,
`planned`, `assigned`, `in_progress`, `completed`, `cancelled`,
`rejected`. Permit only valid transitions. Replanning must not silently
overwrite approved or in-progress plans.

## 6. Phased roadmap

### Phase 0 --- Preserve and stabilize

-   Preserve a known-good snapshot before major edits.
-   Inspect Git status and diffs.
-   Resolve the untracked `README.md` and deleted `README1.md` only
    after understanding why they differ; do not discard either file
    blindly.
-   Re-run the 35 routing tests and Streamlit headless check.
-   Record baseline output for a fixed seed/scenario.
-   Keep synthetic labels and limitations visible.

**Acceptance:** tests pass, dashboard runs, worktree changes are
understood, and the scenario is reproducible.

### Phase 1 --- Persistent passenger requests

-   Add SQLite schema and a small database/repository layer.
-   Add service functions to create, list, validate, and cancel eligible
    requests.
-   Build a passenger request form and operator request list.
-   Make requests persist across app reruns and restarts.
-   Use clearly labelled demo identities if real authentication is not
    yet implemented.

**Acceptance:** requests survive restart; invalid requests are rejected;
role-aware views respect ownership; tests cover persistence, validation,
cancellation, and access boundaries.

### Phase 2 --- Route planning and approval

-   Pass selected persisted requests to the existing planner.
-   Store each plan as a versioned draft with request IDs, ordered
    stops, metrics, planner version, and assumptions.
-   Add operator review and approval.
-   Prevent approval of stale, duplicate, or infeasible plans.
-   Preserve the routing module; do not mix database writes into
    algorithm code.

**Acceptance:** saved plan matches planner output; each selected request
is accounted for once as served or unserved; approval validates
permissions, version, request state, capacity, and implemented
constraints.

### Phase 3 --- Vehicle and driver workflow

-   Add managed vehicle records and driver availability.
-   Assign approved plans to vehicles and drivers.
-   Reject capacity violations and conflicts with active assignments.
-   Build a driver view of assigned stops.
-   Add validated trip events and state transitions.

**Acceptance:** only authorized operators assign routes; drivers see
only their assignments; invalid status transitions are rejected;
progress persists and is visible to passenger/operator views.

### Phase 4 --- Reliability and evaluation

-   Improve responsive layout and error/empty states.
-   Replace deprecated Streamlit arguments after confirming
    installed-version support.
-   Pin or lock dependencies.
-   Add logging, backup/restore instructions, and clearer errors.
-   Document metric formulas and baseline caveats.
-   Add integration tests for permissions and concurrent edits.

**Acceptance:** clean setup works, no known critical
permission/state-integrity issues remain in tested flows, and metrics
are reproducible.

### Phase 5 --- Optional deployment and upgrades

Only after local workflows are stable, consider hosting, PostgreSQL,
proper identity integration, HTTPS, backups, road-network travel times,
map integration, notifications, or pilot data. Confirm source, cost,
permissions, and validation needs first.

## 7. Testing strategy

Keep the existing routing tests and add: - Unit tests for request
validation, status transitions, route invariants, and assignments. -
Repository tests for persistence, transactions, and uniqueness. -
Authorization tests for passenger ownership, operator permissions, and
driver assignment scope. - Integration tests for request → planning →
approval → assignment → completion. - Regression tests for deterministic
routing and metrics. - Manual acceptance test with two passenger demo
identities, one operator, one driver, two compatible requests, and one
infeasible request.

Do not claim tests passed unless actually run. Headless Streamlit tests
do not replace browser testing.

## 8. GitHub and lecturer readiness

Eventually include: - Project summary, screenshots/GIF of the end-to-end
workflow. - Setup instructions and tested dependency versions. -
Architecture and data-flow diagrams. - Schema and
workflow/state-transition documentation. - Tests and exact commands. -
Metric definitions, baseline method, synthetic assumptions, and
limitations. - Roadmap and known issues. - No secrets, real passenger
data, `.venv`, cache files, or machine-specific paths.

Use small milestone commits. Keep documentation useful rather than
adding files for their own sake.

## 9. Immediate Codex task: Phase 0 only

Do not build the database or new pages yet.

1.  Inspect Git status and diffs carefully.
2.  Explain the untracked `README.md` and deleted `README1.md`; preserve
    contents and do not discard changes.
3.  Re-run the routing suite and documented Streamlit headless check.
4.  Identify new failures.
5.  Make no unrelated changes.
6.  Report exact commands, results, and safest next step.

After Phase 0 is reviewed, implement Phase 1 as one small, tested slice.

## 10. Project principles

-   Preserve routing logic unless tests demonstrate a defect.
-   Separate UI, business rules, persistence, and routing.
-   Treat simulated outcomes as simulations, not real-world evidence.
-   Prefer a complete, testable workflow over disconnected screens.
-   Enforce authorization in service logic.
-   Do not add payments, live tracking, or production claims
    prematurely.
-   Update this plan when implementation status changes.
