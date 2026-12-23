# ISP624 Group Project Portfolio — Ubiquitous MoveAI

**Course:** ISP624 | Special Topic in Artificial Intelligence  
**Project Title:** Ubiquitous MoveAI — Coordinating Shared Home-to-Transit Shuttles Under Explicit Service Constraints  
**Origin Theme:** Sime Darby Property University Hackathon 2026 (Theme: Planet · Green Transport)  
**Institution:** Universiti Teknologi MARA (UiTM) Shah Alam  
**Team Name:** Ubiquitous  

| Team Member | Role | Email |
|---|---|---|
| **Muhammad Hafiy Imran bin Khumaidi** | Team Leader | Hafymran+simedarby@gmail.com |
| **Muhammad Mustaqim bin Zainurin** | Member | mstqmzrin@gmail.com |
| **Naim Muhaimin bin Rosham Kadiman** | Member | naimuhaiminn@gmail.com |
| **Muhammad Zafri bin Mohd Huzairi** | Member | zafrihuzairi@gmail.com |

**Clickable Digital Artefacts:**
- **GitHub Source & Test Suite (61 automated tests):** https://github.com/fymran/moveai_mvp
- **Live Interactive Multi-Role Prototype (Streamlit Cloud):** https://moveai-mvp.streamlit.app *(deploy directly from `fymran/moveai_mvp` → `app.py`)*

---

## 01. Executive Summary

### Problem Context & User Group
Malaysia's urban rail investments (MRT, LRT, KTM) frequently underperform on ridership because **the commuter journey fails before the train ride begins**. In fast-growing suburban townships (such as the City of Elmina and neighbouring Klang Valley corridors), dispersed low-density residential zones make fixed-route feeder buses infrequent and circuitous, while uncoordinated individual drop-offs or private car trips create peak-hour station congestion. MoveAI addresses two interdependent user groups:
1. **Primary Operator / Dispatcher:** Township management or shuttle coordinators who need feasible route assignments, capacity enforcement, and an auditable baseline before committing vehicles.
2. **End Beneficiary / Commuter Resident:** Rail-bound residents commuting from residential precincts to a common transit station who need predictable pickup windows and bounded detours.

### Design Rationale Snapshot
> **Design Rationale Snapshot:** Rather than framing last-mile mobility as a generic booking app or an opaque "AI traffic cure-all," MoveAI reframes township feeder transit as a **transparent, human-in-the-loop coordination problem**. Commuters abandon shared shuttles when waiting times and detours feel unbounded, while operators reject automated dispatch tools when capacity violations or unserved requests are hidden. MoveAI bridges both needs through a modular four-workspace web system (*Simulation Benchmark, Passenger Portal, Operator Console, and Driver Manifest*) powered by a deterministic greedy route-grouping heuristic (`greedy-v1`) that enforces vehicle seat capacity, departure-window compatibility, maximum pickup wait, and maximum passenger detour—benchmarking every proposed plan against a fair, same-input individual-trip baseline.

### Proposed Intervention
- **Multi-Role Operational System:** Persistent SQLite-backed workflow connecting resident ride requests (`submitted`), immutable versioned operator route planning and approval (`planned`), capacity- and conflict-checked vehicle/driver assignment (`assigned`), and sequential driver stop execution (`in_progress` → `completed`).
- **Interactive Decision-Support Benchmark:** Live Apache ECharts shuttle corridor map, stop-by-stop timeline inspector, and auditable baseline scorecard (in the reproducible Seed 42 morning peak benchmark of 24 requests with 6-seat shuttles, MoveAI consolidates **24 individual trips into 13 shared routes**, reducing synthetic vehicle distance from **90.48 km to 54.96 km [-39.3%]** and doubling seat occupancy from **17.99% to 36.06%** while keeping average wait at **1.04 min** and average detour at **0.18 km**).

---

## 02. Empathy — User Understanding

### Grounded Evidence Trail (Secondary Research & Commuter Observation)
In accordance with our project's evidence-integrity rules, user understanding is anchored in documented Malaysian public transport research, township media reports, and university commuter observations rather than fabricated interviews:

