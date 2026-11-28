# Backend Design Document
## Automatic College Timetable Generation System Using AI

**Version:** 1.0
**Companion to:** PRD_AI_College_Timetable_Generator.md, TRD_AI_College_Timetable_Generator.md, AppFlow_AI_College_Timetable_Generator.md

---

# Document Information

| Field | Details |
|--------|---------|
| Project Name | Automatic College Timetable Generation System Using AI |
| Backend Framework | FastAPI (Python) — finalized, not Spring Boot (TRD §10) |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Timetabling Engine | Google OR-Tools (CP-SAT) |
| Explainability | Gemini API (free tier) |
| Authentication | JWT |
| Deployment | Backend on Render/Railway (free tier); Database on Render/Railway free PostgreSQL or Supabase free tier |

---

# 1. Overview

The backend manages business logic, data processing, authentication, timetable generation, conflict detection, the explainability layer, and report generation. It exposes REST APIs consumed by the React frontend and integrates with the OR-Tools CP-SAT solver and the Gemini API.

Python/FastAPI was chosen over Spring Boot specifically because OR-Tools CP-SAT is Python-first — keeping the solver and API in the same runtime avoids a second-language microservice split (TRD §10, finalized decision).

---

# 2. Backend Architecture

```
React Frontend
        │
 REST API (HTTPS)
        │
 FastAPI Backend
        │
 ├── Authentication Service
 ├── User Management
 ├── Academic Data Management (Dept/Faculty/Subject/Room/Group)
 ├── Timetable Service (versions, draft/publish/rollback)
 ├── Scheduling Engine (OR-Tools CP-SAT)
 ├── Partial Regeneration Engine
 ├── Explainability Service (Gemini API)
 ├── Conflict Detection & Relaxation Diagnostics
 ├── Report Service (PDF/Excel)
 └── Notification Service (student opt-in on publish)
        │
 PostgreSQL Database
```

---

# 3. Technology Stack

| Component | Technology |
|-----------|------------|
| Language | Python 3.12+ |
| Framework | FastAPI |
| ORM | SQLAlchemy |
| Database | PostgreSQL |
| Authentication | JWT |
| Validation | Pydantic |
| Timetabling Engine | Google OR-Tools (CP-SAT) |
| Explainability LLM | Gemini API (free tier) |
| PDF Reports | ReportLab |
| Excel Export | OpenPyXL |
| API Documentation | Swagger/OpenAPI |

---

# 4. Backend Modules

## Authentication Module
- Login, Logout, JWT issuance/verification, Password Hashing, Role Verification
- Roles: Admin, Coordinator, Faculty, Student

## Department Module
- Create, Update, Delete, View Departments

## Faculty Module
- Add Faculty, Assign Subjects (expertise mapping), Update Availability, Workload Limits (max hours/day, max hours/week — TRD §3.2)

## Subject Module
- Add Subjects, Assign Credits, Weekly Hours (derives sessions/week per TRD §3.3), Faculty Eligibility Mapping, Room-type requirement (Lecture/Lab)

## Student Group Module
- Manage Programs, Semesters, Sections/Groups, curriculum-subject mapping

## Room Module
- Add Classrooms/Labs, Capacity, Equipment Tags

## Academic Calendar Module
- Working Days, Period Configuration, Holidays, Lunch Break window

## Timetabling (Scheduling) Module
Responsibilities (matches TRD §4):
- Read all academic data
- Build CP-SAT decision variables and constraints
- Run solver (full generation) within a max time budget (~120s target)
- On INFEASIBLE: run relaxation pass to produce a structured Constraint Conflict Report (TRD §4.4, App Flow §5)
- Store result as a new `TimetableVersion` (Draft status)
- **Partial Regeneration:** on approved single-entity change (e.g., faculty leave), pin unaffected `TimetableEntry` values and re-solve only the affected subset (TRD §4.5, App Flow §8) — target <15s

## Explainability Module (TRD §5)
- Builds a structured JSON "constraint trace" per slot (assigned faculty + excluded alternatives + reasons)
- Sends **only the structured trace** (not raw solver internals) to Gemini API for plain-language explanation
- Caches explanation per `TimetableVersion` + slot to avoid repeat calls — important given free-tier rate limits
- Explanation generated on-demand (user clicks a slot), never bulk-generated upfront

## Conflict Detection Module
Checks: faculty clashes, room clashes, student-group clashes, workload violations, credit-hour mismatches, room-type/capacity mismatches — enforced as CP-SAT hard constraints (TRD §4.2), not post-hoc checks.

