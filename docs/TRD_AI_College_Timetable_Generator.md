# Technical Requirements Document (TRD)
## Automatic College Timetable Generation System Using AI

**Version:** 1.0
**Author:** Sanjay
**Last Updated:** August 2026
**Companion to:** PRD_AI_College_Timetable_Generator.md
**Target Build Platform:** Antigravity

---

## 1. Purpose
This document translates the PRD into concrete technical specs: system architecture, data models, API contracts, the CP-SAT solver design, and infra/deployment details needed to actually build the system.

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Frontend (React/Next.js)               │
│  Admin Dashboard | Faculty View | Dept View | Conflict Panel  │
└───────────────────────────┬─────────────────────────────────┘
                             │ REST/JSON
┌───────────────────────────▼─────────────────────────────────┐
│                    Backend API (FastAPI)                      │
│  Auth Service | Data Service | Scheduler Service |            │
│  Export Service | Explainability Service                      │
└─────┬──────────────┬───────────────┬──────────────┬──────────┘
      │              │               │              │
┌─────▼─────┐  ┌─────▼──────┐  ┌──────▼───────┐  ┌────▼─────────┐
│ PostgreSQL │  │ OR-Tools    │  │ Gemini API    │  │ ReportLab/   │
│ (data)     │  │ CP-SAT      │  │ (free tier,   │  │ openpyxl     │
│            │  │ solver      │  │ explains logic)│ │ (export)     │
└────────────┘  └─────────────┘  └────────────────┘  └──────────────┘
```

**Deployment (free-tier stack):** Frontend on Vercel or Netlify (free tier), Backend (FastAPI) on Render or Railway (free tier), Database on Render/Railway free PostgreSQL or Supabase free tier. Chosen to keep hosting cost at $0 for a student/hackathon-scale deployment; can be migrated to Google Cloud Run later if the project moves beyond free-tier limits.

---

## 3. Data Model (Core Entities)

### 3.1 `Department`
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| name | string | |
| code | string | unique |

### 3.2 `Faculty`
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| name | string | |
| department_id | FK | |
| expertise_subjects | array[FK Subject] | |
| max_hours_per_week | int | default 18 |
| max_hours_per_day | int | default 4 |
| unavailable_slots | array[SlotRef] | leave/personal blocks |
| preferred_slots | array[SlotRef] | optional, soft constraint |

### 3.3 `Subject`
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| name | string | |
| code | string | |
| department_id | FK | |
| credit_hours | int | |
| sessions_per_week | int | derived from credit hours |
| type | enum | THEORY / LAB |
| requires_room_type | enum | LECTURE_HALL / LAB |

### 3.4 `Room`
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| name | string | |
| type | enum | LECTURE_HALL / LAB |
| capacity | int | |
| equipment_tags | array[string] | e.g. ["projector","GPU"] |

### 3.5 `StudentGroup` (Section/Batch)
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| name | string | e.g. "CSE-3A" |
| department_id | FK | |
| size | int | |
| subjects | array[FK Subject] | curriculum for this group |

### 3.5a `StudentNotificationPreference`
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| student_id | FK | |
| student_group_id | FK | |
| notify_on_publish | boolean | default false (opt-in) |
| notify_channel | enum | IN_APP / EMAIL / BOTH |

### 3.6 `TimeSlot`
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| day | enum | MON–SAT |
| period_index | int | 1–8 |
| start_time | time | |
| end_time | time | |

### 3.7 `TimetableEntry` (solver output)
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| timetable_version_id | FK | |
| subject_id | FK | |
| faculty_id | FK | |
| room_id | FK | |
| student_group_id | FK | |
| slot_id | FK | |

### 3.8 `TimetableVersion`
| Field | Type | Notes |
|---|---|---|
| id | UUID | PK |
| status | enum | DRAFT / PUBLISHED / ARCHIVED |
| generated_at | timestamp | |
| generation_time_ms | int | |
| solver_status | enum | OPTIMAL / FEASIBLE / INFEASIBLE |

---

## 4. CP-SAT Solver Design

### 4.1 Decision Variables
For every (subject_session, student_group, faculty, room, slot) combination, define a boolean variable:

```python
x[s, g, f, r, t] = model.NewBoolVar(f'x_{s}_{g}_{f}_{r}_{t}')
```
Where `s`=subject session instance, `g`=student group, `f`=faculty, `r`=room, `t`=timeslot.

### 4.2 Hard Constraints (must hold)
1. **Session coverage:** each required subject session for a group is scheduled exactly once.
2. **No faculty clash:** for a given faculty and timeslot, at most one assignment.
3. **No room clash:** for a given room and timeslot, at most one assignment.
4. **No student group clash:** for a given group and timeslot, at most one assignment.
5. **Faculty-subject eligibility:** `x[s,g,f,r,t] = 0` unless `f` is in `subject.eligible_faculty`.
6. **Room-type match:** lab sessions only assigned to LAB rooms; capacity(room) ≥ size(group).
7. **Faculty availability:** `x = 0` for any slot in faculty's `unavailable_slots`.
8. **Daily/weekly load caps:** sum of assigned hours per faculty per day/week ≤ max.

### 4.3 Soft Constraints (optimization objective, weighted sum)
```
minimize:
    w1 * faculty_workload_variance
  + w2 * schedule_gap_penalty (student + faculty idle gaps)
  + w3 * back_to_back_lab_penalty
  + w4 * preferred_slot_violation_penalty
