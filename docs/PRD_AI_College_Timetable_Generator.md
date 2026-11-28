# Product Requirements Document
## Automatic College Timetable Generation System Using AI

**Version:** 1.0
**Author:** Sanjay
**Last Updated:** August 2026
**Target Build Platform:** Antigravity

---

## 1. Overview

### 1.1 Problem Statement
Manual timetable creation in colleges is slow, error-prone, and rarely optimal. Admin staff spend days resolving faculty clashes, classroom double-bookings, and lab scheduling conflicts by hand — and any mid-semester change (faculty leave, room unavailability, curriculum update) forces a painful re-do.

### 1.2 Solution Summary
A web-based system that uses constraint programming (Google OR-Tools CP-SAT) combined with a learning/explainability layer to generate conflict-free, optimized timetables across an entire college — covering departments, faculty, classrooms, and labs — and can regenerate quickly when constraints change.

### 1.3 Goals
- Eliminate manual timetable conflicts (faculty, room, lab double-booking)
- Reduce timetable generation time from days to minutes
- Balance faculty workload fairly across the department
- Maximize classroom/lab utilization
- Support fast regeneration on constraint changes
- Provide explainability for scheduling decisions (differentiator vs. standard CSP tools)

### 1.4 Non-Goals (v1)
- Not building a full ERP/attendance/exam-management system
- Not handling multi-campus scheduling in v1
- Not replacing HR/leave-management systems — will integrate via API, not rebuild

---

## 2. Target Users

| User Role | Needs |
|---|---|
| Timetable Admin / HOD | Generate, review, edit, and publish timetables |
| Faculty | View personal timetable, request changes/leave impact |
| Department Coordinator | Input subject/faculty/room data, view department timetable |
| Students (view-only) | View class timetable |

---

## 3. Core Features & Requirements

### 3.1 Data Input & Configuration
- Department, subject, and credit-hour master data (CRUD)
- Faculty master data: expertise, max workload/week, availability, leave calendar
- Classroom/lab master data: capacity, type (lecture/lab), equipment tags
- Curriculum mapping: subject → credit hours → sessions/week → subject type (theory/lab)
- Institutional constraints config: max daily hours per faculty, lunch break window, no back-to-back labs, etc.

**Functional requirements:**
- FR-1: System shall allow bulk import of subject/faculty/room data via Excel/CSV
- FR-2: System shall validate data completeness before generation (flag missing faculty-subject mapping, etc.)

### 3.2 AI Scheduling Engine (Core)
- FR-3: System shall model timetable generation as a CSP and solve using OR-Tools CP-SAT
- FR-4: Hard constraints (must never be violated):
  - No faculty double-booked in same slot
  - No classroom/lab double-booked in same slot
  - No student group double-booked in same slot
  - Faculty only assigned to subjects within their expertise
  - Lab sessions only in lab-capable rooms, respecting batch size vs. room capacity
- FR-5: Soft constraints (optimized, weighted):
  - Even faculty workload distribution across the week
  - Minimize gaps in student/faculty timetables
  - Avoid back-to-back labs / cognitively heavy subjects
  - Preferred time slots per faculty (if specified)
- FR-6: System shall return a feasibility report if no valid solution exists, identifying which constraints are in conflict (not just "failed")
- FR-7: System shall generate a full solution within a defined time budget (target: under 2 minutes for a mid-size college dataset — ~30 faculty, 15 rooms, 10 departments)

### 3.3 Explainability Layer (Differentiator)
- FR-8: For any given slot assignment, system shall provide a human-readable explanation (e.g., "Faculty X was not slotted Monday 9 AM due to lab supervision conflict with Section B")
- FR-9: System shall highlight which constraint(s) were relaxed, if any, when a fully conflict-free timetable isn't feasible

### 3.4 Output & Views
- FR-10: Master timetable (whole college view)
- FR-11: Auto-derived views: per-department, per-faculty, per-classroom, per-lab
- FR-12: Export to PDF and Excel
- FR-13: Resource utilization report (room occupancy %, faculty load distribution)
- FR-14: Conflict analysis dashboard (pre-generation validation + post-generation summary)

### 3.5 Regeneration & Change Management
- FR-15: System shall support partial regeneration — re-solving only affected slots when a single constraint changes (e.g., one faculty goes on leave), rather than recomputing the entire timetable from scratch
- FR-16: System shall version timetables (draft/published) and allow rollback

### 3.6 Access & Roles
- FR-17: Role-based access: Admin (full control), Coordinator (department-scoped edit), Faculty/Student (view-only)

---

## 4. AI/Technical Architecture

| Layer | Technology |
|---|---|
| Scheduling engine | Google OR-Tools CP-SAT (Python) |
| Backend/API | FastAPI |
| Frontend | React/Next.js or Streamlit (depending on build speed priority) |
| Database | PostgreSQL |
| Explainability | Constraint-trace parsing → LLM (Gemini API (free tier)) summarization of solver decisions |
| Deployment | Antigravity (agent-orchestrated build/deploy), Google Cloud Run for hosting |
| Export | ReportLab (PDF), openpyxl (Excel) |

### 4.1 Why Hybrid, Not Pure CSP
Pure CP-SAT gives an optimal feasible timetable but is a black box. The explainability layer (LLM-based reasoning over the solver's constraint trace) is what elevates this from "another OR-Tools timetable script" to a genuine hybrid AI system — this should be treated as a core feature, not a stretch goal.

---

## 5. Success Metrics

| Metric | Target |
|---|---|
| Timetable generation time (mid-size dataset) | < 2 minutes |
| Hard constraint violations in output | 0 |
| Faculty workload variance | < 15% deviation from average |
| Regeneration time after single change | < 15 seconds |
| Room/lab utilization | > 80% |

---

## 6. Milestones (Suggested Build Order for Antigravity)

1. **M1 — Data layer:** schema design, CRUD APIs, bulk import/validation
2. **M2 — Core solver:** CP-SAT model with hard constraints only, tested on synthetic small dataset
3. **M3 — Soft constraints + optimization objective** (workload balancing, gap minimization)
4. **M4 — Explainability layer** (solver trace → LLM explanation)
5. **M5 — Views & export** (department/faculty/room views, PDF/Excel)
6. **M6 — Regeneration engine** (partial re-solve on constraint change)
7. **M7 — Role-based frontend + dashboard** (conflict analysis, utilization reports)
8. **M8 — Deployment & polish**

---

## 7. Risks & Open Questions

- **Solver scalability:** CP-SAT performance may degrade for very large colleges (100+ faculty). Needs load testing early (M2).
- **Data quality dependency:** Output quality is entirely dependent on clean input data (faculty expertise, room capacity) — needs strong validation UX.
- **Explainability accuracy:** LLM explanations must stay grounded in actual solver constraints, not hallucinate reasons — needs a strict prompt/trace-parsing design, not freeform generation.
- **Scope for demo/hackathon vs. full build:** Decide early whether explainability + partial regeneration are in v1 or a "phase 2" pitch, given time constraints.

---

## 8. Open Decision for You

Before build starts, worth deciding: is this being built end-to-end as a working product, or do you need a working core (solver + basic UI) with the explainability/regeneration layers pitched as roadmap items for a demo? That changes what M1–M8 should prioritize first.