## Notification Module
- Stores `StudentNotificationPreference` (opt-in, off by default — TRD §3.5a)
- On `TimetableVersion` publish: identifies affected `StudentGroup`s, fires in-app/email notification to opted-in students (TRD §4.5 note, App Flow §10)

## Report Module
Generates: Master, Faculty, Department, Student, Room, Laboratory Timetables + Faculty Workload Report + Resource Utilization Report. Exports: PDF (ReportLab), Excel (OpenPyXL).

## Change Request / Version Module
- Coordinator submits change request → stored as pending, not auto-applied (App Flow §7)
- Admin approves → triggers Partial Regeneration → new `TimetableVersion` created, old one archived (App Flow §8, §11)
- Rollback: publishing an archived version creates a new published version (non-destructive)

---

# 5. Project Folder Structure

```
backend/
│
├── app/
│   ├── api/
│   ├── core/
│   ├── models/
│   ├── schemas/
│   ├── services/
│   ├── scheduler/          # CP-SAT model, constraints, partial regeneration
│   ├── explainability/     # trace builder + Gemini API client
│   ├── notifications/      # publish-triggered notification logic
│   ├── repositories/
│   ├── middleware/
│   ├── utils/
│   ├── reports/
│   ├── database/
│   └── main.py
│
├── tests/
├── requirements.txt
└── README.md
```

---

# 6. Database Tables

(Matches TRD §3 exactly — reproduced here for backend-implementation convenience.)

## Users
user_id, name, email, password_hash, role, status

## Departments
department_id, department_name

## Programs / Semesters / Sections
program_id, program_name, department_id
semester_id, semester_number, program_id
section_id (→ `StudentGroup`), section_name, semester_id, size

## Faculty
faculty_id, faculty_name, designation, department_id, email, max_weekly_load, max_daily_load, unavailable_slots, preferred_slots

## Subjects
subject_id, subject_code, subject_name, credits, weekly_hours, subject_type (THEORY/LAB), semester_id, requires_room_type

## Faculty_Subject
id, faculty_id, subject_id (eligibility mapping)

## Rooms
room_id, room_name, room_type, capacity, equipment_tags

## TimeSlots
slot_id, day, period, start_time, end_time

## FacultyAvailability
availability_id, faculty_id, day, period, available

## TimetableVersion
timetable_version_id, status (DRAFT/PUBLISHED/ARCHIVED), generated_at, generation_time_ms, solver_status (OPTIMAL/FEASIBLE/INFEASIBLE)

## TimetableEntry
timetable_entry_id, timetable_version_id, subject_id, faculty_id, room_id, student_group_id, slot_id

## StudentNotificationPreference
id, student_id, student_group_id, notify_on_publish (bool, default false), notify_channel (IN_APP/EMAIL/BOTH)

## ChangeRequest
id, requested_by (coordinator_id), faculty_id, date_range, reason, status (PENDING/APPROVED/REJECTED), created_at

---

# 7. API Endpoints

## Authentication
```
POST /api/auth/login
POST /api/auth/logout
GET  /api/auth/profile
```

## Departments / Faculty / Subjects / Rooms / Student Groups
```
GET    /api/{resource}
POST   /api/{resource}
PUT    /api/{resource}/{id}
DELETE /api/{resource}/{id}
```
(resource = departments | faculty | subjects | rooms | student-groups)

## Data Import & Validation
```
POST /api/data/import
GET  /api/data/validate
```

## Timetable Generation & Versions
```
POST /api/timetable/generate                          # async job
GET  /api/timetable/status/{job_id}
GET  /api/timetable/{version_id}
GET  /api/timetable/{version_id}/faculty/{faculty_id}
GET  /api/timetable/{version_id}/room/{room_id}
GET  /api/timetable/{version_id}/department/{department_id}
POST /api/timetable/{version_id}/publish
POST /api/timetable/{version_id}/rollback
POST /api/timetable/{version_id}/regenerate            # partial regeneration
```

## Change Requests
```
POST /api/change-requests
GET  /api/change-requests?status=pending
POST /api/change-requests/{id}/approve
POST /api/change-requests/{id}/reject
```

## Explainability
```
POST /api/explain/slot        # { entry_id } -> cached or fresh Gemini explanation
```

## Reports & Export
```
GET /api/reports/utilization/{version_id}
GET /api/reports/conflicts/{version_id}
GET /api/timetable/{version_id}/export/pdf
GET /api/timetable/{version_id}/export/excel
```

## Notifications
```
POST /api/notifications/preference     # student opt-in/out
GET  /api/notifications/{student_id}
```

---

