"""
Faculty Cross-Booking Verification Script
Audits the database for faculty scheduling conflicts between II Year and III Year
"""

import sys
from pathlib import Path
from collections import defaultdict

if __package__ in (None, ''):
    sys.path.append(str(Path(__file__).resolve().parents[0]))

from app.database.database import SessionLocal
from app import models
from sqlalchemy.orm import Session


def verify_faculty_overlap():
    """
    Verify that no faculty member is double-booked between II Year and III Year
    at the same (Day, Period) slot.
    """
    db = SessionLocal()
    
    try:
        print("=" * 100)
        print("FACULTY CROSS-BOOKING VERIFICATION FOR II, III & IV YEAR")
        print("=" * 100)
        print()
        
        # Get latest published timetable
        latest_version = db.query(models.TimetableVersion).order_by(
            models.TimetableVersion.created_at.desc()
        ).first()
        
        if not latest_version:
            print("[ERROR] No timetable version found in database")
            return False
        
        print(f"Timetable Version: {latest_version.id}")
        print(f"Status: {latest_version.status.value}")
        print(f"Generated at: {latest_version.created_at}")
        print()
        
        # Get all entries for this version
        entries = db.query(models.TimetableEntry).filter(
            models.TimetableEntry.timetable_version_id == latest_version.id
        ).all()
        
        print(f"Total entries: {len(entries)}")
        print()
        
        # Build lookup dicts
        subject_by_id = {s.id: s for s in db.query(models.Subject).all()}
        faculty_by_id = {f.id: f for f in db.query(models.Faculty).all()}
        room_by_id = {r.id: r for r in db.query(models.Room).all()}
        group_by_id = {g.id: g for g in db.query(models.StudentGroup).all()}
        slot_by_id = {s.id: s for s in db.query(models.TimeSlot).all()}
        
        # Get II Year, III Year, and IV Year groups
        ii_year = next((g for g in group_by_id.values() if g.name == "II Year"), None)
        iii_year = next((g for g in group_by_id.values() if g.name == "III Year"), None)
        iv_year = next((g for g in group_by_id.values() if g.name == "IV Year"), None)
        
        if not ii_year or not iii_year or not iv_year:
            print("[ERROR] Could not find II Year, III Year, or IV Year student groups")
            return False
        
        print(f"II Year ID: {ii_year.id}")
        print(f"III Year ID: {iii_year.id}")
        print(f"IV Year ID: {iv_year.id}")
        print()
        
        # Build faculty schedule: {(faculty_id, day, period): entry}
        faculty_schedule = {}
        collisions = []
        
        for entry in entries:
            slot = slot_by_id.get(entry.slot_id)
            if not slot:
                continue
            
            key = (entry.faculty_id, slot.day, slot.period_index)
            
            if key in faculty_schedule:
                # COLLISION DETECTED!
                other_entry = faculty_schedule[key]
                
                faculty = faculty_by_id[entry.faculty_id]
                subject1 = subject_by_id[entry.subject_id]
                subject2 = subject_by_id[other_entry.subject_id]
                room1 = room_by_id[entry.room_id]
                room2 = room_by_id[other_entry.room_id]
                group1 = group_by_id[entry.student_group_id]
                group2 = group_by_id[other_entry.student_group_id]
                
                collision = {
                    'faculty': faculty,
                    'day': slot.day.value,
                    'period': slot.period_index,
                    'class1': group1.name,
                    'subject1': subject1.code,
                    'room1': room1.name,
                    'class2': group2.name,
                    'subject2': subject2.code,
                    'room2': room2.name,
                }
                collisions.append(collision)
            else:
                faculty_schedule[key] = entry
        
        # Report collisions
        print("=" * 100)
        print("COLLISION CHECK RESULTS")
        print("=" * 100)
        print()
        
        if collisions:
            print(f"[ERROR] Found {len(collisions)} faculty cross-booking collisions:")
            print()
            
            for i, collision in enumerate(collisions, 1):
                print(f"Collision #{i}:")
                print(f"  Faculty: {collision['faculty'].name}")
                print(f"  Day & Period: {collision['day']} P{collision['period']}")
                print(f"  Class 1: {collision['class1']} - {collision['subject1']} in {collision['room1']}")
                print(f"  Class 2: {collision['class2']} - {collision['subject2']} in {collision['room2']}")
                print()
            
            return False
        else:
            print("[OK] No faculty cross-booking collisions detected!")
            print()
        
        # Generate workload summary matrix
        print("=" * 100)
        print("FACULTY WORKLOAD SUMMARY MATRIX")
        print("=" * 100)
        print()
        
        faculty_workload = defaultdict(lambda: {'II Year': 0, 'III Year': 0, 'IV Year': 0, 'Total': 0})
        
        for entry in entries:
            faculty_id = entry.faculty_id
            group_name = group_by_id[entry.student_group_id].name
            
            faculty_workload[faculty_id][group_name] += 1
            faculty_workload[faculty_id]['Total'] += 1
        
        # Print header
        print(f"{'Faculty Name':<30} {'II Year':<12} {'III Year':<12} {'IV Year':<12} {'Total':<12}")
        print("-" * 78)
        
        # Sort by faculty name
        sorted_faculty = sorted(
            faculty_workload.items(),
            key=lambda x: faculty_by_id[x[0]].name
        )
        
        total_ii = 0
        total_iii = 0
        total_iv = 0
        total_all = 0
        
        for faculty_id, workload in sorted_faculty:
            faculty = faculty_by_id[faculty_id]
            ii_count = workload['II Year']
            iii_count = workload['III Year']
            iv_count = workload['IV Year']
            total_count = workload['Total']
            
            total_ii += ii_count
            total_iii += iii_count
            total_iv += iv_count
            total_all += total_count
            
            print(f"{faculty.name:<30} {ii_count:<12} {iii_count:<12} {iv_count:<12} {total_count:<12}")
        
        print("-" * 78)
        print(f"{'TOTAL':<30} {total_ii:<12} {total_iii:<12} {total_iv:<12} {total_all:<12}")
        print()
        
        # Detailed per-faculty breakdown
        print("=" * 100)
        print("DETAILED FACULTY SCHEDULE BREAKDOWN")
        print("=" * 100)
        print()
        
        for faculty_id in sorted(faculty_workload.keys(), key=lambda x: faculty_by_id[x].name):
            faculty = faculty_by_id[faculty_id]
            print(f"\n{faculty.name} ({faculty.designation}):")
            print(f"  Email: {faculty.email}")
            print(f"  Total Workload: {faculty_workload[faculty_id]['Total']} hours/week")
            print(f"  II Year: {faculty_workload[faculty_id]['II Year']} hours")
            print(f"  III Year: {faculty_workload[faculty_id]['III Year']} hours")
            print(f"  IV Year: {faculty_workload[faculty_id]['IV Year']} hours")
            
            # Show schedule for this faculty
            faculty_entries = [e for e in entries if e.faculty_id == faculty_id]
            faculty_by_day = defaultdict(list)
            
            for entry in faculty_entries:
                slot = slot_by_id[entry.slot_id]
                subject = subject_by_id[entry.subject_id]
                room = room_by_id[entry.room_id]
                group = group_by_id[entry.student_group_id]
                
                faculty_by_day[slot.day.value].append({
                    'period': slot.period_index,
                    'group': group.name,
                    'subject': subject.code,
                    'room': room.name,
                })
            
            for day in ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT']:
                if day in faculty_by_day:
                    periods = sorted(faculty_by_day[day], key=lambda x: x['period'])
                    period_str = ', '.join([
                        f"P{p['period']}({p['group'][:2]}-{p['subject']})"
                        for p in periods
                    ])
                    print(f"    {day}: {period_str}")
        
        print()
        print("=" * 100)
        print("VERIFICATION COMPLETE")
        print("=" * 100)
        print()
        
        if not collisions:
            print("[SUCCESS] Zero faculty collisions detected between II Year, III Year, and IV Year!")
            print(f"[SUCCESS] All {len(faculty_by_id)} faculty members have conflict-free schedules")
            print(f"[SUCCESS] Total of {total_all} teaching hours properly distributed")
            return True
        else:
            print(f"[FAILURE] {len(collisions)} collision(s) detected - timetable is invalid!")
            return False
    
    except Exception as e:
        print(f"[ERROR] Verification failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        db.close()


if __name__ == "__main__":
    success = verify_faculty_overlap()
    sys.exit(0 if success else 1)