```
Weights (`w1..w4`) configurable via admin settings; default weighting to be tuned during M3 testing.

### 4.4 Solver Execution Strategy
- Use `CpSolver` with `parameters.max_time_in_seconds` capped (target: 120s for full generation).
- Use `SearchForAllSolutions` only in testing/small datasets; production uses single optimal/feasible solve.
- On `INFEASIBLE`: run constraint-relaxation pass — iteratively relax soft constraints and re-solve, log which hard constraints caused infeasibility via `AddAssumptions` + `SufficientAssumptionsForInfeasibility` for diagnostic reporting.

### 4.5 Partial Regeneration (for FR-15)
- On single-entity change (e.g., faculty leave for one day), only re-solve variables touching the affected faculty/room/slot subset — pin all other `TimetableEntry` values as fixed constraints (`model.Add(x == 1)` for unaffected entries) before re-solving.
- Target: re-solve subset in < 15 seconds.
- On publish of any new `TimetableVersion`, the system checks affected `StudentGroup`s and fires notifications to students with `notify_on_publish = true` for those groups (see Data Model §3.5a).

---

## 5. Explainability Service

### 5.1 Approach
Do **not** let the LLM freely generate explanations. Pipeline:
1. Solver produces trace metadata: which constraints were binding/active for a given entry (which faculty were excluded and why, which relaxations occurred).
2. Backend structures this into a JSON "constraint trace" object.
3. Gemini API (free tier) is prompted with **only** this structured trace (not raw solver internals) and asked to produce a plain-language explanation — grounded, not free-form.

### 5.2 Example Trace → Explanation
```json
{
  "slot": "Mon 9AM",
  "subject": "Data Structures",
  "group": "CSE-3A",
  "assigned_faculty": "Prof. Iyer",
  "excluded_faculty": [
    {"name": "Prof. Rao", "reason": "already assigned to CSE-3B lab supervision"},
    {"name": "Prof. Menon", "reason": "exceeds max_hours_per_day if assigned"}
  ]
}
```
→ Explanation service returns: *"Prof. Iyer was assigned because Prof. Rao was already supervising a lab for CSE-3B at this time, and assigning Prof. Menon would have exceeded their daily teaching cap."*

### 5.3 API
`POST /api/explain/slot` → `{ entry_id }` → returns explanation string (cached per timetable version to avoid repeat LLM calls).

---

## 6. API Contract (Key Endpoints)

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/data/import` | Bulk import faculty/subject/room data (CSV/Excel) |
| GET | `/api/data/validate` | Pre-generation validation report |
| POST | `/api/timetable/generate` | Trigger full generation (async job) |
| GET | `/api/timetable/status/{job_id}` | Poll generation status |
| GET | `/api/timetable/{version_id}` | Fetch full timetable |
| GET | `/api/timetable/{version_id}/faculty/{faculty_id}` | Faculty-specific view |
| GET | `/api/timetable/{version_id}/room/{room_id}` | Room-specific view |
| POST | `/api/timetable/{version_id}/regenerate` | Partial regeneration on change |
| POST | `/api/explain/slot` | Explainability for a given entry |
| GET | `/api/timetable/{version_id}/export/pdf` | PDF export |
| GET | `/api/timetable/{version_id}/export/excel` | Excel export |
| GET | `/api/reports/utilization/{version_id}` | Resource utilization report |
| GET | `/api/reports/conflicts/{version_id}` | Conflict analysis report |
| POST | `/api/notifications/preference` | Set student's notify-on-publish preference |
| GET | `/api/notifications/{student_id}` | Fetch pending/unread notifications for a student |