# 8. Timetabling Engine (OR-Tools CP-SAT)

Matches TRD §4 in full.

### Inputs
Departments, Faculty, Subjects, Credits, Weekly Hours, Rooms, Labs, Student Groups, Faculty Availability, Academic Calendar.

### Hard Constraints
- Faculty cannot teach two sessions simultaneously
- A room cannot host multiple sessions simultaneously
- Student groups cannot have overlapping sessions
- Weekly subject hours must match credit/syllabus requirements
- Lab sessions only in lab-capable rooms; capacity ≥ group size
- Faculty workload cannot exceed daily/weekly caps
- Faculty only assigned to subjects within their eligibility mapping

### Soft Constraints (weighted optimization objective)
- Balance faculty workload (minimize variance)
- Reduce idle gaps for students and faculty
- Avoid back-to-back labs / heavy subjects
- Respect faculty preferred slots

### Output
An optimized `TimetableVersion` (OPTIMAL or FEASIBLE), or, on INFEASIBLE, a structured Constraint Conflict Report identifying the specific blocking constraints (TRD §4.4).

### Partial Regeneration
On approved change request, unaffected `TimetableEntry` rows are pinned as fixed constraints before re-solving only the affected subset — target <15s (TRD §4.5).

---

# 9. Explainability Flow

1. Solver produces trace metadata (which alternatives were excluded and why) during generation
2. Backend structures this per-slot into JSON
3. On-demand (user clicks a slot in the UI), `/api/explain/slot` sends the structured trace — not raw solver internals — to Gemini API
4. Response is cached per `TimetableVersion` + slot, so repeat views don't re-call the API (important on Gemini's free tier)

---

# 10. Authentication Flow

```
User Login
      │
Validate Credentials
      │
Generate JWT Token
      │
Return Token
      │
Frontend Stores Token
      │
Protected, Role-Scoped API Access
```

---

# 11. Data Validation

Backend validates: duplicate faculty, duplicate rooms, invalid credits, invalid weekly hours, missing faculty-subject eligibility mapping, missing room-type assignment, invalid semester, invalid department — surfaced via `/api/data/validate` before generation is allowed (App Flow §3, step 6).

---

# 12. Error Handling

| HTTP Code | Description |
|-----------|-------------|
| 200 | Success |
| 201 | Created |
| 400 | Validation Error |
| 401 | Unauthorized |
| 403 | Forbidden |
| 404 | Not Found |
| 409 | Conflict |
| 422 | Solver Infeasible (returns structured Constraint Conflict Report) |
| 500 | Internal Server Error |

---

# 13. Security

- JWT Authentication
- Password Hashing (bcrypt)
- Role-Based Access Control (RBAC) — Coordinator scoped to own department, Student scoped to own group
- Input Validation (Pydantic)
- SQL Injection Protection (SQLAlchemy parameterized queries)
- CORS Configuration
- Gemini API key stored server-side only, never exposed to frontend

---

# 14. Logging

- User Login
- Timetable Generation (start, duration, solver status)
- Partial Regeneration events
- Report Export
- Validation Errors
- API Errors
- Gemini API call count (free-tier usage tracking)

---

# 15. Performance Optimizations

- Database indexing on frequently filtered fields (department_id, faculty_id, timetable_version_id)
- Pagination on all list endpoints
- Async FastAPI endpoints, especially for generation (job-based, non-blocking)
- Caching explainability responses per version+slot
- Batch inserts for bulk data import

---

# 16. Deployment (Free-Tier Stack)

| Layer | Service |
|---|---|
| Frontend | Vercel or Netlify (free tier) |
| Backend | Render or Railway (free tier) |
| Database | Render/Railway free PostgreSQL, or Supabase free tier |
| Explainability LLM | Gemini API (free tier) |

**Note:** free-tier backends (Render/Railway) may cold-start after a period of inactivity — acceptable for a college-scale academic deployment, not a 24/7 mission-critical system. If usage outgrows free tiers, migration path is Google Cloud Run + Cloud SQL (TRD §2).

---

# 17. Future Enhancements
- AI-based faculty preference learning (from historical timetable satisfaction)
- Automatic substitute faculty allocation on unplanned leave
- Real-time push notifications (beyond in-app/email)
- Mobile-native API layer
- ERP/attendance integration
- Google Calendar synchronization
- Multi-campus scheduling

---

# 18. Conclusion
The backend architecture is modular, cost-free to host at this scale, and built specifically to support AI-based conflict-free timetabling, plain-language explainability, and fast partial regeneration — matching the PRD, TRD, and App Flow already defined for this project.
