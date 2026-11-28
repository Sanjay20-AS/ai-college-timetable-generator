"""
Verify that multi-period blocks (LAB, APT, PROJ) have consistent faculty/room continuity
"""

from app.database.database import engine
from app import models
from sqlalchemy.orm import Session

session = Session(engine)

latest_version = session.query(models.TimetableVersion).order_by(
    models.TimetableVersion.created_at.desc()
).first()

if not latest_version:
    print("No timetable found")
    exit(1)

entries = session.query(models.TimetableEntry).filter(
    models.TimetableEntry.timetable_version_id == latest_version.id
).all()

subject_by_id = {s.id: s for s in session.query(models.Subject).all()}
faculty_by_id = {f.id: f for f in session.query(models.Faculty).all()}
room_by_id = {r.id: r for r in session.query(models.Room).all()}
slot_by_id = {s.id: s for s in session.query(models.TimeSlot).all()}

print(f"\n{'='*100}")
print(f"BLOCK CONTINUITY VERIFICATION FOR: {latest_version.id}")
print(f"{'='*100}\n")

# Build dict: (group_id, day, period) -> (subject_code, faculty_id, room_id)
schedule = {}
for entry in entries:
    slot = slot_by_id[entry.slot_id]
    subject = subject_by_id[entry.subject_id]
    key = (entry.student_group_id, slot.day, slot.period_index)
    schedule[key] = (subject.code, entry.faculty_id, entry.room_id)

print("MULTI-PERIOD BLOCK CONTINUITY CHECK:\n")

perfect_blocks = 0
issues = []

# Check LAB blocks (P5-P6)
for group_id in set(k[0] for k in schedule.keys()):
    for day in models.DayEnum:
        p5_key = (group_id, day, 5)
        p6_key = (group_id, day, 6)
        
        if p5_key in schedule and p6_key in schedule:
            subj5, fac5, room5 = schedule[p5_key]
            subj6, fac6, room6 = schedule[p6_key]
            
            if subj5.startswith('LAB') and subj6.startswith('LAB'):
                if subj5 == subj6 and fac5 == fac6 and room5 == room6:
                    fac = faculty_by_id[fac5]
                    room = room_by_id[room5]
                    print(f"✓ {subj5} on {day.value}: P5-P6 "
                          f"({fac.name}, {room.name})")
                    perfect_blocks += 1
                else:
                    fac5_name = faculty_by_id[fac5].name
                    room5_name = room_by_id[room5].name
                    fac6_name = faculty_by_id[fac6].name
                    room6_name = room_by_id[room6].name
                    issue = (f"✗ {subj5} on {day.value}: MISMATCH P5({fac5_name}, {room5_name}) "
                            f"vs P6({fac6_name}, {room6_name})")
                    issues.append(issue)
                    print(issue)

# Check APT blocks (P1-P2)
for group_id in set(k[0] for k in schedule.keys()):
    for day in models.DayEnum:
        p1_key = (group_id, day, 1)
        p2_key = (group_id, day, 2)
        
        if p1_key in schedule and p2_key in schedule:
            subj1, fac1, room1 = schedule[p1_key]
            subj2, fac2, room2 = schedule[p2_key]
            
            if subj1 == 'FILL-APT' and subj2 == 'FILL-APT':
                if fac1 == fac2 and room1 == room2:
                    fac = faculty_by_id[fac1]
                    room = room_by_id[room1]
                    print(f"✓ FILL-APT on {day.value}: P1-P2 "
                          f"({fac.name}, {room.name})")
                    perfect_blocks += 1
                else:
                    fac1_name = faculty_by_id[fac1].name
                    room1_name = room_by_id[room1].name
                    fac2_name = faculty_by_id[fac2].name
                    room2_name = room_by_id[room2].name
                    issue = (f"✗ FILL-APT on {day.value}: MISMATCH P1({fac1_name}, {room1_name}) "
                            f"vs P2({fac2_name}, {room2_name})")
                    issues.append(issue)
                    print(issue)

# Check PROJ blocks (P6-P7)
for group_id in set(k[0] for k in schedule.keys()):
    for day in models.DayEnum:
        p6_key = (group_id, day, 6)
        p7_key = (group_id, day, 7)
        
        if p6_key in schedule and p7_key in schedule:
            subj6, fac6, room6 = schedule[p6_key]
            subj7, fac7, room7 = schedule[p7_key]
            
            if subj6 == 'FILL-PROJ' and subj7 == 'FILL-PROJ':
                if fac6 == fac7 and room6 == room7:
                    fac = faculty_by_id[fac6]
                    room = room_by_id[room6]
                    print(f"✓ FILL-PROJ on {day.value}: P6-P7 "
                          f"({fac.name}, {room.name})")
                    perfect_blocks += 1
                else:
                    fac6_name = faculty_by_id[fac6].name
                    room6_name = room_by_id[room6].name
                    fac7_name = faculty_by_id[fac7].name
                    room7_name = room_by_id[room7].name
                    issue = (f"✗ FILL-PROJ on {day.value}: MISMATCH P6({fac6_name}, {room6_name}) "
                            f"vs P7({fac7_name}, {room7_name})")
                    issues.append(issue)
                    print(issue)

print(f"\n{'='*100}")
if issues:
    print(f"FOUND {len(issues)} CONTINUITY ISSUES")
else:
    print(f"✓ ALL MULTI-PERIOD BLOCKS HAVE PERFECT CONTINUITY ({perfect_blocks} blocks)")
print(f"{'='*100}\n")
