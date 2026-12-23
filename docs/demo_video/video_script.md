# Ubiquitous MoveAI v0.2 — 5-Minute Multi-Role Demo Video Script

**Target runtime:** ~4:52 (acceptable range: 4:40–5:00)  
**Resolution & format:** `1920×1080`, `30 fps`, H.264 video + AAC stereo audio (`Ubiquitous_MoveAI_ISP624_Demo.mp4`)  
**Live deployed prototype:** https://moveaimvp.streamlit.app/  
**GitHub repository:** https://github.com/fymran/moveai_mvp  
**Data & scope status:** Every location, Manhattan coordinate distance (1.2 synthetic km/unit, 24 km/h constant speed), passenger request, and route metric shown in MoveAI is a deterministic synthetic simulation. Demo role selectors enforce service-layer permissions (`PermissionError`) for educational demonstration and are not production authentication.

---

## Timed 6-Act Storyboard & Narration

### Act 1 (0:00–0:38) — Problem Hook & Animated Township Ecosystem

- **Beat 01 (Animated Title Card):**  
  *“Assalamualaikum and hello. We are Team Ubiquitous from UiTM Shah Alam, presenting Ubiquitous MoveAI for ISP624: a multi-role decision-support prototype that coordinates shared home-to-transit shuttle rides.”*
- **Beat 02 (Animated Township Last-Mile Map & Evidence Context):**  
  *“Across Malaysian townships like the City of Elmina, rail journeys often fail before the train ride even begins. Fixed feeder buses struggle to cover dispersed housing precincts, while Khazanah Research Institute highlights how unpredictable waiting erodes commuter trust.”*
- **Beat 03 (Animated 3-Role Ecosystem Overview):**  
  *“To test whether shared feeder coordination can bridge this gap without overpromising, MoveAI connects three roles in one transparent synthetic simulation: the commuter passenger, the township dispatch operator, and the shuttle driver.”*

---

### Act 2 (0:38–1:24) — POV 1: Passenger Portal (Aisyah)

- **Beat 04 (Animated Passenger POV Handoff):**  
  *“Let us begin from the first perspective: Aisyah, a rail-bound township resident who needs a predictable morning ride from North Homes to the central Transit Station to catch her seven-fifty train.”*
- **Beat 05 (Live App — Light-Mode Passenger Portal & Feeder Zones Map):**  
  *“Inside the Light-Mode Passenger Portal, Aisyah selects her demo resident profile and views the seven residential pickup zones surrounding the Transit Station hub. The form displays her direct synthetic distance of 3.36 kilometres upfront.”*
- **Beat 06 (Live App — Booking & SQLite Persistence):**  
  *“She books a seven-thirty departure from North Homes for two passengers and submits. MoveAI validates the inputs, persists the booking in SQLite as Submitted, and allows cancellation only before a route plan is locked.”*

---

### Act 3 (1:24–2:40) — POV 2: Operator Console & Safety Guardrails (Hafiy)

- **Beat 07 (Animated Operator POV Handoff):**  
  *“Now we shift to our second perspective: Hafiy, the township dispatch operator. MoveAI keeps a human in the loop—the algorithm proposes shared routes, but the operator audits every trade-off before committing vehicles.”*
- **Beat 08 (Live App — Operator Request Queue & Morning Rush Seeding):**  
  *“In the Operator Console, Aisyah's booking appears live in the queue. To simulate a realistic morning rush—including an edge case—we load six sample morning requests plus an oversized seven-passenger group request.”*
- **Beat 09 (Live App — Capacity Guardrail & Unserved Transparency):**  
  *“Watch MoveAI's safety guardrail when Hafiy generates a six-seat draft plan: compatible neighbours are grouped onto shared corridors, while the seven-passenger outlier is never silently dropped—it is explicitly flagged as unserved for exceeding seat capacity.”*
- **Beat 10 (Live App — Corridor Map Audit & Immutable Run Approval):**  
  *“After reviewing the Apache ECharts corridor map, stop sequence, and occupancy metrics, Hafiy ticks the mandatory confirmation check and approves the immutable planning run. SQLite triggers block stale approvals if any request changed mid-review.”*
