# Manual Testing Guide: Constraint System

## Quick Start Manual Test

### Prerequisites
- Backend running on localhost:8000
- Frontend running on localhost:5173
- Database seeded with sample data
- Sample users: admin@college.edu, coordinator@college.edu

### Test Scenario 1: Add Faculty Morning Preference (5 minutes)

#### Setup
1. Open http://localhost:5173 in browser
2. Login as `admin@college.edu` / password
3. Navigate to "Generate" tab

#### Steps
1. Scroll down to "Constraint Changes" panel
2. Click "+ Add Constraint"
3. Select constraint type: "Faculty Morning Preference"
4. Select a faculty member (e.g., "Dr. Smith")
5. Select priority: "HIGH"
6. Click "Add Constraint"
7. Verify constraint appears in list with enabled checkbox

#### Expected Behavior
- Constraint added to constraint list
- Constraint persists if you refresh page (localStorage)
- Generate button is now active (if data is valid)

#### Verification Steps
1. Open browser DevTools → Application → Storage → localStorage
2. Look for key: `timetable-constraints`
3. Value should contain constraint with type: "FACULTY_MORNING_PREFERENCE"
4. Faculty ID should match selected faculty

---

### Test Scenario 2: Generate with Constraint (10 minutes)

#### Prerequisites
- Have at least one active constraint (from Scenario 1)
- Faculty, subjects, rooms, groups, timeslots are configured

#### Steps
1. Click "Generate Timetable" button
2. Watch elapsed time counter
3. Status should show "queued" → "running" → "completed"
4. After ~2-10 seconds, tab switches to "Timetable"
5. View generated schedule

#### Verification
1. Navigate to "Timetable" tab
2. Filter timetable by faculty (select "Dr. Smith" if added morning preference)
3. Count classes:
   - Morning classes (periods 0-5): Should be > 50% of total
   - Afternoon classes (periods 6+): Should be < 50% of total
4. Without constraint (regenerate), distribution should be more random

#### Network Verification
1. Open DevTools → Network tab
2. Trigger "Generate Timetable"
3. Look for POST request to `/timetable/generate`
4. Request body should contain:
   ```json
   {
     "timeout_seconds": 120,
     "prefer_partial": false,
     "constraints": [
       {
         "type": "FACULTY_MORNING_PREFERENCE",
         "enabled": true,
         "priority": "HIGH",
         "facultyId": "..."
       }
     ]
   }
   ```

---

### Test Scenario 3: Faculty Unavailability (Hard Constraint) (10 minutes)

#### Steps
1. Click "+ Add Constraint"
2. Select "Faculty Unavailable"
3. Select faculty: "Dr. Johnson"
4. Select day: "MONDAY"
5. Select periods: [0, 1, 2] (morning)
6. Click "Add Constraint"
7. Click "Generate Timetable"
8. Wait for completion

#### Verification
1. In generated timetable, filter for "Dr. Johnson"
2. Check MONDAY row
3. Should have NO classes in periods 0, 1, 2
4. Periods 3-8 may have classes
5. Other days may have any periods

#### Database Verification (SQL)
```sql
SELECT te.id, te.faculty_id, ts.day, ts.period_index
FROM timetable_entries te
JOIN time_slots ts ON te.slot_id = ts.id
WHERE te.faculty_id = 'johnson-uuid'
AND ts.day = 'MONDAY'
AND ts.period_index IN (0, 1, 2);
-- Should return: 0 rows
```

---

### Test Scenario 4: Conflicting Constraints Warning (5 minutes)

#### Steps
1. Click "+ Add Constraint"
2. Select "Student Free First Period"
3. Select group: "CSE-3A"
4. Priority: "MEDIUM"
5. Click "Add Constraint"
6. Click "+ Add Constraint" again
7. Select "Student Free Last Period"
8. Select group: "CSE-3A" (SAME GROUP)
9. Notice yellow warning box appears before clicking "Add"
10. Click "Add Constraint" anyway
11. View constraint list

