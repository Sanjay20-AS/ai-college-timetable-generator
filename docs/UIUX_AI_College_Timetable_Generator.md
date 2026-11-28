# UI/UX Design Document
## Automatic College Timetable Generation System Using AI

**Version:** 1.0
**Companion to:** PRD_AI_College_Timetable_Generator.md, TRD_AI_College_Timetable_Generator.md, AppFlow_AI_College_Timetable_Generator.md

---

# Document Information

| Field | Details |
|--------|---------|
| Project Name | Automatic College Timetable Generation System Using AI |
| Frontend | React + TypeScript + Tailwind CSS |
| Backend | FastAPI (Python) |
| Timetabling Engine | Google OR-Tools (CP-SAT) |
| Explainability | Gemini API (free tier) |
| Deployment | Vercel/Netlify (frontend, free tier) + Render/Railway (backend, free tier) |

---

# 1. Introduction

The UI/UX of the Automatic College Timetable Generation System is designed to provide an intuitive, responsive, and role-scoped experience for Admins, Coordinators, Faculty, and Students. The interface simplifies timetable management through role-based dashboards, interactive timetable views, an async-aware generation flow, and an explainability panel that shows *why* a slot was assigned — not just what was assigned.

This document maps every screen back to the flows defined in the App Flow document, so there's no drift between what gets designed and what actually gets built.

---

# 2. Design Goals

- Clean, modern, professional academic theme
- Minimal learning curve across all four roles
- Responsive across desktop, tablet, and mobile (mobile scoped to Faculty/Student views)
- Clear async feedback during timetable generation (CP-SAT solve can take up to ~2 minutes)
- Transparent conflict handling — infeasible results are explained, not just flagged
- Explainability built into the timetable grid itself, not hidden in a separate tool

---

# 3. Target Users & Features (maps to App Flow roles)

## Admin
Full system control — matches App Flow §3, §4, §5, §8, §11.
- Manage departments, faculty, subjects, rooms, student groups, academic calendar
- Validate data pre-generation
- Generate, review, and publish timetables
- Review infeasible-generation conflict reports
- Approve/regenerate on change requests
- Manage version history and rollback
- Export reports

## Coordinator
Department-scoped — matches App Flow §7.
- Manage own department's data
- View department timetable
- Submit change requests (routed to Admin for approval)

## Faculty
Matches App Flow §9.
- View personal timetable
- View workload summary
- Drill into slot explainability (read-only)
- Submit leave/change requests (routed via Coordinator)

## Student
Matches App Flow §10.
- View class timetable, filtered by department/section
- Download PDF only
- **"Notify me of changes" toggle** — opt-in, off by default (App Flow §10, TRD §3.5a)

---

# 4. Design Style

## Theme
Modern Dashboard

## Color Palette

| Purpose | Color |
|----------|---------|
| Primary | #2563EB |
| Secondary | #14B8A6 |
| Success | #22C55E |
| Warning | #F59E0B |
| Danger | #EF4444 |
| Background | #F8FAFC |
| Cards | #FFFFFF |
| Text | #1E293B |

## Typography

| Use | Font |
|---|---|
| Heading | Inter Bold |
| Body | Inter Regular |
| Tables | Roboto |

---

# 5. Navigation Structure

```
Login
│
├── Admin Dashboard
│   ├── Data Setup
│   │   ├── Departments
│   │   ├── Faculty
│   │   ├── Subjects
│   │   ├── Student Groups
│   │   ├── Rooms
│   │   └── Academic Calendar
│   ├── Data Validation Report
│   ├── Generate Timetable
│   ├── Generation In Progress
│   ├── Generation Result (success / infeasible)
│   ├── Constraint Conflict Report
│   ├── Draft Timetable View
│   ├── Published Timetable View
│   ├── Pending Changes / Notifications
│   ├── Regeneration Diff View
│   ├── Reports
│   ├── Conflict Analysis
│   ├── Version History
│   └── Settings
│
├── Coordinator Dashboard
│   ├── Department Timetable
│   └── Change Request Form
│
├── Faculty Dashboard
│   ├── My Timetable
│   └── Request Leave (shortcut into Change Request Form)
│
└── Student Dashboard
    ├── Class Timetable
    └── Notify Me of Changes (toggle)
```

---