| Pain Point Cluster | Evidence Trail (Source) | Actionable Design Insight |
|---|---|---|
| **1. First/Last-Mile Station Access Gap** | *theSun (1 Oct 2026)*: "Want Malaysians out of cars? Fix public transport's last-mile problem"; *Free Malaysia Today (5 May 2026)*: "Malaysia needs a public transport reset." | Rail stations cannot shift mode share if residents living 2–5 km away lack a convenient feeder link from their housing precinct. |
| **2. "Waiting Without Knowing" & Trust Erosion** | *Khazanah Research Institute (30 Dec 2025)*: "Waiting Without Knowing: How Information Gaps Undermine Trust in Public Transport." | Unpredictable arrival windows hurt commuter trust more than moderate in-vehicle travel time; passengers need explicit pickup ETAs and status visibility. |
| **3. Suburban Township Peak Congestion Signals** | *MalaysiaGazette (26 Apr 2025)* & *FocusMalaysia (30 Apr 2025)*: Opinion & resident coverage on City of Elmina spillover traffic woes. | Growing townships experience concentrated morning bottlenecks when every household defaults to single-occupancy car trips. |
| **4. Operator Dispatch Trade-Off Blindness** | *Sime Darby Property Hackathon Green Transport Briefing & Dispatch Workflow Audit (Oct 2026).* | Operators face fixed fleet sizes; grouping everyone into one van causes unacceptable detours, while individual trips waste seat capacity. |

### Annotated User Personas

#### Persona A: Aisyah (24, Rail-Bound Township Resident — End Beneficiary)
- **Context:** Young executive living in a residential precinct (*North Homes / Lake Residences*) ~3.6 km from the nearest MRT/KTM station; does not want to fight station parking every morning at 07:30.
- **Goals:** Catch the 07:50 train reliably; know exact shuttle pickup window and driver status; avoid circuitous 25-minute residential detours.
- **Frustrations:** Fixed feeder buses run at wide headways and skip inner precincts; e-hailing surge fares during morning rain are expensive; zero visibility once a booking is placed.

#### Persona B: Encik Hafiz (38, Township Mobility Coordinator — Primary Buyer/Operator)
- **Context:** Oversees a small fleet of 6- to 12-seat township vans serving morning and evening station transfers.
- **Goals:** Maximize passengers carried per shuttle kilometre without breaching wait/detour limits; prevent double-booking vans or drivers; maintain an auditable log of served vs. unserved requests.
- **Frustrations:** Manual WhatsApp/spreadsheet grouping breaks down above 10+ simultaneous requests; commercial "black-box AI" pitches claim carbon savings without showing baseline assumptions or edge-case failures.

### User Journey Map (Before Redesign — Morning Commute 07:15–08:00)

```mermaid
flowchart LR
    S1["1. Pre-Departure (07:15)\nChecks feeder schedule;\nno live ETA or seat confirmation\nMood: Anxious"] --> S2["2. Curbside Wait (07:25)\nWaits without knowing if\nshuttle is full or delayed\nMood: Frustrated"]
    S2 --> S3["3. Ad-Hoc Boarding / Detour (07:40)\nUnplanned loop across distant\nprecincts adds unexpected delay\nMood: Stressed"]
    S3 --> S4["4. Station Arrival (07:55)\nMisses target train connection;\narrives late to work\nMood: Defeated"]
    S4 --> S5["5. Mode Abandonment (Next Day)\nReverts to private car or\nsolo drop-off to station\nMood: Disengaged"]
```

### Critical Reflection Box — Empathy Phase
> **What surprised us most about users' behaviour and why it mattered:**  
> Initially, we assumed commuters avoid feeder shuttles simply because Malaysians prefer private cars. Reviewing Khazanah Research Institute's *"Waiting Without Knowing"* analysis alongside township commuter complaints revealed a deeper behavioural truth: **commuters can tolerate a short, bounded shared detour (1–2 minutes), but they cannot tolerate unbounded uncertainty** when a missed train cascades into a 20-minute penalty. Simultaneously, we realized the **daily rider and the system buyer are different actors**—designing a sleek passenger app without giving the township operator constraint controls, fleet conflict checks, and baseline proof means the service never gets piloted in the first place.

---

## 03. Define — Problem Framing

### Structured Synthesis (AEIOU & Jobs-to-be-Done)

- **AEIOU Framework Synthesis:**
  - **Activities:** Submitting morning departure times, batching nearby pickups, reviewing unserved outliers, dispatching shuttles, confirming sequential pickups.
  - **Environments:** Dispersed township precincts converging onto a single high-capacity rail station hub during a compressed 35-minute morning peak (07:30–08:05).
  - **Interactions:** Resident ↔ Passenger Portal (request & live ETA); Operator ↔ Planning Engine (human-in-the-loop review & approval); Operator ↔ Driver (conflict-free manifest dispatch).
  - **Objects:** Ride request ledger, 6–12 seat shuttle vans, constraint sliders (time window, wait ceiling, detour ceiling), stop checklist.
  - **Users:** Commuter residents, township dispatch operators, and shuttle drivers.

