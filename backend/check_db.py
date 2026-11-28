#!/usr/bin/env python3
from app.database.database import SessionLocal
from app.models import TimetableVersion
import json

s = SessionLocal()
v = s.query(TimetableVersion).first()
if v:
    print(f"Version ID: {v.id}")
    summary = json.loads(v.summary_json) if isinstance(v.summary_json, str) else v.summary_json
    print(f"Solver Status: {summary.get('solver_status')}")
    print(f"Allocation Valid: {summary.get('allocation_valid')}")
    print(f"Theory Repeat Same Day: {summary.get('theory_repeat_same_day')}")
    print(f"Faculty Workload Spread: {summary.get('faculty_workload_spread')}")
    print(f"Scheduled Entries: {summary.get('scheduled_entries')}")
else:
    print("No data in database")
