from app.database.database import SessionLocal
from app import models
from collections import defaultdict
import json

db = SessionLocal()

# 1. Get latest version
version = db.query(models.TimetableVersion).order_by(models.TimetableVersion.created_at.desc()).first()
entries = db.query(models.TimetableEntry).filter_by(timetable_version_id=version.id).all()

print(f"1. Total entries = {len(entries)}")

group_counts = defaultdict(int)
for e in entries:
    group_counts[e.student_group.name] += 1

print(f"2. II Year = {group_counts.get('II Year', 0)}")
print(f"3. III Year = {group_counts.get('III Year', 0)}")
print(f"4. IV Year = {group_counts.get('IV Year', 0)}")

# Check subject occurrences
subject_counts = defaultdict(int)
for e in entries:
    subject_counts[e.subject.code] += 1

theory_errors = []
lab_errors = []
for e in entries:
    if e.subject.type == models.SubjectTypeEnum.THEORY and e.subject.category != 'FILLER':
        if subject_counts[e.subject.code] != 4:
            theory_errors.append(f"{e.subject.code} has {subject_counts[e.subject.code]} (expected 4)")
    if e.subject.type == models.SubjectTypeEnum.LAB:
        if subject_counts[e.subject.code] != 2:
            lab_errors.append(f"{e.subject.code} has {subject_counts[e.subject.code]} (expected 2)")

print(f"5. Theory issues: {set(theory_errors) if theory_errors else 'None'}")
print(f"6. Lab issues: {set(lab_errors) if lab_errors else 'None'}")
print(f"7. IV-T5 = {subject_counts.get('IV-T5', 0)}")

# Conflicts
faculty_slot_map = defaultdict(list)
room_slot_map = defaultdict(list)

for e in entries:
    faculty_slot_map[(e.faculty.name, e.slot.day, e.slot.period_index)].append(e)
    room_slot_map[(e.room.name, e.slot.day, e.slot.period_index)].append(e)

fac_conflicts = {k: v for k, v in faculty_slot_map.items() if len(v) > 1}
room_conflicts = {k: v for k, v in room_slot_map.items() if len(v) > 1}

print(f"8. Faculty double-booked: {len(fac_conflicts)}")
print(f"9. Room double-booked: {len(room_conflicts)}")

# 10. Labs consecutive periods, no P4-P5
lab_entries = defaultdict(list)
for e in entries:
    if e.subject.type == models.SubjectTypeEnum.LAB:
        lab_entries[(e.student_group.name, e.subject.code, e.slot.day)].append(e.slot.period_index)

lab_placement_errors = []
for k, periods in lab_entries.items():
    if len(periods) != 2:
        lab_placement_errors.append(f"{k} has {len(periods)} periods")
        continue
    p1, p2 = sorted(periods)
    if p2 - p1 != 1:
        lab_placement_errors.append(f"{k} not consecutive: {p1}, {p2}")
    if (p1, p2) == (4, 5):
        lab_placement_errors.append(f"{k} crosses lunch: 4, 5")

print(f"10. Lab placement errors: {lab_placement_errors if lab_placement_errors else 'None'}")

# Student gaps
student_day_slots = defaultdict(list)
for e in entries:
    student_day_slots[(e.student_group.name, e.slot.day)].append(e.slot.period_index)

student_gaps = 0
for k, periods in student_day_slots.items():
    periods = sorted(periods)
    for i in range(len(periods) - 1):
        # difference > 1 means gap. Lunch gap is not a real gap because there is no slot.
        # Wait, if periods are [3, 4, 5, 6], periods 4 and 5 are adjacent indices in time, but lunch is between. 
        # Gap is only if diff > 1 (e.g. 1 and 3)
        if periods[i+1] - periods[i] > 1:
            student_gaps += 1
print(f"11. Student gaps: {student_gaps}")

# Faculty gaps
faculty_day_slots = defaultdict(list)
for e in entries:
    faculty_day_slots[(e.faculty.name, e.slot.day)].append(e.slot.period_index)

faculty_gaps = 0
for k, periods in faculty_day_slots.items():
    periods = sorted(periods)
    for i in range(len(periods) - 1):
        if periods[i+1] - periods[i] > 1:
            faculty_gaps += 1
print(f"12. Faculty gaps: {faculty_gaps}")

# Theory repeated on same day
theory_repeated = 0
for e in entries:
    if e.subject.type == models.SubjectTypeEnum.THEORY:
        # Check how many times THIS subject is on THIS day
        pass

theory_day_counts = defaultdict(int)
for e in entries:
    if e.subject.type == models.SubjectTypeEnum.THEORY:
        theory_day_counts[(e.student_group.name, e.subject.code, e.slot.day)] += 1

theory_repeated = sum(1 for v in theory_day_counts.values() if v > 1)
print(f"13. Theory over-allocation per day (repeated on same day): {theory_repeated} occurrences")

# Faculty workload
workloads = defaultdict(int)
for e in entries:
    workloads[e.faculty.name] += 1

print("15. Faculty workload:")
for fac, w in sorted(workloads.items()):
    print(f"  {fac}: {w}")

print("\n--- Summary JSON ---")
print(json.dumps(version.summary_json, indent=2))
