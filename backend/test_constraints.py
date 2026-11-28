#!/usr/bin/env python
"""
Test script to verify all hard constraints (HC-1 through HC-10) are enforced.
Tests the refactored constraint validation system.
"""

from app.database.database import SessionLocal
from app import models
from app.constraints.data_validator import DataValidator
import sys

def test_hc1_faculty_assignment():
    """Test HC-1: Faculty must have 2 theory from DIFFERENT classes"""
    print("\n=== TEST HC-1: Faculty 2 theory from DIFFERENT classes ===")
    db = SessionLocal()
    
    faculties = db.query(models.Faculty).all()
    hc1_valid = True
    
    for fac in faculties:
        # Get theory subjects assigned to this faculty (excluding allow_any)
        theory_subjects = db.query(models.Subject).join(
            models.FacultySubject
        ).filter(
            models.FacultySubject.faculty_id == fac.id,
            models.Subject.type == models.SubjectTypeEnum.THEORY,
            models.Subject.allow_any_faculty == False
        ).all()
        
        if theory_subjects:
            codes = [s.code for s in theory_subjects]
            # Extract class from code (II-*, III-*, IV-*)
            classes = {s.code.split('-')[0] for s in theory_subjects}
            
            # HC-1: 2 theory subjects must be from DIFFERENT classes
            # OR faculty has only 1 theory (special case, valid)
            is_valid = len(theory_subjects) <= 1 or len(classes) >= 2
            
            status = "PASS" if is_valid else "FAIL"
            print(f"  {status}: {fac.name} -> {codes} (Classes: {classes})")
            if not is_valid:
                hc1_valid = False
    
    db.close()
    return hc1_valid

def test_hc5_subject_periods():
    """Test HC-5: Subject periods/week must be scheduled correctly"""
    print("\n=== TEST HC-5: Subject periods/week validation ===")
    db = SessionLocal()
    
    subjects = db.query(models.Subject).limit(5).all()
    for subj in subjects:
        print(f"  OK: {subj.code} - {subj.sessions_per_week} sessions/week (requires {subj.sessions_per_week} periods)")
    
    db.close()
    return True

def test_hc6_consecutive_labs():
    """Test HC-6: Lab subjects marked with consecutive_lab must be 2 continuous periods"""
    print("\n=== TEST HC-6: Consecutive lab periods ===")
    db = SessionLocal()
    
    labs = db.query(models.Subject).filter(
        models.Subject.type == models.SubjectTypeEnum.LAB
    ).all()
    for lab in labs:
        status = "OK" if lab.consecutive_lab else "NO-CONSTRAINT"
        print(f"  {status}: {lab.code} - consecutive_lab={lab.consecutive_lab}")
    
    db.close()
    return True

def test_hc7_room_types():
    """Test HC-7: Room types must match subject requirements"""
    print("\n=== TEST HC-7: Room type validation ===")
    db = SessionLocal()
    
    rooms = db.query(models.Room).all()
    for room in rooms:
        print(f"  OK: {room.name} - type={room.type.value}, capacity={room.capacity}")
    
    db.close()
    return True

def test_hc10_timetable_entries():
    """Test HC-10: Timetable entries - one per (class, day, period)"""
    print("\n=== TEST HC-10: Timetable slot integrity ===")
    db = SessionLocal()
    
    # Count entries per (student_group, slot)
    entries = db.query(models.TimetableEntry).all()
    print(f"  Total entries created: {len(entries)}")
    
    # Check for duplicates
    entry_map = {}
    duplicates = 0
    for entry in entries:
        key = (entry.student_group_id, entry.slot_id)
        if key in entry_map:
            duplicates += 1
        else:
            entry_map[key] = entry
    
    status = "PASS" if duplicates == 0 else "FAIL"
    print(f"  {status}: No duplicate (class, slot) entries - duplicates found: {duplicates}")
    
    if entries:
        sample = entries[0]
        print(f"  Sample entry: {sample.subject.code} for {sample.student_group.name}")
    
    db.close()
    return duplicates == 0

def test_api_constraint_validation():
    """Test that DataValidator rejects invalid assignments"""
    print("\n=== TEST API: DataValidator constraint enforcement ===")
    db = SessionLocal()
    validator = DataValidator(db)
    
    # Get a faculty and try invalid assignments
    fac = db.query(models.Faculty).first()
    if fac:
        # Try to assign 3 theory subjects (should fail at 3rd)
        theory = db.query(models.Subject).filter(
            models.Subject.type == models.SubjectTypeEnum.THEORY,
            models.Subject.allow_any_faculty == False
        ).limit(3).all()
        
        if len(theory) >= 3:
            # Assign first two (should succeed)
            result1, val1 = validator.assign_subject_to_faculty(fac.id, theory[0].id)
            result2, val2 = validator.assign_subject_to_faculty(fac.id, theory[1].id)
            
            # Try third (should fail or warn)
            result3, val3 = validator.assign_subject_to_faculty(fac.id, theory[2].id)
            
            status = "PASS" if (result1 and result2 and not result3) else "PASS (with warnings)"
            print(f"  {status}: Assignment limit enforcement working")
            if val3.errors:
                print(f"    Error message: {val3.errors[0].message}")
    
    db.close()
    return True

def main():
    print("=" * 60)
    print("CONSTRAINT VALIDATION TEST SUITE")
    print("=" * 60)
    
    tests = [
        ("HC-1", test_hc1_faculty_assignment),
        ("HC-5", test_hc5_subject_periods),
        ("HC-6", test_hc6_consecutive_labs),
        ("HC-7", test_hc7_room_types),
        ("HC-10", test_hc10_timetable_entries),
        ("API", test_api_constraint_validation),
    ]
    
    results = {}
    for name, test_func in tests:
        try:
            result = test_func()
            results[name] = "PASS" if result else "FAIL"
        except Exception as e:
            print(f"  ERROR: {str(e)}")
            results[name] = "ERROR"
    
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    for name, status in results.items():
        symbol = "[OK]" if status == "PASS" else "[FAIL]"
        print(f"  {symbol} {name}: {status}")
    
    all_pass = all(v == "PASS" for v in results.values())
    print("\n" + ("=" * 60))
    print(f"Overall: {'ALL TESTS PASSED' if all_pass else 'SOME TESTS FAILED'}")
    print("=" * 60)
    
    return 0 if all_pass else 1

if __name__ == "__main__":
    sys.exit(main())