Generation is **async** (job queue) since solve time can exceed typical HTTP timeout thresholds — frontend polls `/status`.

---

## 7. Non-Functional Requirements

| Category | Requirement |
|---|---|
| Performance | Full generation ≤ 120s for ~30 faculty / 15 rooms / 10 depts / ~40 groups |
| Scalability | Solver must handle up to 100 faculty, 300 sessions without exceeding 5 min solve time (stretch target) |
| Availability | Best-effort uptime on free-tier hosting; note free-tier backends (Render/Railway) may cold-start after inactivity — acceptable for a college-scale, non-24/7-critical deployment |
| Security | Role-based auth (JWT), department-scoped data access for coordinators |
| Auditability | All published timetable versions immutable; changes create new versions |
| Data validation | Reject generation requests if faculty-subject mapping or room-type data incomplete |

---

## 8. Testing Strategy

- **Unit tests:** constraint functions in isolation (mock small datasets: 3 faculty, 2 rooms, 5 slots)
- **Integration tests:** full solve on synthetic mid-size dataset, assert zero hard-constraint violations
- **Load test:** solver performance at 30/60/100 faculty scale — log solve time curve
- **Explainability validation:** manually verify a sample of 20 LLM-generated explanations against actual solver trace for grounding accuracy (no hallucinated reasons)
- **Regression on regeneration:** verify partial re-solve doesn't alter unaffected entries

---

## 9. Build Sequencing on Antigravity

Maps to PRD milestones M1–M8. Suggested agent task breakdown:
1. Schema + migrations (PostgreSQL)
2. Data import/validation endpoints
3. CP-SAT model — hard constraints only, tested against unit dataset
4. Soft constraint objective + weight tuning
5. Async job runner for generation (Cloud Tasks or simple background worker)
6. Explainability service (trace builder + Gemini API (free tier) integration)
7. Frontend views (admin/faculty/dept) + export endpoints
8. Partial regeneration logic
9. Deployment to Vercel/Netlify (frontend) + Render/Railway (backend) + load testing

---

## 10. Finalized Decisions

- **Backend language: Python (FastAPI), not Spring Boot.** OR-Tools CP-SAT is Python-first with better docs/community support; keeping solver and API in the same runtime avoids a second-language microservice split. This is locked, not open.
- **LLM for explainability: Gemini API (free tier),** not Claude API. Explanation calls are cached per timetable version and only triggered on-demand per slot click, keeping free-tier usage well within limits.

## 11. Open Technical Decisions

- **Job queue choice:** Cloud Tasks vs. simple in-process background thread — depends on expected concurrent generation load (likely low for a single-college deployment, so in-process may suffice for v1).
- **Frontend framework:** React/Next.js (richer UI, more build time) vs. Streamlit (faster to ship, weaker for role-based multi-view dashboards) — worth deciding based on whether this is a hackathon demo or a full product build.
- **LLM cost/latency for explainability:** cache explanations aggressively per timetable version; only generate on-demand when a user clicks a slot, not for every entry upfront.
