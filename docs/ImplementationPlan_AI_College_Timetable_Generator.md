# Implementation Plan
## Automatic College Timetable Generation System Using AI

**Version:** 1.0
**Companion to:** PRD, TRD, App Flow, UI/UX Design, Backend Design (all AI_College_Timetable_Generator docs)

---

# 1. Project Overview

Implementation of the **Automatic College Timetable Generation System Using AI** follows an iterative, modular approach. Each module is built, tested, and integrated incrementally. This plan reflects the finalized decisions already locked in across the TRD: **Python/FastAPI backend** (not Spring Boot), **OR-Tools CP-SAT** for the solver, **Gemini API (free tier)** for explainability, and a **free-tier deployment stack** (Vercel/Netlify + Render/Railway).

---

# 2. Development Methodology

Agile, with continuous integration and testing throughout.

```
Requirement Analysis
        ↓
System Design
        ↓
Database Design
        ↓
Backend Development (incl. Solver + Explainability)
        ↓
Frontend Development
        ↓
Integration
        ↓
Testing
        ↓
Deployment (Free-Tier)
        ↓
Maintenance
```

---

# 3. Implementation Phases

## Phase 1 – Requirement Analysis
**Deliverables (already complete):** PRD, TRD, App Flow Document.

## Phase 2 – System Design
**Activities:** architecture finalization, DB schema, REST API contracts, UI/UX screens mapped to App Flow.
**Deliverables (already complete):** UI/UX Design Document, Backend Design Document.

## Phase 3 – Database Development
**Activities:** create tables per TRD §3 / Backend Design §6 — Users, Departments, Programs, Semesters, Sections, Faculty, Subjects, Rooms, TimeSlots, TimetableVersion, TimetableEntry, StudentNotificationPreference, ChangeRequest, FacultyAvailability.
**Deliverables:** PostgreSQL schema, SQLAlchemy models.

## Phase 4 – Core Backend Development
**Activities:** Authentication (JWT + RBAC), Department/Faculty/Subject/Room/Group CRUD, Academic Calendar, Data Import & Validation endpoints.
**Deliverables:** REST APIs for all non-solver modules.

## Phase 5 – Timetabling Engine (CP-SAT)
**Activities:**
- Implement decision variables and hard constraints (TRD §4.2) — test on small synthetic dataset first
- Add soft-constraint optimization objective with configurable weights (TRD §4.3)
- Implement INFEASIBLE relaxation pass + Constraint Conflict Report (TRD §4.4)
- Implement Partial Regeneration (pinned-variable re-solve, TRD §4.5)
- Wrap generation as an async job (status polling endpoint)
**Deliverables:** Working solver module, `/api/timetable/generate`, `/api/timetable/status/{job_id}`, `/api/timetable/{version_id}/regenerate`.

## Phase 6 – Explainability Layer
**Activities:** build structured constraint-trace JSON from solver output; integrate Gemini API (free tier) with on-demand, cached calls per slot (TRD §5, Backend Design §9).
**Deliverables:** `/api/explain/slot` endpoint, cached explanation storage.

## Phase 7 – Notification & Change Request Modules
**Activities:** `StudentNotificationPreference` CRUD, publish-triggered notification firing (TRD §3.5a); Coordinator `ChangeRequest` submission → Admin approval → triggers Phase 5's partial regeneration.
**Deliverables:** `/api/notifications/*`, `/api/change-requests/*`.

## Phase 8 – Frontend Development
**Activities:** build all screens per UI/UX Design Document §7, mapped 1:1 to App Flow — Login, role-based dashboards, Data Setup + Import Wizard, Validation Report, Generation In Progress, Generation Result (success + infeasible), Timetable Grid, Explainability Slide-Over, Conflict Analysis, Reports, Version History, Regeneration Diff View, Notify toggle (Student).
**Deliverables:** React + TypeScript + Tailwind frontend, fully integrated with backend APIs.

## Phase 9 – Report Module
**Activities:** PDF (ReportLab) and Excel (OpenPyXL) export for Master/Faculty/Department/Student/Room/Lab timetables + Utilization/Workload reports.
**Deliverables:** Export endpoints wired into frontend Reports screen.

