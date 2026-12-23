# Verified Results Captured for MoveAI v0.2 Demo Video

Recorded directly from the running MoveAI v0.2 codebase using identical synthetic request sets and distance assumptions (`Manhattan grid × 1.2 synthetic km/unit`, `24 km/h` constant travel speed) for both the individual-trip baseline and MoveAI's deterministic greedy heuristic (`greedy-v1`).

## Scenario Record

| Field | Verified Value |
|---|---|
| Capture date and local time | 23 December 2026 (UTC+8) |
| App version / Git commit | `v0.2.0` / commit `78efa5e` |
| Live deployed URL | https://moveaimvp.streamlit.app/ |
| Automated test suite status | **61 / 61 tests passed** (`unittest discover -v` + Streamlit `AppTest`) |
| Request count | `24` |
| Capacity (passengers per vehicle) | `6` |
| Departure compatibility window (min) | `8` |
| Maximum pickup wait (min) | `10` |
| Maximum passenger detour (synthetic km) | `2.5` |
| Random seed | `42` |

## Verified Seed 42 Comparison Scorecard

| Metric | Individual-trip baseline | MoveAI heuristic (`greedy-v1`) | Delta |
|---|---:|---:|---:|
| Total vehicle distance (synthetic km) | `90.48` | `54.96` | **−39.26% (−35.52 km)** |
| Routes / vehicles used | `24` | `13` | **−45.83% (−11 routes)** |
| Requests served | `24` | `24` | `100% served` |
| Requests unserved | `0` | `0` | `0 unserved` |
| Total passenger waiting (synthetic passenger-minutes) | `0.00` | `27.10` | `+27.10 pax-min` |
| Average passenger waiting (synthetic min per served passenger) | `0.00` | `1.04` | `Within 10.0 min limit` |
| Average passenger detour (synthetic km per served passenger) | `0.00` | `0.18` | `Within 2.5 km limit` |
| Distance-weighted occupancy (`passenger-km / seat-km`) | `17.99%` | `36.06%` | **+18.07 pp (2.00×)** |

## Sample Route Evidence (Seed 42 — First 5 Dispatched Corridors)

- **`V01`** (1 / 6 pax, `2.04 synthetic km`): `Central Residences → Transit Station`
- **`V02`** (4 / 6 pax, `3.36 synthetic km`): `North Homes → North Homes → North Homes → Transit Station`
- **`V03`** (3 / 6 pax, `6.60 synthetic km`): `Park Residences → East Homes → East Homes → Transit Station`
- **`V04`** (3 / 6 pax, `5.52 synthetic km`): `Lake Residences → Lake Residences → West Homes → Transit Station`
- **`V05`** (2 / 6 pax, `3.12 synthetic km`): `South Homes → South Homes → Transit Station`

## Multi-Role Guardrail Evidence Shown in Demo

1. **Over-capacity outlier transparency:** Submitting a `7`-passenger request into a `6`-seat planning draft records `1` unserved request with explicit reason `request exceeds vehicle capacity` rather than silently omitting it.
2. **Immutable draft integrity:** SQLite triggers on `planning_runs` and `planning_run_requests` prevent post-creation tampering and block approval if any selected request changed or was cancelled mid-review.
3. **Fleet & driver conflict protection:** `DispatchService.assign_route` rejects under-capacity vehicles and blocks double-booking any shuttle or driver with an active (`assigned` or `in_progress`) trip until final `Transit Station` drop-off releases the resource.