- **Jobs-to-be-Done (JTBD):**
  - *Passenger JTBD:* "When I travel from my township home to the transit station during morning peak, I want a guaranteed seat with a bounded wait and detour, so I can board my train on schedule without driving."
  - *Operator JTBD:* "When multiple residents request station transfers within overlapping windows, I want to generate constraint-checked shared routes and verify utilization gains against a fair baseline before dispatching drivers."

### Problem Evolution & Decision Justification Table

| Rejected Problem Framing | Why It Was Rejected | Final Defensible Framing |
|---|---|---|
| **Framing 1:** *"How might we use AI to eliminate traffic congestion and carbon emissions in Elmina?"* | Overpromises beyond system boundaries. Shuttle software cannot prove township-wide congestion or CO₂ reductions without verified mode-shift, road-network distances, and lifecycle fleet data. | **Final Point-of-View (POV):** Township shuttle operators and rail-bound residents need a transparent, constraint-aware coordination system for home-to-station trips because fixed loops under-serve dispersed precincts while individual trips waste fleet capacity and obscure wait/detour trade-offs. |
| **Framing 2:** *"How might we replace township shuttle dispatchers with a fully autonomous AI router?"* | Removes human accountability. Real operations involve oversized group requests, maintenance downtime, and partial plans that require explicit operator review before dispatch. | **Final How Might We (HMW):** *"How might a township coordinate compatible home-to-transit shuttle requests into shared routes—and execute them across passengers, operators, and drivers—without creating unacceptable waits, detours, or capacity violations?"* |
| **Framing 3:** *"How might we build a simple digital seat-reservation form for residents?"* | Solves record-keeping only, not coordination. Individual bookings without spatial-temporal grouping fail to improve vehicle occupancy or route efficiency. | Balances resident predictability (hard wait & detour limits), operator control (immutable draft approval & baseline audit), and fleet reality (seat capacity & driver availability). |

### Explicit Assumptions & Operational Risks
1. **Demand Density Assumption:** Shared grouping yields meaningful consolidation only when requests cluster spatially and temporally (e.g., morning commuter peak toward a shared rail hub).
2. **Distance & Speed Proxy Risk:** Using a Manhattan coordinate proxy (1.2 km/unit, 24 km/h) simplifies prototyping but ignores one-way gates, cul-de-sacs, and traffic lights; real road networks could invalidate tight wait limits if not recalibrated.
3. **Fixed-Cost Reality:** Reducing vehicle-kilometres by ~39% in simulation does not automatically reduce operator budgets by 39%, because vehicle leases and driver shift wages are largely fixed costs.

---

## 04. Ideate — Solution Exploration

### Divergent-to-Convergent Ideation Evolution
1. **Phase 1 — Divergent Exploration:** Generated five distinct intervention pathways across infrastructure, peer-to-peer, booking, black-box ML, and constraint-based decision support.
2. **Phase 2 — Constraint Filtering:** Evaluated each pathway against township public-transport realities (dispersed precincts, small 6–12 seat fleets, need for transparent rules, and 14-week academic build scope).
3. **Phase 3 — Convergent Selection:** Selected **Concept 5 (MoveAI Constraint-Aware Multi-Role Shared Shuttle System)** because it pairs explainable route optimization with a complete operational workflow.

### Concept Comparison & Consensus Priority Matrix

Criteria are scored 1 (Low) to 5 (High), weighted by user pain points and real-world system constraints:

| Candidate Concept | Dispersed Demand Fit (25%) | Wait & Detour Predictability (25%) | Operator Auditability & Control (20%) | Build & Pilot Feasibility (15%) | Utilisation & Green Potential (15%) | Weighted Score | Consensus Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| **1. High-frequency fixed-route feeder bus** | 2 | 4 | 4 | 2 | 3 | **2.95** | Rejected — Empty seats in low-density cul-de-sacs; high fleet cost. |
| **2. Peer-to-peer resident carpool board** | 3 | 2 | 1 | 4 | 4 | **2.65** | Rejected — Unreliable matching, safety/trust friction, no guaranteed ride. |
| **3. Solo on-demand e-hailing subsidy app** | 5 | 5 | 2 | 3 | 1 | **3.50** | Rejected — Zero ride-sharing consolidation; worsens station drop-off queues. |
| **4. Black-box deep-learning auto-dispatcher** | 4 | 3 | 1 | 1 | 4 | **2.70** | Rejected — Requires historical trip data that does not exist yet; opaque failures. |
| **5. MoveAI: Constraint-aware shared-route planner + multi-role dispatch** | **4** | **5** | **5** | **5** | **4** | **4.60** | **Selected — Enforces explicit wait/detour/capacity rules with human-in-the-loop dispatch.** |