#### Expected Behavior
- Yellow warning alert shows before adding second constraint
- Warning text: "Warning: This group will have both first and last periods free..."
- Both constraints appear in list (warnings don't block)
- Generate still works

#### Verification
1. Look at constraint list - both constraints shown
2. In timetable after generation:
   - CSE-3A should have no class in first period (period 0)
   - CSE-3A should have no class in last period (period 8 or max)
   - This reduces available time for all classes

---

### Test Scenario 5: Disable/Enable Constraint Toggle (5 minutes)

#### Steps
1. Have at least 2 constraints added
2. Generate timetable - note the result
3. Disable one constraint by unchecking its checkbox
4. Generate timetable again
5. Compare results

#### Expected Behavior
- Disabled constraint not sent to backend
- Enabled constraint still sent
- Second generation should differ from first
- Disabled constraint doesn't influence schedule

#### Verification
1. DevTools → Network → POST /timetable/generate
2. Compare constraints in request body between generations
3. Disabled constraint should NOT appear in second request

---

### Test Scenario 6: Edit Constraint (5 minutes)

#### Steps
1. Have constraint in list
2. Click "Edit" button on constraint (pencil icon)
3. Change priority: "MEDIUM" → "HIGH"
4. Click "Update Constraint"
5. View updated constraint in list
6. Generate timetable

#### Expected Behavior
- Constraint list updates immediately
- New priority visible
- localStorage updated
- Constraint with higher weight influences schedule more

---

### Test Scenario 7: Delete Constraint (5 minutes)

#### Steps
1. Have constraint in list
2. Click "Delete" button (trash icon)
3. Confirm deletion in modal
4. View updated list

#### Expected Behavior
- Constraint disappears from list
- localStorage updated
- Next generation won't include deleted constraint

#### Verification
```javascript
// In browser console:
JSON.parse(localStorage.getItem('timetable-constraints')).length
// Should be one less than before
```

---

### Test Scenario 8: Global Optimization Constraint (10 minutes)

#### Steps
1. Click "+ Add Constraint"
2. Select "Compact Timetable"
3. Weight: 7 (or default)
4. Click "Add Constraint"
5. Generate without constraint - note schedule
6. Clear all constraints (delete this one)
7. Add the constraint again
8. Generate - compare schedules

#### Expected Behavior
- With compact timetable constraint:
  - Classes are more clustered
  - Fewer gaps between sessions
  - Timetable is more compact
- Without constraint:
  - Classes more spread throughout week
  - More gaps possible

#### Visual Verification
- Look at timetable grid
- Count "clusters" of classes (consecutive periods with classes)
- With constraint: fewer, larger clusters
- Without constraint: more distributed

---

### Test Scenario 9: Error Handling - Missing Required Field (5 minutes)

#### Steps
1. Click "+ Add Constraint"
2. Select "Faculty Leave"
3. Leave Faculty ID empty
4. Try to click "Add Constraint"

#### Expected Behavior
- Button disabled or form prevents submission
- Red error message: "Faculty is required"
- Constraint not added

---

### Test Scenario 10: Persistence Across Page Refresh (2 minutes)

#### Steps
1. Add several constraints
2. Refresh page (Ctrl+R or F5)
3. View "Generate" tab

#### Expected Behavior
- All constraints still present
- Enabled/disabled state preserved
- Order preserved
- localStorage verified in DevTools

---

## Advanced Testing

### Performance Test
**Objective**: Verify system handles many constraints efficiently

#### Steps
1. Add 10+ constraints
2. Generate timetable
3. Time the generation (watch elapsed counter)

#### Expected Behavior
- Generation completes in reasonable time (< 2 minutes)
- No UI freezing
- Solver status updates regularly

---

### Stress Test: Maximum Constraints
**Objective**: Verify infeasibility handling with too many hard constraints

#### Setup
1. Add hard constraints that conflict:
   - Faculty-1: Unavailable Monday
   - Faculty-1: Unavailable Tuesday
   - Faculty-1: Unavailable Wednesday
   - Faculty-1: Unavailable Thursday
   - Faculty-1: Max 1 class/day
   - Subject-1: 5 sessions/week required

#### Expected Behavior
- Solver attempts to find feasible solution
- If infeasible: returns GREEDY or PARTIAL solution
- Error message displayed: "Could not find feasible assignment"
- Diagnostics show constraint conflicts

---

## Backend Testing (Manual)

### Test Constraint Converter Directly

```python
from app.constraints import ConstraintConverter

converter = ConstraintConverter()

ui_constraints = [
    {
        'type': 'FACULTY_LEAVE',
        'enabled': True,
        'facultyId': 'fac-1',
        'startDate': '2025-02-01',
        'endDate': '2025-02-05'
    },
    {
        'type': 'FACULTY_MORNING_PREFERENCE',
        'enabled': True,
        'priority': 'HIGH',
        'facultyId': 'fac-2'
    }
]

result = converter.convert(ui_constraints)

print(f"Hard constraints: {len(result.hard_constraints)}")
for hc in result.hard_constraints:
    print(f"  {hc.type}: {hc.parameters}")

print(f"Soft constraints: {len(result.soft_constraints)}")
for sc in result.soft_constraints:
    print(f"  {sc.type} (weight={sc.weight}): {sc.parameters}")
```

**Expected Output**:
```
Hard constraints: 1
  FACULTY_LEAVE: {'faculty_id': 'fac-1', 'start_date': '2025-02-01', 'end_date': '2025-02-05'}
Soft constraints: 1
  FACULTY_MORNING_PREFERENCE (weight=8): {'faculty_id': 'fac-2'}
```

---

### Test API Endpoint Directly

```bash
curl -X POST http://localhost:8000/timetable/generate \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{
    "timeout_seconds": 60,
    "prefer_partial": false,
    "constraints": [
      {
        "type": "FACULTY_MORNING_PREFERENCE",
        "enabled": true,
        "priority": "HIGH",
        "facultyId": "fac-1"
      }
    ]
  }'
```

**Expected Response**:
```json
{
  "job_id": "uuid",
  "status": "queued",
  "message": "Generation job queued"
}
```

Then poll status:
```bash
curl http://localhost:8000/timetable/status/{job_id} \
  -H "Authorization: Bearer <token>"
```

---

## Debugging Checklist

- [ ] Constraints appear in localStorage after adding
- [ ] Constraints persisted after page refresh
- [ ] Disabled constraints don't appear in API request
- [ ] Enabled constraints in API request
- [ ] Backend receives constraints in job
- [ ] ConstraintConverter processes without errors
- [ ] Hard constraints prevent assignments
- [ ] Soft constraints influence objective function
- [ ] Generated timetable respects all hard constraints
- [ ] Generated timetable optimizes soft constraints
- [ ] Multiple constraints applied together
- [ ] Priority weighting works (HIGH > MEDIUM > LOW)
- [ ] Validation prevents invalid constraints
- [ ] Conflicts detected before adding
- [ ] Duplicates detected and prevented

---

## Common Issues & Troubleshooting

### Issue: Constraint added but doesn't affect timetable
**Solution**:
1. Verify constraint enabled (checkbox checked)
2. Check localStorage has constraint
3. Check API request includes constraint
4. Verify constraint converted properly (check backend logs)

### Issue: "Cannot find module 'vitest'"
**Solution**: Test files are development-only. Don't affect production build.

### Issue: Hard constraint causes solver to fail
**Solution**: Too many conflicting hard constraints make problem infeasible. Reduce hard constraints or convert some to soft.

### Issue: Soft constraint not visible in schedule
**Solution**: Constraint weight too low. Increase priority or check other constraints override it.

---

## Test Report Template

```markdown
# Constraint System Test Report

Date: ____
Tester: ____
Build: [frontend commit] / [backend commit]

## Test Results

| Scenario | Status | Notes |
|----------|--------|-------|
| Add Constraint | ✓/✗ | |
| Generate with Constraint | ✓/✗ | |
| Faculty Unavailable | ✓/✗ | |
| Conflict Warning | ✓/✗ | |
| Toggle Enable/Disable | ✓/✗ | |
| Edit Constraint | ✓/✗ | |
| Delete Constraint | ✓/✗ | |
| Global Optimization | ✓/✗ | |
| Error Handling | ✓/✗ | |
| Persistence | ✓/✗ | |

## Issues Found
- [ ] (none)
- [ ] Issue 1: Description
- [ ] Issue 2: Description

## Sign-off
Testing completed: ___________
Approved for production: ___________
```

---

## Conclusion

This manual testing guide covers all major functionality of the constraint system. For automated testing, see test files in `backend/tests/` and `frontend/tests/`.
