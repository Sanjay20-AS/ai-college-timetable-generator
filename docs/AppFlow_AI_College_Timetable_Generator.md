# App Flow Document
## Automatic College Timetable Generation System Using AI

**Version:** 1.0
**Author:** Sanjay
**Last Updated:** August 2026
**Companion to:** PRD_AI_College_Timetable_Generator.md, TRD_AI_College_Timetable_Generator.md

---

## 1. Purpose
This document maps out screen-by-screen user journeys for each role, so the frontend build has concrete flows to implement rather than a generic dashboard. It covers the primary happy path plus the key edge-case flows (infeasible generation, regeneration, explainability).

---

## 2. Roles & Entry Points

| Role | Login Landing Page |
|---|---|
| Admin | Admin Dashboard (college-wide overview) |
| Coordinator | Department Dashboard (scoped to their dept) |
| Faculty | My Timetable (personal view) |
| Student | Class Timetable (read-only, scoped to their group) |

All roles authenticate via a single login screen; role is resolved server-side and routes to the correct landing page.

---

## 3. Flow A — Admin: First-Time Setup & Data Import

1. **Login** → Admin Dashboard (empty state: "No timetable generated yet")
2. **Data Setup** tab →
   - Sub-tabs: Departments | Faculty | Subjects | Rooms | Student Groups
   - Each sub-tab: table view + "Import from Excel/CSV" button + "Add manually" button
3. User uploads Excel file → system parses → shows preview table with row-level validation flags (e.g., "Row 12: Faculty 'Dr. Rao' has no department assigned")
4. User fixes flagged rows inline or re-uploads corrected file
5. Once all five data sets are populated → **"Validate Data"** button becomes active
6. Click **Validate Data** → system runs FR-2 checks → shows a validation report:
   - ✅ Passed checks (green)
   - ⚠️ Warnings (e.g., "Faculty X has no preferred slots set — will be scheduled freely")
   - ❌ Blockers (e.g., "Subject 'Thermodynamics' has no eligible faculty assigned") — must fix before generation is allowed
7. Once all blockers cleared → **"Generate Timetable"** button becomes active

---

## 4. Flow B — Admin: Timetable Generation (Happy Path)

