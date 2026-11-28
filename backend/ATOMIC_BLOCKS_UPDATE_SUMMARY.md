# Atomic Block Implementation Update Summary

## Date: October 28, 2026

## Changes Implemented

### 1. **Atomic Mini Project Blocks (P6-P7)**
- Added atomic block logic for Mini Project (PROJ) subjects
- Single Boolean variable represents both P6 and P7 together
- Guarantees same faculty and room for entire 2-hour block
- Subject codes: `FILL2-PROJ` (II Year), `FILL3-PROJ` (III Year)

### 2. **Flexible Aptitude Scheduling**
- Removed hard timing constraints for APT subjects
- APT sessions can now be scheduled across any period (P1-P7)
- Subject codes: `FILL2-APT` (II Year), `FILL3-APT` (III Year)

### 3. **Maintained LAB Atomic Blocks**
- Lab subjects remain as atomic P5-P6 blocks
- 6 total lab blocks across both years
- Subject codes: `LAB-DSA`, `LAB-OOP`, `LAB-OS` (II Year)
- Subject codes: `LAB-DBMS`, `LAB-WEB`, `LAB-CN` (III Year)

## Technical Implementation

### File: `backend/app/scheduler/engine_new.py`

#### Atomic Block Creation Logic
```python
# PROJ BLOCK variables (P6-P7 together)
for subject_id in subjects_by_group.get(group.id, []):
    subject = subject_by_id[subject_id]
    
    if "PROJ" in subject.code:
        # Create ONE variable for BOTH P6 and P7
        var = model.NewBoolVar(f"PROJ_...")
        
        # Store BOTH keys pointing to SAME variable
        key_p6 = (subject_id, fac_id, room_id, group.id, day, 6)
        key_p7 = (subject_id, fac_id, room_id, group.id, day, 7)
        assignment_vars[key_p6] = var
        assignment_vars[key_p7] = var
        atomic_block_vars[key_p6] = True
        atomic_block_vars[key_p7] = True
```

#### Quota Adjustment
```python
# For PROJ subjects, count unique variables (each block = 2 sessions)
if subject.type == models.SubjectTypeEnum.LAB or "PROJ" in subject.code:
    unique_vars = list(set(subject_vars))
    model.Add(sum(unique_vars) == subject.sessions_per_week // 2)
```

#### APT Flexibility
- Removed: `if subject.code == "FILL-APT" and period not in (1, 2): continue`
- APT now treated as regular single-period subject

## Verification Results

### ✅ All Atomic Blocks Verified

#### LAB Blocks (6 total)
| Class | Day | Subject | Periods | Faculty | Room |
|-------|-----|---------|---------|---------|------|
| II Year | TUE | LAB-OS | P5-P6 | Mrs. N Suganya | Lab-03 |
| II Year | THU | LAB-OOP | P5-P6 | Mrs. N Suganya | Lab-02 |
| II Year | SAT | LAB-DSA | P5-P6 | Dr. Prabhu T N | Lab-02 |
| III Year | WED | LAB-WEB | P5-P6 | Mrs. N Suganya | Lab-04 |
| III Year | THU | LAB-CN | P5-P6 | Mrs. N Jeevitha | Lab-03 |
| III Year | SAT | LAB-DBMS | P5-P6 | Mr. RAGUNATH D | Lab-01 |

#### PROJ Blocks (2 total)
| Class | Day | Subject | Periods | Faculty | Room |
|-------|-----|---------|---------|---------|------|
| II Year | FRI | FILL2-PROJ | **P6-P7** | Mrs. JANANI B | Lab-04 |
| III Year | FRI | FILL3-PROJ | **P6-P7** | Mr. RAGUNATH D | Lab-01 |

**✓ No faculty switches mid-block**  
**✓ No room switches mid-block**  
**✓ Continuous 2-hour sessions**

#### APT Flexibility (6 sessions)
| Class | Day | Period | Faculty | Room |
|-------|-----|--------|---------|------|
| II Year | TUE | P3 | Dr. Prabhu T N | LH-08 |
| II Year | WED | P4 | Mrs. Praveena R | LH-04 |
| II Year | FRI | P5 | Dr. Prabhu T N | LH-02 |
| III Year | TUE | P4 | Dr. Gopalakrishnan K | LH-08 |
| III Year | TUE | P5 | Dr. Gopalakrishnan K | LH-01 |
| III Year | TUE | P6 | Dr. Gopalakrishnan K | LH-02 |

**✓ Scheduled across 4 different periods (P3, P4, P5, P6)**  
**✓ No longer restricted to P1-P2**

## Solver Performance

- **Status**: OPTIMAL
- **Generation Time**: 231.7 seconds
- **Variables**: 64,692
- **Total Entries**: 84 (42 II Year + 42 III Year)
- **Timeout**: 240 seconds
- **Faculty Workload**: 4-12 hours/week (max=13)

## Faculty Cross-Booking Verification

✅ **Zero faculty collisions** detected between II Year and III Year  
✅ All 9 faculty members have conflict-free schedules  
✅ Total of 84 teaching hours properly distributed

## Key Benefits

### 1. **Mini Project Continuity**
- Students no longer switch rooms or instructors mid-project session
- 2-hour afternoon blocks (P6-P7) provide uninterrupted work time
- Proper lab environment (not lecture halls) maintained throughout

### 2. **Aptitude Flexibility**
- APT sessions distributed across multiple periods for better balance
- No artificial morning-only constraint
- Solver has more freedom to optimize overall schedule

### 3. **Structural Guarantees**
- Atomic blocks enforced at model level (not post-processing)
- Impossible to generate invalid broken blocks
- Same approach for LAB and PROJ ensures consistency

## Files Modified

1. `backend/app/scheduler/engine_new.py` - Main solver implementation
2. `backend/verify_atomic_blocks.py` - New verification script (created)
3. `backend/ATOMIC_BLOCKS_UPDATE_SUMMARY.md` - This documentation (created)

## Backup Created

- `backend/app/scheduler/engine_new.py.backup_before_proj_atomic`

## Commands to Verify

```powershell
# Generate new timetable
cd backend
python seed.py

# Verify atomic blocks
python verify_atomic_blocks.py

# Check faculty overlaps
python verify_overlap.py

# View full timetable
python view_timetable.py
```

## Conclusion

✅ **Mini Projects now occupy clean, continuous P6-P7 afternoon lab blocks**  
✅ **Aptitude sessions are flexible across all periods**  
✅ **Lab blocks remain atomic at P5-P6**  
✅ **Zero faculty double-booking violations**  
✅ **Optimal solution generated in 231.7 seconds**

All requirements successfully implemented and verified!