---

## 05. Prototype — Multi-Role Working Digital System

### Prototype Evolution (From Hackathon Simulator to Operational System)
- **Iteration 1 (Hackathon MVP — Oct 2026):** Single-view synthetic routing simulator (`routing.py` + basic Streamlit table) testing deterministic greedy grouping against a 1-vehicle-per-request baseline.
- **Iteration 2 (ISP624 Full Multi-Role Prototype — Dec 2026):** Upgraded into a persistent four-workspace web application backed by SQLite transactions, immutable planning triggers, role-enforced service boundaries, Apache ECharts interactive network maps, and **61 passing automated tests**:
  1. **Simulation Benchmark:** Interactive demand & constraint laboratory with KPI cards, ECharts shuttle corridor map, route timeline inspector, and baseline comparison charts.
  2. **Passenger Portal:** Resident ride-request booking, cancellation of `submitted` trips, and live shuttle tracking (assigned vehicle, driver name, scheduled pickup ETA, boarding status).
  3. **Operator Console:** Live request queue, one-click sample morning commute seeder, versioned draft plan generator, served/unserved audit, explicit run approval, managed shuttle fleet inventory, and conflict-checked vehicle/driver dispatch.
  4. **Driver Manifest:** Role-scoped driver view displaying assigned stops in sequence, progress indicator, `Start shuttle trip` trigger, stop-by-stop pickup confirmation with driver notes, and chronological audit log.

### Clickable Prototype & Repository Links
- **Live Prototype App:** https://moveai-mvp.streamlit.app
- **GitHub Repository:** https://github.com/fymran/moveai_mvp

### Task-Based User Walkthroughs

1. **Commuter Resident Flow (`Passenger portal`):**  
   *"A commuter living in North Homes trying to catch an 07:50 train selects their resident profile, chooses `North Homes → Transit Station` for `07:30` (2 passengers), and submits the request. As the operator approves and dispatches a shuttle, the commuter's request badge updates automatically from `Submitted` → `Planned` → `Shuttle assigned` (displaying `SHUTTLE-01 · Elmina Green Van 01`, driver `Encik Kamal`, and scheduled pickup `07:30`) → `On the way` → `Completed`."*
2. **Township Dispatcher Flow (`Operator console`):**  
   *"An operator reviewing six morning requests selects eligible `submitted` trips, sets capacity to 6 seats, max wait to 10 minutes, and max detour to 3.0 km, and generates an immutable draft plan. After inspecting the ECharts corridor map and verifying zero unserved requests, the operator checks the mandatory review confirmation, approves the run, and assigns available capacity-verified shuttles and conflict-free drivers to each generated route."*
3. **Shuttle Driver Flow (`Driver manifest`):**  
   *"A shuttle driver opening their manifest sees only their assigned corridor (`V01`), taps `Start shuttle trip` (notifying passengers immediately), follows the ordered stop checklist (`Stop 1: North Homes → Stop 2: Central Residences → Stop 3: Transit Station`), logs boarding notes at each stop, and completes final hub arrival—automatically releasing the vehicle and driver back to the available pool."*

### Scope & Honest Limitations — What the Prototype Does NOT Solve (Yet)
- **No real road-network GIS or live traffic:** Uses an illustrative 8-node coordinate grid with Manhattan distances (× 1.2 synthetic km) and constant 24 km/h travel speed.
- **Not globally optimal:** Greedy departure-ordered insertion (`greedy-v1`) is fast and explainable, not a full Mixed-Integer Linear Program (MILP) solver.
- **Demo profile selectors instead of production auth:** Role permissions are enforced in Python service classes (`PermissionError`), while UI dropdowns allow evaluators to switch roles seamlessly during live demos.
- **Single-direction hub focus:** Currently models home-to-station feeder trips (`destination = 'Transit Station'`); reverse evening station-to-home wave batching is queued for pilot expansion.

---

## 06. Test — Feedback, Critique & Iteration

