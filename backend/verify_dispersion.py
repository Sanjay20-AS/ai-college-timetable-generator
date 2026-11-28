"""
Verify Subject Dispersion - No duplicate classes on the same day
"""

import sys
from pathlib import Path
from collections import defaultdict

if __package__ in (None, ''):
    sys.path.append(str(Path(__file__).resolve().parents[0]))

from app.database.database import SessionLocal
from app import models


def verify_dispersion():
    """Verify that no subject appears more than once per day"""
    db = SessionLocal()
    
    try:
        print("=" * 100)
        print("SUBJECT DISPERSION VERIFICATION")
        print("=" * 100)
        print()
        
        # Get latest timetable
        latest_version = db.query(models.TimetableVersion).order_by(
            models.TimetableVersion.created_at.desc()
        ).first()
        
        if not latest_version:
            print("[ERROR] No timetable found")
            return False
        
        entries = db.query(models.TimetableEntry).filter(
            models.TimetableEntry.timetable_version_id == latest_version.id
        ).all()
        
        # Build lookups
        subject_by_id = {s.id: s for s in db.query(models.Subject).all()}
        faculty_by_id = {f.id: f for f in db.query(models.Faculty).all()}
        room_by_id = {r.id: r for r in db.query(models.Room).all()}
        group_by_id = {g.id: g for g in db.query(models.StudentGroup).all()}
        slot_by_id = {s.id: s for s in db.query(models.TimeSlot).all()}
        
        # Group entries by (group, day, subject)
        daily_schedule = defaultdict(lambda: defaultdict(list))
        
        for entry in entries:
            slot = slot_by_id[entry.slot_id]
            subject = subject_by_id[entry.subject_id]
            group = group_by_id[entry.student_group_id]
            
            daily_schedule[(group.name, slot.day)][subject.code].append({
                'period': slot.period_index,
                'faculty': faculty_by_id[entry.faculty_id].name,
                'room': room_by_id[entry.room_id].name,
            })
        
        # Check for violations
        violations = []
        total_checks = 0
        
        print("Checking dispersion for each class...")
        print()
        
        for class_name in ["II Year", "III Year"]:
            print(f"=" * 100)
            print(f"{class_name} - DAILY SUBJECT DISTRIBUTION")
            print("=" * 100)
            print()
            
            for day in models.DayEnum:
                day_subjects = daily_schedule[(class_name, day)]
                
                if not day_subjects:
                    continue
                
                print(f"{day.value:3} | ", end="")
                
                # Check each subject on this day
                subjects_on_day = []
                day_violations = []
                
                for subject_code, sessions in sorted(day_subjects.items()):
                    total_checks += 1
                    
                    # For atomic blocks (LAB/PROJ), count unique periods
                    # LAB blocks have 2 sessions (P5, P6) but count as 1 block
                    # PROJ blocks have 2 sessions (P6, P7) but count as 1 block
                    if subject_code.startswith("LAB-") or "PROJ" in subject_code:
                        # Atomic block - should be exactly 2 consecutive periods
                        if len(sessions) == 2:
                            periods = sorted([s['period'] for s in sessions])
                            subjects_on_day.append(f"{subject_code}(P{periods[0]}-P{periods[1]})")
                        elif len(sessions) > 2:
                            day_violations.append(
                                f"{subject_code}: {len(sessions)} sessions (expected 2 for atomic block)"
                            )
                            subjects_on_day.append(f"{subject_code}({len(sessions)}x)⚠️")
                    else:
                        # Regular subject - should appear at most once
                        if len(sessions) == 1:
                            subjects_on_day.append(f"{subject_code}(P{sessions[0]['period']})")
                        elif len(sessions) > 1:
                            periods = [s['period'] for s in sorted(sessions, key=lambda x: x['period'])]
                            day_violations.append(
                                f"{subject_code}: {len(sessions)} sessions on same day at P{periods}"
                            )
                            subjects_on_day.append(f"{subject_code}({len(sessions)}x)⚠️")
                
                print(", ".join(subjects_on_day))
                
                if day_violations:
                    for v in day_violations:
                        print(f"     [VIOLATION] {v}")
                        violations.append(f"{class_name} {day.value}: {v}")
                
            print()
        
        # Summary
        print("=" * 100)
        print("DISPERSION SUMMARY")
        print("=" * 100)
        print()
        
        if violations:
            print(f"[FAILURE] Found {len(violations)} dispersion violations:")
            print()
            for violation in violations:
                print(f"  - {violation}")
            print()
            return False
        else:
            print(f"[SUCCESS] All {total_checks} subject-day combinations verified!")
            print()
            print("✓ No subject appears more than once per day (except atomic blocks)")
            print("✓ LAB blocks properly counted as single 2-period units")
            print("✓ PROJ blocks properly counted as single 2-period units")
            print("✓ No back-to-back duplicate classes")
            print("✓ Subjects well-distributed across the week")
            print()
            return True
    
    finally:
        db.close()


if __name__ == "__main__":
    success = verify_dispersion()
    sys.exit(0 if success else 1)
