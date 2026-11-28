# End-to-End Constraint System Test Guide

## Overview

This guide documents how the constraint system flows from the frontend UI through the backend solver, demonstrating complete end-to-end constraint integration.

## System Architecture

```
Frontend (React)
    ↓
EnhancedConstraintChanger Component
    ↓ (stores in localStorage)
AdminWorkspace.handleGenerate()
    ↓ (sends active constraints)
REST API: POST /timetable/generate
    ↓
Backend: _run_generation_job()
    ↓
TimetableScheduler.generate_timetable(ui_constraints)
    ↓
ConstraintConverter.convert()
    ↓ (splits into hard/soft)
HardConstraints → Applied to model.Add() constraints
SoftConstraints → Added to penalty_vars system
    ↓
CP-SAT Solver
    ↓
Feasible Timetable
```

## Test Scenarios

### Scenario 1: Faculty Unavailability (Hard Constraint)

**Objective**: Prevent faculty from being scheduled during unavailable periods.

#### Frontend Steps:
1. Open Admin → Generate tab
2. In "Constraint Changes" panel, click "Add Constraint"
3. Select "Faculty Unavailable"
4. Choose faculty: "Dr. Smith"
5. Select day: "MONDAY"
6. Select periods: [0, 1, 2] (morning slots)
7. Click "Add Constraint"
8. Constraint stored in localStorage

#### Backend Verification:
1. ConstraintConverter receives:
   ```python
   {
       'type': 'FACULTY_UNAVAILABLE',
       'enabled': True,
       'facultyId': 'smith-id',
       'day': 'MONDAY',
       'periods': [0, 1, 2]
   }
   ```

2. Converts to HardConstraint:
   ```python
   HardConstraint(
       type='FACULTY_UNAVAILABLE',
       parameters={
           'faculty_id': 'smith-id',
           'day': 'MONDAY',
           'periods': [0, 1, 2]
       }
   )
   ```

3. TimetableScheduler._apply_hard_constraint() enforces:
   ```python
   # For all slots matching MONDAY periods 0-2:
   model.Add(assignment_var == 0)  # Prevent assignment
   ```

#### Expected Result:
- Dr. Smith has NO classes on Monday morning (periods 0-2)
- System respects constraint as hard (must not be violated)
- Solver still finds feasible solution with other faculty

#### Test Assertion:
```python
# Query generated timetable entries
entries = db.query(TimetableEntry).filter(
    TimetableEntry.faculty_id == smith_id,
    TimetableEntry.slot.day == 'MONDAY',
    TimetableEntry.slot.period_index.in_([0, 1, 2])
).all()
assert len(entries) == 0  # No entries in unavailable slots
```

---

### Scenario 2: Faculty Morning Preference (Soft Constraint)

**Objective**: Encourage faculty to teach morning classes while still allowing afternoon if necessary.

#### Frontend Steps:
1. Open Admin → Generate tab
2. Click "Add Constraint"
3. Select "Faculty Morning Preference"
4. Choose faculty: "Dr. Johnson"
5. Select priority: "HIGH"
6. Click "Add Constraint"

#### Backend Verification:
1. ConverterConstraint receives constraint
2. Converts to SoftConstraint with weight 8 (HIGH)
3. TimetableScheduler._apply_soft_constraint() adds penalty:
   ```python
   # For each afternoon slot (period >= 6):
   penalty_var = model.NewBoolVar(...)
   model.Add(penalty_var <= assignment_var)
   penalty_vars.append(penalty_var)
   penalty_weights.append(8)  # HIGH weight
   ```

#### Expected Result:
- Dr. Johnson PREFERS morning classes
- If possible, solver schedules Dr. Johnson in morning
- If necessary (to maintain feasibility), solver allows afternoon
- Solver optimizes to minimize afternoon classes for Dr. Johnson