- **Beat 11 (Live App — Shuttle Fleet Inventory & Conflict-Checked Dispatch):**  
  *“Next, Hafiy checks the Shuttle Fleet Inventory and moves to Vehicle and Driver Dispatch. MoveAI filters out under-capacity or busy vans, preventing double-booking as Hafiy dispatches Route V01—carrying Aisyah and her neighbours—to Shuttle 01 and driver Encik Kamal.”*

---

### Act 4 (2:40–3:35) — POV 3: Driver Manifest & 3-Way Split-Screen Sync (Encik Kamal)

- **Beat 12 (Animated Driver POV Handoff):**  
  *“That brings us to our third perspective: Encik Kamal, the shuttle driver on the ground. Service-layer permissions ensure each driver sees only their own assigned route manifest.”*
- **Beat 13 (Live App — Driver Starts Trip & Confirms First Pickup):**  
  *“Opening the Driver Manifest, Encik Kamal views his corridor map and taps Start Shuttle Trip—immediately updating Aisyah's status to On the Way. Arriving at North Homes at seven-thirty, he logs a boarding note and confirms her pickup.”*
- **Beat 14 (Live App — Corridor Completion & Vehicle Release):**  
  *“He picks up the next shared passenger along the corridor and confirms final drop-off at the Transit Station hub. Every stop is recorded in the chronological trip event log, and Shuttle 01 is automatically released back into the available fleet.”*
- **Beat 15 (Animated 3-Way Split-Screen Synchronization Finale):**  
  *“Looking across all three perspectives side by side: Aisyah sees her completed ride, assigned van, and driver details—eliminating waiting without knowing; Hafiy holds a complete dispatch audit trail; and Encik Kamal finishes a conflict-free manifest.”*

---

### Act 5 (3:35–4:26) — Seed 42 Benchmark & Constraint Sensitivity

- **Beat 16 (Live App — Seed 42 Morning Peak KPI Strip):**  
  *“Beyond individual workflows, how does MoveAI's routing heuristic perform across a full morning peak? In the Simulation Benchmark, we run the reproducible Seed 42 scenario: 24 passenger requests, six-seat shuttles, an eight-minute departure window, ten-minute max wait, and 2.5-kilometre detour limit.”*
- **Beat 17 (Live App — Route Timeline Inspector & ECharts Corridor Map):**  
  *“Every single request is served. Using the Route Timeline Inspector and interactive corridor map, we can trace each vehicle's exact pickup ETA, passenger load, waiting time, and detour—averaging just 1.04 synthetic minutes of wait and 0.18 kilometres of detour.”*
- **Beat 18 (Live App — Fair Same-Input Baseline Scorecard):**  
  *“Compared against a fair baseline of one direct trip per request under identical distance rules, MoveAI cuts synthetic vehicle distance by 39.3 percent—from 90.48 down to 54.96 kilometres—reduces dispatched routes from 24 to 13, and doubles seat occupancy from 17.99 to 36.06 percent.”*
- **Beat 19 (Live App — Interactive Parameter Sensitivity):**  
  *“If an operator tightens service constraints—such as shrinking shuttle capacity to four seats and stricter detour bounds—the deterministic planner recalculates routes and metrics immediately, making operational trade-offs visible rather than hidden inside a black box.”*

---

### Act 6 (4:26–4:52) — Honest Scope Guardrails & Township Pilot Roadmap

- **Beat 20 (Live App — Methodology & Honest Limitations Tab):**  
  *“Equally important is what MoveAI does not claim. Coordinates use a synthetic Manhattan grid proxy at a constant 24 kilometres per hour, and our greedy heuristic is explainable rather than globally optimal. Simulated distance savings do not prove real carbon or cost reductions without field data.”*
- **Beat 21 (Animated 3-Stage Pilot Roadmap & Closing Links Card):**  
  *“Backed by 61 automated unit and UI tests, our next step is validating constraints with township operators and residents using real road-network travel times. Explore our live prototype at moveaimvp.streamlit.app and our source repository on GitHub. Thank you.”*
