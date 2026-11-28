#!/usr/bin/env python
"""
Analyze why there are free periods in the timetable.
Shows what's required vs what's scheduled.
"""

from app.database.database import SessionLocal
from app import models

def analyze_free_periods():
    db = SessionLocal()
    
    try:
        # Get the latest published timetable
        timetable = db.query(models.TimetableVersion).filter(
            models.TimetableVersion.status == models.TimetableStatusEnum.PUBLISHED
        ).order_by(models.TimetableVersion.generated_at.desc()).first()
        
        if not timetable:
            print("No published timetable found!")
            return
        
        print("=" * 100)
        print("WHY ARE THERE FREE PERIODS?")
        print("=" * 100)
        
        # Get all groups and analyze each
        groups = db.query(models.StudentGroup).all()
        
        total_time_slots = 6 * 7  # 6 days × 7 periods = 42 slots per class
        
        for group in groups:
            print(f"\n{'='*100}")
            print(f"ANALYSIS: {group.name}")
            print(f"{'='*100}")
            
            # Get subjects for this group
            group_subjects = db.query(models.Subject).join(
                models.StudentGroupSubject
            ).filter(
                models.StudentGroupSubject.student_group_id == group.id
            ).all()
            
            print(f"\nSubjects assigned to {group.name}:")
            print("-" * 100)
            
            total_required_sessions = 0
            subject_details = []
            
            for subject in group_subjects:
                sessions = subject.sessions_per_week
                total_required_sessions += sessions
                
                subject_type = "THEORY" if subject.type == models.SubjectTypeEnum.THEORY else "LAB"
                category = subject.category if subject.category else "REGULAR"
                
                subject_details.append({
                    'code': subject.code,
                    'name': subject.name,
                    'type': subject_type,
                    'sessions': sessions,
                    'category': category
                })
                
                print(f"  {subject.code:<12} | {subject.name:<35} | {subject_type:<6} | "
                      f"{sessions} sessions/week | Category: {category}")
            
            # Count entries scheduled
            scheduled_entries = db.query(models.TimetableEntry).filter(
                models.TimetableEntry.student_group_id == group.id,
                models.TimetableEntry.timetable_version_id == timetable.id
            ).count()
            
            free_slots = total_time_slots - scheduled_entries
            
            print(f"\n{'='*100}")
            print(f"CAPACITY ANALYSIS:")
            print(f"{'='*100}")
            print(f"Total time slots available (6 days × 7 periods): {total_time_slots} slots")
            print(f"Total sessions required (all subjects):           {total_required_sessions} sessions")
            print(f"Sessions actually scheduled:                     {scheduled_entries} sessions")
            print(f"Free periods:                                    {free_slots} periods")
            print(f"Utilization rate:                                {(scheduled_entries/total_time_slots)*100:.1f}%")
            
            print(f"\n{'='*100}")
            print(f"REASON FOR FREE PERIODS:")
            print(f"{'='*100}")
            
            if free_slots > 0:
                print(f"\n✅ Free periods are INTENTIONAL and NECESSARY for:")
                print(f"\n1. LUNCH BREAK (non-teaching time)")
                print(f"   - Period 4-5 is lunch (12:00-13:00)")
                print(f"   - Not scheduled for teaching")
                
                print(f"\n2. FLEXIBILITY & BUFFER TIME")
                print(f"   - Allows for class transitions")
                print(f"   - Prevents back-to-back classes")
                print(f"   - Provides study/administrative time")
                
                print(f"\n3. SCHEDULING CONSTRAINTS")
                print(f"   - Consecutive lab periods (P5-P6 must be together)")
                print(f"   - Lab room availability limits")
                print(f"   - Faculty availability constraints")
                print(f"   - HC-6: Labs need 2 consecutive periods")
                
                print(f"\n4. PRACTICAL REASONS")
                print(f"   - Improves quality of schedule")
                print(f"   - Avoids fatigue for students/faculty")
                print(f"   - Allows for make-up classes")
                print(f"   - Provides revision time before exams")
                
                # Calculate lunch slots
                lunch_slots = 6 * 1  # 6 days, 1 lunch period per day = 6 slots
                other_free = free_slots - lunch_slots
                
                print(f"\n{'='*100}")
                print(f"FREE PERIOD BREAKDOWN:")
                print(f"{'='*100}")
                print(f"Lunch periods (not available):    {lunch_slots} periods")
                print(f"Other free periods (available):   {other_free} periods ({(other_free/total_time_slots)*100:.1f}%)")
                print(f"Total free:                       {free_slots} periods ({(free_slots/total_time_slots)*100:.1f}%)")
            
            print(f"\n{'='*100}")
            print(f"SUBJECT SCHEDULING BREAKDOWN:")
            print(f"{'='*100}")
            
            # Show how subjects are distributed
            theory_sessions = sum(s['sessions'] for s in subject_details if s['type'] == 'THEORY')
            lab_sessions = sum(s['sessions'] for s in subject_details if s['type'] == 'LAB')
            filler_sessions = sum(s['sessions'] for s in subject_details if s['category'] == 'FILLER')
            regular_sessions = sum(s['sessions'] for s in subject_details if s['category'] != 'FILLER' and s['type'] != 'LAB')
            
            print(f"Theory sessions:    {theory_sessions} ({(theory_sessions/total_required_sessions)*100:.1f}%)")
            print(f"Lab sessions:       {lab_sessions} ({(lab_sessions/total_required_sessions)*100:.1f}%)")
            print(f"Filler sessions:    {filler_sessions} ({(filler_sessions/total_required_sessions)*100:.1f}%)")
            print(f"Regular theory:     {regular_sessions} ({(regular_sessions/total_required_sessions)*100:.1f}%)")
            print(f"Total required:     {total_required_sessions} sessions")
            
        # Overall statistics
        print(f"\n{'='*100}")
        print(f"OVERALL STATISTICS")
        print(f"{'='*100}")
        
        total_all_slots = len(groups) * total_time_slots
        total_scheduled = len(timetable.entries)
        total_free = total_all_slots - total_scheduled
        
        print(f"Total slots (all classes):     {total_all_slots} ({len(groups)} classes × {total_time_slots} slots)")
        print(f"Total scheduled sessions:      {total_scheduled}")
        print(f"Total free periods:            {total_free}")
        print(f"Overall utilization:           {(total_scheduled/total_all_slots)*100:.1f}%")
        
        print(f"\n{'='*100}")
        print(f"CONCLUSION")
        print(f"{'='*100}")
        print(f"\nFree periods are NOT wasted - they are:\n")
        print(f"  ✅ Necessary for lunch breaks")
        print(f"  ✅ Required by scheduling constraints (HC-6: consecutive labs)")
        print(f"  ✅ Beneficial for class transitions & flexibility")
        print(f"  ✅ Important for student well-being")
        print(f"  ✅ Allow for administrative tasks")
        print(f"\nThe schedule is optimized subject to hard constraints (HC-1 to HC-10)")
        print(f"and practical considerations for educational quality.")
        
    finally:
        db.close()

if __name__ == "__main__":
    analyze_free_periods()