# 6. UI Components (Reusable)

- Sidebar Navigation (role-aware — items hidden per role)
- Top Navigation Bar
- Dashboard Cards
- Data Tables (search, sort, filter, paginate, export)
- Import Wizard (Excel/CSV, with inline row-level validation flags — App Flow §3, step 3)
- Weekly Timetable Grid (Day × Period)
- Slot Detail / Explainability Slide-Over Panel (App Flow §6)
- Constraint Conflict Report (App Flow §5)
- Regeneration Diff Viewer (side-by-side old vs. new — App Flow §8)
- Charts (bar, pie, donut, line)
- Progress Indicator (indeterminate, elapsed-time based — not % complete, since CP-SAT doesn't expose granular progress)
- Toast Notifications
- Confirmation Dialogs (used for publish, rollback, cancel-generation)
- Notify-Me Toggle (Student only)

---

# 7. Screen Designs

## 7.1 Login Screen
- College Logo, Email, Password, Login Button, Forgot Password
- Role resolved server-side post-login → routes to correct dashboard (matches App Flow §2)

---

## 7.2 Admin Dashboard
**Cards:** Total Departments, Faculty, Subjects, Rooms, Student Groups, Generated Timetable Versions
**Charts:** Faculty Workload (bar), Room Utilization (pie), Timetable Version Status (line)
**Quick Actions:** Import Data, Validate Data, Generate Timetable, Publish Timetable
**Notifications Panel:** Pending Change Requests, Validation Errors, Recent Activity

*Maps to App Flow §3 step 1 and §8 step 1.*

---

## 7.3 Data Setup
Modules: Departments, Faculty, Subjects, Student Groups, Rooms, Academic Calendar.
Each supports Search, Filter, Add, Edit, Delete, Bulk Import, Export.

Import Wizard flow: upload → preview table with inline validation flags → fix or re-upload → confirm (App Flow §3, steps 3–4).

---

## 7.4 Data Validation Report
Displays: Missing Data, Faculty Conflicts, Invalid Credit Hours, Room Conflicts.
Status indicators: 🟢 Passed / 🟡 Warning / 🔴 Blocker (must-fix before generation is enabled — matches App Flow §3 step 6).
Buttons: Validate Again, Fix Errors, Generate Timetable (disabled until all blockers cleared).

---

## 7.5 Timetable Generation Screen (Generation In Progress)
- Confirmation modal before starting: dataset summary + estimated time (App Flow §4 step 1)
- Indeterminate progress indicator with elapsed time ("Solving... 34s elapsed")
- Reassurance copy: "This can take up to 2 minutes for your dataset size."
- Cancel button (with confirm-cancel dialog)

---

## 7.6 Generation Result Screen
**On success (OPTIMAL/FEASIBLE):**
Summary cards: Total Classes Scheduled, Faculty Workload Variance %, Room Utilization %, Hard Conflicts (0), Soft Constraint Score.
Buttons: View Draft Timetable, Publish, Export PDF, Export Excel.

**On INFEASIBLE (App Flow §5):**
Red banner + **Constraint Conflict Report**: plain-language list of blocking conflicts (e.g., "Dr. Menon is assigned 3 subjects but available only 2 days/week").
Two paths: "Fix data and retry" (routes to Data Setup with flagged entities highlighted) or "Auto-relax and generate best-effort timetable."

---

## 7.7 Master / Draft / Published Timetable View
Weekly grid: Days (Mon–Sat) × Periods (1–8).
Filters: Department, Semester, Section, Faculty, Room.
Each cell: Subject, Faculty, Room — clickable to open Slot Detail panel.
Draft view has "Publish Timetable" action; Published view has Export (PDF/Excel) and is what Faculty/Student/Coordinator dashboards read from.

---

## 7.8 Slot Detail / Explainability Panel
Slide-over panel (App Flow §6), triggered by clicking any grid cell.
Displays: Subject, Faculty, Room, Student Group, Weekly Hours, Credit Hours.
**"Why this assignment?"** button → calls Gemini-backed explainability API → shows plain-language explanation (~1–2s load, cached per version thereafter).
Also lists excluded alternative faculty/rooms and why they were passed over.
Available to Admin, Coordinator, and Faculty (read-only for the latter two). Not shown to Students (TRD §5, App Flow §10).

---

## 7.9 Conflict Analysis Dashboard
Shows: Hard Constraint Violations, Soft Constraint Violations, Faculty Overload, Room Conflicts.
Charts: Conflict Distribution (donut), Faculty Workload (bar), Resource Utilization (pie).

---

## 7.10 Reports
Available: Master, Faculty, Department, Student, Room, Laboratory Timetables + Faculty Workload Report + Resource Utilization Report.
Export formats: PDF, Excel, Print. (Students: PDF only, per role scoping in App Flow §10.)

---

## 7.11 Version History
Table: Version Number, Generated Date, Status (Draft/Published/Archived), Generation Time.
Actions: Preview, Rollback (with confirmation modal — creates a new published version rather than destructive overwrite, per App Flow §11), Publish.

---

## 7.12 Pending Changes / Regeneration Diff View
Admin-only. Lists incoming change requests from Coordinators with impact preview ("Affects 4 sessions for Dr. Rao, Mon–Wed").
On approval: shorter progress indicator (~10–15s) → Diff View showing old slot vs. new slot side-by-side for only affected entries → "Publish Update" (App Flow §8).

---

## 7.13 Coordinator Dashboard
Displays: Department Timetable (read-derived from published master), Faculty Summary, Subject Allocation, Pending Request statuses (Pending/Approved/Rejected).
Change Request Form: select faculty → date range → reason → submit (does not auto-apply — App Flow §7).

---

## 7.14 Faculty Dashboard ("My Timetable")
Displays: Today's Classes, Weekly Timetable, Workload Summary, Download button.
Slot click → Explainability panel (read-only).
"Request Leave" shortcut pre-fills the Coordinator's Change Request Form, scoped to self (App Flow §9).

---

## 7.15 Student Dashboard ("Class Timetable")
Displays: Weekly Timetable (filtered to own section), Download (PDF only).
**"Notify me of changes" toggle** — top of screen, opt-in/off by default. When enabled, triggers in-app/email notification on new published version affecting their group (App Flow §10, TRD §3.5a).
No explainability access (role-scoped out).

---

# 8. Tables
All tables support Search, Sorting, Filtering, Pagination, Export, Responsive Layout.

---

# 9. Charts
- Faculty Workload — Bar Chart
- Room Utilization — Pie Chart
- Timetable Version Statistics — Line Chart
- Conflict Distribution — Donut Chart

---

# 10. Notifications

| Type | Example |
|---|---|
| Success | "Timetable Generated Successfully" |
| Warning | "Validation Issues Detected" |
| Error | "No Conflict-Free Timetable Found — see Constraint Conflict Report" |
| Information | "New Timetable Published" (fires to opted-in students per TRD §3.5a) |

---

# 11. Responsive Design

| Device | Scope |
|---|---|
| Desktop | Full functionality, all roles |
| Tablet | Fully responsive, all roles |
| Mobile | Faculty and Student views prioritized; limited Admin functionality (data setup and generation flows are desktop-first) |

---

# 12. User Experience Features
- One-click timetable generation
- Sticky timetable grid headers
- Color-coded subjects and labs
- Tooltips on timetable slots (quick-preview before full explainability drill-down)
- Keyboard shortcuts (Admin power-user flows)
- Dark mode
- Confirmation dialogs on all destructive/publish actions
- Elapsed-time progress indicators (not fake % bars, since CP-SAT solve time isn't linearly predictable)
- Fast search and filtering across all data tables

---

# 13. Figma Page Structure
1. Design System
2. Login
3. Admin Dashboard
4. Data Setup + Import Wizard
5. Data Validation Report
6. Generation In Progress
7. Generation Result (success + infeasible states)
8. Master / Draft / Published Timetable
9. Slot Detail / Explainability Panel
10. Conflict Analysis
11. Reports
12. Version History
13. Pending Changes / Regeneration Diff View
14. Coordinator Dashboard
15. Faculty Dashboard
16. Student Dashboard (incl. Notify toggle)
17. Settings

---

# 14. Conclusion
This design provides a clean, modern, role-scoped interface that supports the full timetable lifecycle — from data setup through AI generation, explainability, publishing, and change-driven regeneration — while remaining consistent with the PRD, TRD, and App Flow already defined for this project.