## Phase 10 – System Integration
**Activities:** connect frontend ↔ backend ↔ solver ↔ Gemini API ↔ database end-to-end; verify async generation polling, explainability caching, and partial regeneration diffing all work through the full stack.
**Deliverables:** Fully integrated system.

## Phase 11 – Testing
**Types:** Unit (constraint functions, isolated), Integration (full solve on synthetic mid-size dataset, assert zero hard-constraint violations), System, UAT, Performance/Load (solver time at 30/60/100 faculty scale — TRD §8), Explainability grounding check (manual review of ~20 generated explanations against actual solver trace).
**Deliverables:** Test reports, bug fixes.

## Phase 12 – Deployment (Free-Tier)
**Activities:** deploy frontend to Vercel or Netlify (free tier); deploy backend to Render or Railway (free tier); provision PostgreSQL via Render/Railway free tier or Supabase free tier; configure Gemini API key server-side; set environment variables/secrets.
**Deliverables:** Live application, $0 hosting cost.
**Note:** flag to team/reviewers that free-tier backends may cold-start after inactivity — acceptable trade-off for a student/academic-scale deployment.

## Phase 13 – Maintenance
**Activities:** bug fixes, performance improvements, feature updates, DB backups, security updates, Gemini free-tier usage monitoring.

---

# 4. Development Timeline

| Phase | Duration |
|---|---|
| Requirement Analysis (done) | — |
| System Design (done) | — |
| Database Development | 1 Week |
| Core Backend Development | 1.5 Weeks |
| Timetabling Engine (CP-SAT) | 2 Weeks |
| Explainability Layer | 0.5 Week |
| Notification & Change Request Modules | 0.5 Week |
| Frontend Development | 2 Weeks |
| Report Module | 0.5 Week |
| System Integration | 1 Week |
| Testing | 1 Week |
| Deployment | 0.5 Week |

**Total Estimated Duration:** **~10.5 Weeks** (from start of Database Development, given Requirement Analysis and System Design are already complete)

---

# 5. Technologies Used

| Component | Technology |
|-----------|------------|
| Frontend | React + TypeScript + Tailwind CSS |
| Backend | FastAPI (Python) — finalized |
| Timetabling Engine | Google OR-Tools (CP-SAT) |
| Explainability LLM | Gemini API (free tier) |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Authentication | JWT |
| Reports | ReportLab, OpenPyXL |
| Frontend Hosting | Vercel / Netlify (free tier) |
| Backend Hosting | Render / Railway (free tier) |
| DB Hosting | Render/Railway free PostgreSQL or Supabase free tier |
| Version Control | Git & GitHub |

---

# 6. Expected Deliverables

- Complete web application (Admin, Coordinator, Faculty, Student roles)
- AI-based conflict-free timetabling engine (CP-SAT)
- Explainability layer (Gemini-backed, on-demand, cached)
- Partial regeneration engine for fast change-driven updates
- Student opt-in notification system
- Reports (PDF & Excel) across all timetable views
- REST API documentation (Swagger/OpenAPI)
- Free-tier deployed, publicly accessible live application

---

# 7. Success Criteria

- Generates conflict-free timetables automatically, with zero hard-constraint violations
- Allocates subjects according to credits and weekly hours
- Prevents faculty, room, and student-group scheduling conflicts
- Optimizes faculty workload and resource utilization (soft constraints)
- Produces department, faculty, student, and room timetables from a single master generation
- Provides plain-language, trace-grounded explanations for slot assignments
- Supports fast partial regeneration (<15s target) on approved changes, without a full re-solve
- Exports reports in PDF and Excel
- Runs entirely on free-tier hosting with no ongoing cost
- Provides a secure, role-scoped, responsive interface

---

# 8. Conclusion
This implementation plan provides a structured, Agile roadmap for building the Automatic College Timetable Generation System — reconciled against the PRD, TRD, App Flow, UI/UX Design, and Backend Design already produced for this project, with all technical decisions (Python/FastAPI, OR-Tools CP-SAT, Gemini API, free-tier deployment) finalized and consistent across every document.