1. Click **Generate Timetable** → confirmation modal shows dataset summary ("30 faculty, 15 rooms, 40 student groups, 120 subject sessions") + estimated time ("~90 seconds")
2. Confirm → **Generation In Progress** screen:
   - Progress indicator (indeterminate, since CP-SAT doesn't give granular % — show elapsed time instead, e.g., "Solving... 34s elapsed")
   - Short reassurance text: "This can take up to 2 minutes for your dataset size."
   - Cancel option (with confirm-cancel dialog)
3. On completion → **Generation Result** screen:
   - If OPTIMAL/FEASIBLE: green banner "Timetable generated successfully" + summary stats (0 hard conflicts, faculty workload variance %, room utilization %)
   - Auto-navigates to **Draft Timetable View**
4. **Draft Timetable View**:
   - Master grid (Day × Period, filterable by Department/Faculty/Room)
   - Each cell: Subject, Faculty, Room, Group — clickable
   - Sidebar: Resource Utilization Report, Conflict Analysis (should show 0 for hard conflicts on happy path)
5. Admin reviews → **"Publish Timetable"** button
6. Confirm publish → status changes DRAFT → PUBLISHED → all Faculty/Student/Coordinator views now show this version
7. **Export** options visible on published view: PDF / Excel (per master, per department, per faculty, per room)

---

## 5. Flow C — Admin: Infeasible Generation (Edge Case)

1. Generation completes with status **INFEASIBLE**
2. **Generation Result** screen shows red banner: "No fully conflict-free timetable could be found."
3. Below banner: **Constraint Conflict Report** — plain-language list of the specific blocking conflicts (from the relaxation-pass diagnostics in TRD §4.4), e.g.:
   - "Dr. Menon is assigned to teach 3 subjects but is only available 2 days/week — increase availability or reassign a subject."
4. Two options presented:
   - **"Fix data and retry"** → routes back to Data Setup with the flagged entities pre-highlighted
   - **"Auto-relax and generate best-effort timetable"** → re-runs solver with soft-constraint relaxation, produces a FEASIBLE (not OPTIMAL) result with relaxed items flagged in the draft view

---

## 6. Flow D — Admin/Coordinator: Explainability Drill-Down

1. On any published or draft timetable grid, click a specific cell (e.g., "Data Structures — Mon 9AM — CSE-3A")
2. Slide-over panel opens: shows assigned Subject/Faculty/Room/Group
3. **"Why this assignment?"** button → calls `/api/explain/slot` → shows plain-language explanation (loading spinner for ~1-2s while Gemini API responds, cached after first view)
4. Panel also lists which other faculty/rooms were considered and why they were excluded (from the structured trace)

---

## 7. Flow E — Coordinator: Department-Scoped View & Change Request

1. Login → **Department Dashboard**, scoped to their department only (cannot see other departments' data or full master grid)
2. View department timetable (read-derived from published master)
3. **"Request Change"** flow (e.g., faculty leave):
   - Select faculty → select date range → reason (optional note)
   - Submit → goes to Admin as a pending change request (does NOT auto-apply)
4. Coordinator sees request status: Pending / Approved / Rejected

---

## 8. Flow F — Admin: Regeneration After a Change

1. Admin sees pending change requests in a **Notifications / Pending Changes** panel
2. Click a request → shows impact preview: "This affects 4 scheduled sessions for Dr. Rao between Mon–Wed"
3. **"Approve & Regenerate"** button →
   - Triggers partial regeneration (TRD §4.5) — only affected slots re-solved
   - Progress indicator (shorter wait, "~10-15s")
4. **Regeneration Result** screen: diff view — old slot vs. new slot, side-by-side, for only the affected entries
5. Admin reviews diff → **"Publish Update"** → creates new `TimetableVersion`, old version auto-archived (rollback available from Version History)

---

## 9. Flow G — Faculty: Personal Timetable View

1. Login → **My Timetable** (personal weekly grid, read-only)
2. Filter/toggle: current week / full semester
3. Click own slot → same explainability drill-down available (Flow D), read-only
4. **"Request Leave"** shortcut → pre-fills the Coordinator's change-request flow (Flow E) scoped to themselves, routed to their Coordinator for submission

---

## 10. Flow H — Student: Class Timetable View

1. Login → **Class Timetable**, scoped to their student group, read-only
2. Simple weekly grid view, exportable to PDF only (no Excel/edit access)
3. **"Notify me of changes"** toggle (top of screen, off by default — opt-in): when enabled, student receives an in-app/email notification whenever a new timetable version affecting their group is published
4. No explainability access (kept admin/faculty-facing only, per role scoping)

---

## 11. Version History & Rollback Flow

1. Admin → **Version History** tab: list of all `TimetableVersion` records (Draft/Published/Archived) with timestamps and generation stats
2. Click any archived version → view-only preview
3. **"Rollback to this version"** → confirmation modal (warns this creates a new PUBLISHED version copying the archived one, not a destructive overwrite) → confirm → new version published

---

## 12. Screen Inventory Summary

| Screen | Roles |
|---|---|
| Login | All |
| Admin Dashboard | Admin |
| Data Setup (Departments/Faculty/Subjects/Rooms/Groups) | Admin |
| Data Validation Report | Admin |
| Generation In Progress | Admin |
| Generation Result (success / infeasible) | Admin |
| Draft Timetable View | Admin |
| Constraint Conflict Report | Admin |
| Published Timetable View (master + filtered) | Admin, Coordinator, Faculty, Student |
| Slot Detail / Explainability Panel | Admin, Coordinator, Faculty |
| Department Dashboard | Coordinator |
| Change Request Form | Coordinator, Faculty (via shortcut) |
| Pending Changes / Notifications | Admin |
| Regeneration Diff View | Admin |
| Version History | Admin |
| My Timetable | Faculty |
| Class Timetable | Student |
| Export (PDF/Excel) modal | Admin, Coordinator, Faculty, Student (PDF only) |

---

## 13. Open Questions for Flow Refinement

- Should Coordinators be able to trigger regeneration directly for their own department, or should it always route through Admin approval (current assumption: Admin approval required, to prevent uncoordinated conflicting changes)?

## 14. Decisions Made

- **Student "Notify me of changes" toggle: included in v1.** Opt-in (off by default), triggers on new published `TimetableVersion` affecting the student's group. See Flow H.
