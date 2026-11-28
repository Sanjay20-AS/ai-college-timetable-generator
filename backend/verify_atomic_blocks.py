"""
Verify Atomic Block Continuity for LAB and PROJ subjects
"""

import sys
from pathlib import Path
from collections import defaultdict

if __package__ in (None, ''):
    sys.path.append(str(Path(__file__).resolve().parents[0]))

from app.database.database import SessionLocal
from app import models


def verify_atomic_blocks():
    """Verify LAB (P5-P6) and PROJ (P6-P7) atomic blocks"""
    db = SessionLocal()
    
    try:
        print("=" * 100)
        print("ATOMIC BLOCK VERIFICATION: LAB (P5-P6) & PROJ (P6-P7)")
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
        schedule = defaultdict(list)
        for entry in entries:
            slot = slot_by_id[entry.slot_id]
            subject = subject_by_id[entry.subject_id]
            group = group_by_id[entry.student_group_id]
            
            schedule[(group.name, slot.day, subject.code)].append({
                'period': slot.period_index,
                'faculty': faculty_by_id[entry.faculty_id],
                'room': room_by_id[entry.room_id],
                'subject': subject,
            })
        
        # Verify LAB blocks (P5-P6)
        print("=" * 100)
        print("LAB ATOMIC BLOCKS (P5-P6)")
        print("=" * 100)
        print()
        
        lab_violations = []
        lab_blocks = 0
        
        for (group_name, day, subject_code), sessions in schedule.items():
            if not subject_code.startswith("LAB-"):
                continue
            
            if len(sessions) != 2:
                lab_violations.append(f"{group_name} {day.value} {subject_code}: {len(sessions)} periods (expected 2)")
                continue
            
            # Sort by period
            sessions = sorted(sessions, key=lambda x: x['period'])
            
            # Check P5-P6 continuity
            if sessions[0]['period'] != 5 or sessions[1]['period'] != 6:
                lab_violations.append(
                    f"{group_name} {day.value} {subject_code}: Periods {sessions[0]['period']}-{sessions[1]['period']} "
                    f"(expected P5-P6)"
                )
                continue
            
            # Check same faculty
            if sessions[0]['faculty'].id != sessions[1]['faculty'].id:
                lab_violations.append(
                    f"{group_name} {day.value} {subject_code}: Faculty switch "
                    f"P5={sessions[0]['faculty'].name} → P6={sessions[1]['faculty'].name}"
                )
                continue
            
            # Check same room
            if sessions[0]['room'].id != sessions[1]['room'].id:
                lab_violations.append(
                    f"{group_name} {day.value} {subject_code}: Room switch "
                    f"P5={sessions[0]['room'].name} → P6={sessions[1]['room'].name}"
                )
                continue
            
            # Valid block
            lab_blocks += 1
            print(f"[OK] {group_name:10} {day.value:3} {subject_code:15} P5-P6 "
                  f"{sessions[0]['faculty'].name:25} {sessions[0]['room'].name}")
        
        if lab_violations:
            print("\n[ERROR] LAB block violations:")
            for violation in lab_violations:
                print(f"  - {violation}")
        else:
            print(f"\n[SUCCESS] All {lab_blocks} LAB blocks are properly atomic (P5-P6, same faculty & room)")
        
        # Verify PROJ blocks (P6-P7)
        print("\n" + "=" * 100)
        print("MINI PROJECT ATOMIC BLOCKS (P6-P7)")
        print("=" * 100)
        print()
        
        proj_violations = []
        proj_blocks = 0
        
        for (group_name, day, subject_code), sessions in schedule.items():
            if "PROJ" not in subject_code:
                continue
            
            if len(sessions) != 2:
                proj_violations.append(f"{group_name} {day.value} {subject_code}: {len(sessions)} periods (expected 2)")
                continue
            
            # Sort by period
            sessions = sorted(sessions, key=lambda x: x['period'])
            
            # Check P6-P7 continuity
            if sessions[0]['period'] != 6 or sessions[1]['period'] != 7:
                proj_violations.append(
                    f"{group_name} {day.value} {subject_code}: Periods {sessions[0]['period']}-{sessions[1]['period']} "
                    f"(expected P6-P7)"
                )
                continue
            
            # Check same faculty
            if sessions[0]['faculty'].id != sessions[1]['faculty'].id:
                proj_violations.append(
                    f"{group_name} {day.value} {subject_code}: Faculty switch "
                    f"P6={sessions[0]['faculty'].name} → P7={sessions[1]['faculty'].name}"
                )
                continue
            
            # Check same room
            if sessions[0]['room'].id != sessions[1]['room'].id:
                proj_violations.append(
                    f"{group_name} {day.value} {subject_code}: Room switch "
                    f"P6={sessions[0]['room'].name} → P7={sessions[1]['room'].name}"
                )
                continue
            
            # Valid block
            proj_blocks += 1
            print(f"[OK] {group_name:10} {day.value:3} {subject_code:15} P6-P7 "
                  f"{sessions[0]['faculty'].name:25} {sessions[0]['room'].name}")
        
        if proj_violations:
            print("\n[ERROR] PROJ block violations:")
            for violation in proj_violations:
                print(f"  - {violation}")
        else:
            print(f"\n[SUCCESS] All {proj_blocks} MINI PROJECT blocks are properly atomic (P6-P7, same faculty & room)")
        
        # Verify APT flexibility
        print("\n" + "=" * 100)
        print("APTITUDE (APT) FLEXIBILITY CHECK")
        print("=" * 100)
        print()
        
        apt_sessions = []
        for (group_name, day, subject_code), sessions in schedule.items():
            if "APT" not in subject_code:
                continue
            
            for session in sessions:
                apt_sessions.append({
                    'group': group_name,
                    'day': day.value,
                    'period': session['period'],
                    'subject': subject_code,
                    'faculty': session['faculty'].name,
                    'room': session['room'].name,
                })
        
        apt_sessions = sorted(apt_sessions, key=lambda x: (x['group'], x['day'], x['period']))
        
        periods_used = set(s['period'] for s in apt_sessions)
        
        print(f"Total APT sessions: {len(apt_sessions)}")
        print(f"Periods used: {sorted(periods_used)}")
        print()
        
        for session in apt_sessions:
            print(f"  {session['group']:10} {session['day']:3} P{session['period']} "
                  f"{session['subject']:15} {session['faculty']:25} {session['room']}")
        
        if len(periods_used) > 2:
            print(f"\n[SUCCESS] APT is flexible - scheduled across {len(periods_used)} different periods")
        else:
            print(f"\n[INFO] APT scheduled across {len(periods_used)} periods (could be more flexible)")
        
        # Summary
        print("\n" + "=" * 100)
        print("SUMMARY")
        print("=" * 100)
        print()
        
        total_violations = len(lab_violations) + len(proj_violations)
        
        if total_violations == 0:
            print(f"[SUCCESS] All atomic blocks verified:")
            print(f"  - {lab_blocks} LAB blocks (P5-P6) ✓")
            print(f"  - {proj_blocks} MINI PROJECT blocks (P6-P7) ✓")
            print(f"  - {len(apt_sessions)} APT sessions (flexible) ✓")
            return True
        else:
            print(f"[FAILURE] {total_violations} violations detected")
            print(f"  - LAB violations: {len(lab_violations)}")
            print(f"  - PROJ violations: {len(proj_violations)}")
            return False
    
    finally:
        db.close()


if __name__ == "__main__":
    success = verify_atomic_blocks()
    sys.exit(0 if success else 1)