#### Test Assertion:
```python
# Count morning vs afternoon classes
entries = db.query(TimetableEntry).filter(
    TimetableEntry.faculty_id == johnson_id
).all()
morning_count = sum(1 for e in entries if e.slot.period_index < 6)
afternoon_count = sum(1 for e in entries if e.slot.period_index >= 6)
assert morning_count > afternoon_count  # More morning than afternoon
```

---

### Scenario 3: Student Minimize Gaps (Soft Constraint)

**Objective**: Group student classes together to minimize free periods.

#### Frontend Steps:
1. Open Admin → Generate tab
2. Click "Add Constraint"
3. Select "Student Minimize Gaps"
4. Choose group: "CSE-3A"
5. Select priority: "MEDIUM"
6. Click "Add Constraint"

#### Backend Verification:
1. Converter creates SoftConstraint with weight 5 (MEDIUM)
2. _apply_soft_constraint() adds penalty for gaps:
   ```python
   # For each internal gap (class before, free now, class after):
   gap = model.NewBoolVar(...)
   model.Add(gap <= prev_present + next_present + 1 - current_present - 2)
   penalty_vars.append(gap)
   penalty_weights.append(5)  # MEDIUM weight
   ```

#### Expected Result:
- CSE-3A has fewer free periods between classes
- Classes are clustered together when possible
- Timetable is more compact for this group

#### Test Assertion:
```python
# Calculate gap percentage
entries = db.query(TimetableEntry).filter(
    TimetableEntry.student_group_id == group_id
).all()
gaps = count_internal_gaps(entries)  # Count free periods between classes
assert gaps < baseline_gaps  # Fewer gaps than without constraint
```

---

### Scenario 4: Room Unavailability (Hard Constraint)

**Objective**: Prevent room from being booked during maintenance/cleaning.

#### Frontend Steps:
1. Open Admin → Generate tab
2. Click "Add Constraint"
3. Select "Room Unavailable"
4. Choose room: "Lab-101"
5. Select day: "FRIDAY"
6. Select periods: [7, 8] (last two periods)
7. Click "Add Constraint"

#### Backend Verification:
1. Converts to HardConstraint
2. _apply_hard_constraint() blocks assignment:
   ```python
   # For Friday periods 7-8:
   model.Add(assignment_var == 0)  # No classes in Lab-101
   ```

#### Expected Result:
- Lab-101 is NOT used on Friday afternoons
- All classes needing Lab-101 are scheduled other times
- Solver finds alternative times/rooms

#### Test Assertion:
```python
entries = db.query(TimetableEntry).filter(
    TimetableEntry.room_id == lab_101_id,
    TimetableEntry.slot.day == 'FRIDAY',
    TimetableEntry.slot.period_index.in_([7, 8])
).all()
assert len(entries) == 0  # No bookings during maintenance
```

---

### Scenario 5: Multiple Constraints (Mixed Hard & Soft)

**Objective**: Demonstrate system handling multiple constraints simultaneously.

#### Setup:
1. Add hard constraint: Faculty-1 unavailable Monday
2. Add soft constraint: Faculty-1 morning preference (HIGH)
3. Add soft constraint: Student group minimize gaps (MEDIUM)
4. Add hard constraint: Room-2 unavailable Friday afternoon
5. Add soft constraint: Compact timetable (MEDIUM)

#### Backend Processing:
1. Converter separates:
   - Hard: [Faculty unavailable, Room unavailable]
   - Soft: [Faculty morning pref, Student gaps, Global compact]

2. Solver applies:
   - Hard constraints first (enforce feasibility)
   - Soft constraints as penalties (optimize quality)

#### Expected Result:
- ALL hard constraints respected (no violations possible)
- MOST soft constraints satisfied (optimized within feasible region)
- Timetable changes noticeably from unconstrained baseline

