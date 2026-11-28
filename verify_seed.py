#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'backend'))

from sqlalchemy.orm import Session
from app.database.database import SessionLocal, engine
from app import models

with Session(engine) as db:
    # Get the latest generated timetable
    version = db.query(models.TimetableVersion).order_by(models.TimetableVersion.created_at.desc()).first()
    if not version:
        print("No timetable version found")
        sys.exit(1)
    
    print(f"Timetable Version: {version.id}")
    print(f"Created: {version.created_at}")
    print(f"Solver Status: {version.solver_status}")
    print()
    
    # Print summary metrics
    summary = version.summary_json or {}
    print(f"Generated Entries: {summary.get('generated_entries', 'N/A')}")
    print(f"Total Soft Checks: {summary.get('total_soft_checks', 'N/A')}")
    print(f"Preference Checks: {summary.get('preference_checks', 'N/A')}")
    print(f"Student Gaps: {summary.get('student_gaps', 'N/A')}")
    print(f"Faculty Gaps: {summary.get('faculty_gaps', 'N/A')}")
    print(f"Isolated Classes: {summary.get('isolated_classes', 'N/A')}")
    print(f"Theory Overalloc: {summary.get('theory_overalloc', 'N/A')}")
    print()
    
    # NEW FIELDS
    print("=== NEW SCHEDULER VALIDATION FIELDS ===")
    print(f"Allocation Valid: {summary.get('allocation_valid', 'N/A')}")
    print(f"Allocation Mismatches: {summary.get('allocation_mismatches', 'N/A')}")
    print(f"Theory Repeat Same Day: {summary.get('theory_repeat_same_day', 'N/A')}")
    print(f"Faculty Workload Spread: {summary.get('faculty_workload_spread', 'N/A')}")
    print()
    
    # Count entries
    entry_count = db.query(models.TimetableEntry).filter(
        models.TimetableEntry.timetable_version_id == version.id
    ).count()
    print(f"Entry Count in DB: {entry_count}")
    
    # Check IV-T5 entries
    iv_t5_count = db.query(models.TimetableEntry).join(
        models.Subject, models.TimetableEntry.subject_id == models.Subject.id
    ).join(
        models.StudentGroup, models.TimetableEntry.student_group_id == models.StudentGroup.id
    ).filter(
        models.TimetableEntry.timetable_version_id == version.id,
        models.Subject.code == 'IV-T5',
        models.StudentGroup.name == 'IV Year'
    ).count()
    print(f"IV-T5 entries for IV Year: {iv_t5_count}")