### Two Rounds of Testing & Evaluation
1. **Round 1 — Architectural & Hackathon Evidence Audit (Oct 2026):** Critical review of early simulation prototype against operational realism, metric fairness, and green-washing risks.
2. **Round 2 — Multi-Role Walkthrough & Automated Verification (Dec 2026):** End-to-end task testing across two resident profiles, one operator, and two drivers (including edge cases: oversized 7-passenger group on a 6-seat van, mid-draft passenger cancellation, and vehicle/driver double-booking attempts), backed by **61 unit, database-trigger, and headless Streamlit `AppTest` UI tests**.

### Test Capture Grid (`+` / `-` / `?` / `!`)

| `+ What worked...` | `- What could be improved...` |
|---|---|
| • **Fair baseline credibility:** Comparing against identical requests and distance rules made the -39.3% synthetic km reduction (Seed 42: 90.48 km → 54.96 km) transparent and auditable.<br>• **Visual corridor clarity:** Interactive ECharts route polylines + stop timeline inspector made grouping logic immediately understandable.<br>• **Transactional safety:** SQLite triggers prevented stale drafts from being approved if a passenger cancelled mid-review. | • **Empty-state friction:** Evaluators opening a blank database needed several manual bookings before seeing multi-stop grouping.<br>• **Passenger visibility gap (v0.1):** Early persistence stored requests (`submitted`/`planned`) without telling the resident *which* shuttle or driver was coming.<br>• **Abstract coordinates:** Grid X/Y axes require brief explanation compared to a familiar street basemap. |
| **`? Questions raised during testing...`** | **`! New ideas sparked...`** |
| • What happens when a family of 7 requests a 6-seat van? *(Verified: explicitly flagged in `unserved` with reason `request exceeds vehicle capacity` rather than silently dropped.)*<br>• Can an operator accidentally assign two active routes to the same driver or van? *(Verified: blocked by conflict validation.)* | • Add a **one-click "Load 6 sample morning requests"** button in the Operator Console for instant live demonstrations.<br>• Swap Manhattan distance with an OpenStreetMap / OSRM travel-time matrix for a City of Elmina pilot.<br>• Add train-departure-anchored arrival deadlines ("Arrive at MRT by 07:45"). |

### Feedback-to-Action Iteration Table

| Feedback / Finding | Critical Interpretation | Concrete Design & Code Change Implemented |
|---|---|---|
| **1. "Your v0.1 prototype is only a simulation calculator—where do real passengers book and drivers execute?"** | A decision-support algorithm alone does not prove operational workflow viability across stakeholders. | Built SQLite persistence (`request_*`, `planning_*`, `dispatch_*`) and 4 role workspaces (`Simulation`, `Passenger`, `Operator`, `Driver`) with full lifecycle state transitions. |
| **2. "What if a passenger cancels their ride while the operator is still reviewing a draft route plan?"** | Approving a stale plan would dispatch a shuttle to an invalid pickup and corrupt request accounting. | Added immutable request snapshots and SQLite triggers in `planning_repository.py` that atomically reject approval if any selected request changed status. |
| **3. "Claiming carbon savings from synthetic grid distances looks like greenwashing."** | Environmental benefits depend on real road-km, fleet fuel type, and verified mode shift—not simulation math alone. | Removed unverified CO₂ claims; prominently labelled distances as *synthetic km*, enforced identical baseline assumptions, and defined 4 strict pilot evidence gates. |
| **4. "Passengers see 'planned' status, but still face 'waiting without knowing' once a van is dispatched."** | Directly echoed KRI's research: status labels without vehicle, driver, and pickup ETA fail to build commuter trust. | Linked `assignment_stops` back to the Passenger Portal so residents see assigned shuttle ID, vehicle name, driver name, scheduled pickup time, and `Boarded` confirmation. |
| **5. "Testing multi-route grouping from scratch takes too many manual form submissions during a 5-minute demo."** | High demo setup friction distracts evaluators from inspecting route optimization and dispatch trade-offs. | Added a role-checked **"Load 6 sample morning requests"** seeder in `Operator console` alongside full manual form entry. |