#### Test Assertion:
```python
# Verify hard constraints respected
assert faculty_1_monday_classes == 0
assert room_2_friday_afternoon_classes == 0

# Verify soft constraint influence
assert faculty_1_morning_classes > faculty_1_afternoon_classes
assert student_group_gaps_count < baseline_gaps
assert timetable_compactness > baseline_compactness
```

---

## Running the Tests

### Backend Tests:

```bash
# Test constraint converter only
python -m pytest backend/tests/test_constraint_converter.py -v

# Test integration flow
python -m pytest backend/tests/test_constraint_integration.py -v

# Test all constraint-related tests
python -m pytest backend/tests/ -k constraint -v
```

### Frontend Tests:

```bash
# Test validator utility
npm run test -- src/utils/__tests__/constraintValidator.test.ts

# Test all frontend constraint tests
npm run test -- --grep="constraint"
```

---

## Debugging Constraint Application

### Check Converter Output:

```python
from app.constraints import ConstraintConverter

converter = ConstraintConverter()
result = converter.convert(ui_constraints)

print(f"Hard constraints: {len(result.hard_constraints)}")
for hc in result.hard_constraints:
    print(f"  - {hc.type}: {hc.parameters}")

print(f"Soft constraints: {len(result.soft_constraints)}")
for sc in result.soft_constraints:
    print(f"  - {sc.type} (weight={sc.weight}): {sc.parameters}")

print(f"Warnings: {result.warnings}")
print(f"Errors: {result.errors}")
```

### Check Solver Diagnostics:

```python
# In solver result
result = scheduler.generate_timetable(ui_constraints=constraints)

print(f"Status: {result.status}")
print(f"Diagnostics:")
for msg in result.summary.get('diagnostics', {}).get('blockers', []):
    print(f"  BLOCKER: {msg}")
for msg in result.summary.get('diagnostics', {}).get('warnings', []):
    print(f"  WARNING: {msg}")
```

---

## Constraint Weights and Priorities

| Priority | Weight | Effect |
|----------|--------|--------|
| LOW | 2 | Minimal influence on optimization |
| MEDIUM | 5 | Moderate influence |
| HIGH | 8 | Strong influence on final schedule |

---

## Validation Rules

### Hard Constraints (MUST be satisfied):
- Faculty cannot teach during leave periods
- Faculty cannot teach during unavailable slots
- Rooms cannot be booked during maintenance
- Student groups cannot exceed max classes/day
- Faculty cannot exceed max classes/day

### Soft Constraints (SHOULD be satisfied):
- Faculty prefer morning/afternoon teaching
- Students prefer compact schedules (no gaps)
- Faculty prefer consecutive classes
- Subjects have time preferences
- Global optimization for compactness and balance

---

## Common Issues & Solutions

### Issue: Constraint not applied
**Cause**: Constraint disabled in localStorage
**Solution**: Ensure `enabled: true` in constraint object

### Issue: Hard constraint causes infeasibility
**Cause**: Too many conflicting hard constraints
**Solution**: Reduce number of hard constraints, convert to soft

### Issue: Soft constraint not visible in output
**Cause**: Constraint outweighed by other penalties
**Solution**: Increase priority (weight) of target constraint

### Issue: Timetable doesn't change with constraints
**Cause**: Constraints too weak or conflicts with existing solution
**Solution**: Review solver diagnostics, verify constraint conversion

---

## Summary

The constraint system provides a complete pipeline from UI to solver:

1. **Frontend**: User creates constraints via EnhancedConstraintChanger
2. **Storage**: Constraints persisted to localStorage
3. **Submission**: Active constraints sent to /timetable/generate
4. **Conversion**: ConstraintConverter translates UI → solver format
5. **Application**: Hard/soft constraints applied to CP-SAT model
6. **Solving**: CP-SAT respects hard constraints, optimizes soft
7. **Verification**: Test assertions confirm constraint compliance

This end-to-end flow ensures user-defined constraints directly influence timetable generation, making the system behave like a real AI scheduler.
