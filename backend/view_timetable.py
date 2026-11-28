#!/usr/bin/env python
"""
Script to display the generated timetable in a readable format.
Shows all classes, their timetables for each day.
"""

from app.database.database import SessionLocal
from app import models
from datetime import time
import json

def view_timetable():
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
        print(f"TIMETABLE VERSION: {timetable.id}")
        print(f"Generated at: {timetable.generated_at}")
        print(f"Status: {timetable.status.value}")
        print(f"Total entries: {len(timetable.entries)}")
        print("=" * 100)
        
        # Get all student groups
        groups = db.query(models.StudentGroup).all()
        
        # Days order
        days_order = ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
        
        for group in groups:
            print(f"\n{'='*100}")
            print(f"CLASS: {group.name}")
            print(f"{'='*100}")
            
            # Get entries for this group organized by day and period
            timetable_grid = {}
            
            for entry in timetable.entries:
                if entry.student_group_id == group.id:
                    day = entry.slot.day.value
                    period = entry.slot.period_index
                    
                    if day not in timetable_grid:
                        timetable_grid[day] = {}
                    
                    timetable_grid[day][period] = {
                        'subject': entry.subject.code,
                        'faculty': entry.faculty.name,
                        'room': entry.room.name,
                        'time': f"{entry.slot.start_time.strftime('%H:%M')}-{entry.slot.end_time.strftime('%H:%M')}"
                    }
            
            # Display timetable for this group
            if timetable_grid:
                # Header
                print(f"\n{'Period':<10} | {'Time':<12} | ", end="")
                for day in days_order:
                    print(f"{day:<25} | ", end="")
                print()
                print("-" * (10 + 12 + (26 * 6) + 10))
                
                # Periods 1-7
                for period in range(1, 8):
                    period_info = None
                    
                    # Get info from any day (time is same for all days)
                    for day in days_order:
                        if day in timetable_grid and period in timetable_grid[day]:
                            period_info = timetable_grid[day][period]
                            break
                    
                    if period_info:
                        time_str = period_info['time']
                    else:
                        # Lunch between P4 and P5
                        if period == 4.5:
                            time_str = "LUNCH"
                        else:
                            time_str = ""
                    
                    print(f"Period {period:<3} | {time_str:<12} | ", end="")
                    
                    for day in days_order:
                        if day in timetable_grid and period in timetable_grid[day]:
                            entry = timetable_grid[day][period]
                            subject = entry['subject']
                            faculty = entry['faculty'].split('Prof. ')[-1]
                            room = entry['room']
                            display = f"{subject} ({faculty}, {room})"
                            print(f"{display:<25} | ", end="")
                        else:
                            print(f"{'FREE':<25} | ", end="")
                    
                    print()
                    
                    # Lunch line after P4
                    if period == 4:
                        print("-" * (10 + 12 + (26 * 6) + 10))
                        print(f"{'LUNCH':<10} | {'12:00-13:00':<12} | " + " " * (26 * 6 + 2))
                        print("-" * (10 + 12 + (26 * 6) + 10))
            else:
                print(f"No entries for {group.name}")
        
        # Summary Statistics
        print(f"\n{'='*100}")
        print("SUMMARY STATISTICS")
        print(f"{'='*100}")
        
        # Count by faculty
        faculty_count = {}
        subject_count = {}
        
        for entry in timetable.entries:
            faculty_name = entry.faculty.name
            subject_code = entry.subject.code
            
            faculty_count[faculty_name] = faculty_count.get(faculty_name, 0) + 1
            subject_count[subject_code] = subject_count.get(subject_code, 0) + 1
        
        print(f"\nFaculty Workload (number of sessions):")
        for faculty, count in sorted(faculty_count.items()):
            hours = count  # Each session is 1 hour
            print(f"  {faculty:<30} : {count:2d} sessions ({hours} hours/week)")
        
        print(f"\nSubject Coverage (sessions scheduled):")
        for subject, count in sorted(subject_count.items()):
            print(f"  {subject:<10} : {count} sessions")
        
        print(f"\nTotal timetable entries: {len(timetable.entries)}")
        
    finally:
        db.close()

if __name__ == "__main__":
    view_timetable()