### Critical Reflection — Hardest Feedback to Accept
> **Which feedback was hardest to accept and why?**  
> The hardest critique to accept was that **our ~39% reduction in simulated vehicle distance could NOT be presented as a proven 39% cost or carbon reduction**—and that our deterministic greedy planner shouldn't be marketed as "predictive AI." In hackathons, there is strong pressure to showcase bold environmental numbers and buzzwords. Accepting this critique forced us to strip out inflated impact claims, expose unserved requests openly when constraints are tight, and acknowledge fixed driver/vehicle costs. Paradoxically, embracing that restraint became MoveAI's strongest differentiator: every single metric on screen is now hand-verifiable, reproducible by seed, and trustworthy to an actual transport operator.

---

## 07. AI & Digital Considerations

### Role of AI & Algorithmic Intelligence (Existing vs. Proposed)
- **Existing Intelligence in MoveAI v0.2 (Explainable Heuristic Optimization):**  
  MoveAI deliberately uses a **deterministic constraint-aware greedy routing heuristic (`greedy-v1`)** coupled with **human-in-the-loop operator approval**, rather than generative AI or an untrained neural network. In safety- and capacity-critical transport dispatch, explainability, deterministic reproducibility, and hard constraint enforcement (zero over-capacity vans, bounded waits, bounded detours, 100% request accounting) matter far more than black-box complexity.
- **Proposed Future AI Enhancements (Once Pilot Data Exists):**
  1. **Spatio-Temporal Demand Forecasting:** Supervised ML (e.g., gradient-boosted trees over historical bookings, weather/rain feeds, and rail timetables) to predict 07:00–09:00 surge precincts 30 minutes ahead and pre-position idle shuttles.
  2. **Learned Travel- & Dwell-Time Estimation:** Calibrating pickup dwell times and corridor speeds from historical GPS trip events rather than a constant 24 km/h assumption.
  3. **Metaheuristic / Solver Hybridization:** Upgrading `greedy-v1` to warm-start a Guided Local Search / OR-Tools VRPTW solver for fleets scaling beyond 50+ concurrent requests.

### System Architecture Sketch

```mermaid
flowchart TB
    subgraph UI["Streamlit 1.69 Multi-Role Web Interface (app.py + ui_charts.py)"]
        W1["Simulation Benchmark\n(What-if sliders & ECharts)"]
        W2["Passenger Portal\n(Booking & live shuttle ETA)"]
        W3["Operator Console\n(Draft review, approval & dispatch)"]
        W4["Driver Manifest\n(Ordered stops & trip events)"]
    end

    subgraph SVC["Domain & Authorization Service Layer"]
        RS["RideRequestService\n(Input validation & ownership)"]
        PS["PlanningService\n(Snapshot verification & metrics)"]
        DS["DispatchService\n(Role checks, capacity & conflict guards)"]
    end

    subgraph CORE["Routing Engine & Transactional Storage"]
        ALG["routing.py\nDeterministic Greedy Heuristic (greedy-v1)\n+ Fair Individual-Trip Baseline"]
        DB[("SQLite (moveai.db)\nride_requests · planning_runs\nvehicles · route_assignments\nassignment_stops · trip_events")]
    end

    W1 --> ALG
    W2 --> RS
    W2 --> DS
    W3 --> PS
    W3 --> DS
    W4 --> DS
    PS --> ALG
    PS --> RS
    RS --> DB
    PS --> DB
    DS --> DB
```

### Data, Ethical & Accessibility Considerations

| Dimension | Assessment & Design Safeguards |
|---|---|
| **What data is needed?** | **Minimum viable operational data:** Pickup cluster/zone node (not exact house number), desired departure minute, passenger count, shuttle seat capacities, driver shift availability, and a zone-to-station travel-time matrix. |
| **Privacy & Data Minimization** | Precinct/cluster pickup points protect home-address privacy; prototype operates strictly on synthetic identities with zero PII stored or transmitted. Immutable `trip_events` provide operational accountability. |
| **Who benefits?** | • **Non-driving commuters, students, and one-car households** gaining reliable rail access.<br>• **Township operators** achieving higher seat utilization (`17.99% → 36.06%` in Seed 42 benchmark) with transparent service metrics. |
| **Who might be excluded & how to mitigate?** | • **Older adults / non-smartphone users:** Mitigate via guardhouse/community-kiosk assisted booking or simple WhatsApp/SMS intake feeding `RideRequestService`.<br>• **Passengers with wheelchairs / mobility aids:** Mitigate by adding wheelchair-bay attributes to `vehicles` and matching accessible vans first.<br>• **Outlier / low-density residents:** Greedy grouping can leave isolated or oversized requests unserved under strict detour limits; MoveAI surfaces every unserved request explicitly so operators can dispatch a fallback trip rather than silently ignoring them. |
