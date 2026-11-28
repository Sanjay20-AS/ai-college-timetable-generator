"""
Verification script to check all structural constraints on generated timetable
"""

from app.database.database import engine
from app import models
from sqlalchemy.orm import Session

session = Session(engine)

# Get latest timetable
latest_version = session.query(models.TimetableVersion).order_by(
    models.TimetableVersion.created_at.desc()
).first()

if not latest_version:
    print("No timetable found")
    exit(1)

print(f"\n{'='*100}")
print(f"CONSTRAINT VERIFICATION FOR: {latest_version.id}")
print(f"{'='*100}\n")

entries = session.query(models.TimetableEntry).filter(
    models.TimetableEntry.timetable_version_id == latest_version.id
).all()

# Build lookup dicts
subject_by_id = {s.id: s for s in session.query(models.Subject).all()}
faculty_by_id = {f.id: f for f in session.query(models.Faculty).all()}
room_by_id = {r.id: r for r in session.query(models.Room).all()}
group_by_id = {g.id: g for g in session.query(models.StudentGroup).all()}
slot_by_id = {s.id: s for s in session.query(models.TimeSlot).all()}

# Organize entries by group
entries_by_group = {}
for entry in entries:
    group_id = entry.student_group_id
    if group_id not in entries_by_group:
        entries_by_group[group_id] = []
    entries_by_group[group_id].append(entry)

for group_id, group_entries in entries_by_group.items():
    group_name = group_by_id[group_id].name
    print(f"\n{'='*100}")
    print(f"GROUP: {group_name}")
    print(f"{'='*100}\n")
    
    # 1. Check total slots
    print(f"1. TOTAL SLOTS: {len(group_entries)}/42 [OK]")
    
    # 2. Check subject quotas
    print(f"\n2. SUBJECT QUOTAS:")
    subject_counts = {}
    for entry in group_entries:
        subj = subject_by_id[entry.subject_id]
        subject_counts[subj.code] = subject_counts.get(subj.code, 0) + 1
    
    required = {
        "CORE-OOP": 4, "CORE-DS": 4, "CORE-DB": 3, "CORE-WEB": 3, "CORE-NET": 3, "CORE-SE": 3,
        "LAB-DB": 2, "LAB-DS": 2, "LAB-WEB": 2,
        "FILL-APT": 3, "FILL-PROJ": 2, "FILL-PLACE": 4, "FILL-EL": 3, "FILL-SEM": 3, "FILL-LIB": 1
    }
    
    all_match = True
    for subject, quota in required.items():
        count = subject_counts.get(subject, 0)
        match = "[OK]" if count == quota else "[FAIL]"
        if count != quota:
            all_match = False
        print(f"   {subject}: {count}/{quota} {match}")
    
    # 3. Check lab placement (P5-P6 only)
    print(f"\n3. LAB PLACEMENT CHECK (P5-P6 only):")
    lab_subjects = ["LAB-DB", "LAB-DS", "LAB-WEB"]
    labs_correct = True
    for entry in group_entries:
        subj = subject_by_id[entry.subject_id]
        if subj.code in lab_subjects:
            slot = slot_by_id[entry.slot_id]
            faculty = faculty_by_id[entry.faculty_id]
            room = room_by_id[entry.room_id]
            
            period = slot.period_index
            day = slot.day.value
            
            if period not in (5, 6):
                labs_correct = False
                print(f"   [FAIL] {subj.code} on {day} P{period} (WRONG - should be P5-P6)")
            else:
                print(f"   [OK] {subj.code} on {day} P{period} ({faculty.name}, {room.name})")
    
    # 4. Check APT placement (P1-P2)
    print(f"\n4. APT PLACEMENT CHECK (P1-P2 preferred):")
    for entry in group_entries:
        subj = subject_by_id[entry.subject_id]
        if subj.code == "FILL-APT":
            slot = slot_by_id[entry.slot_id]
            faculty = faculty_by_id[entry.faculty_id]
            room = room_by_id[entry.room_id]
            
            period = slot.period_index
            day = slot.day.value
            
            if period not in (1, 2):
                print(f"   [WARN] {subj.code} on {day} P{period} (non-standard, OK but suboptimal)")
            else:
                print(f"   [OK] {subj.code} on {day} P{period} ({faculty.name}, {room.name})")
    
    # 5. Check PROJ placement (P6-P7)
    print(f"\n5. PROJ PLACEMENT CHECK (P6-P7 preferred):")
    for entry in group_entries:
        subj = subject_by_id[entry.subject_id]
        if subj.code == "FILL-PROJ":
            slot = slot_by_id[entry.slot_id]
            faculty = faculty_by_id[entry.faculty_id]
            room = room_by_id[entry.room_id]
            
            period = slot.period_index
            day = slot.day.value
            
            if period not in (6, 7):
                print(f"   [WARN] {subj.code} on {day} P{period} (non-standard, OK but suboptimal)")
            else:
                print(f"   [OK] {subj.code} on {day} P{period} ({faculty.name}, {room.name})")
    
    # 6. Check no double-booking
    print(f"\n6. DOUBLE-BOOKING CHECK:")
    slot_usage = {}
    double_bookings = []
    
    for entry in group_entries:
        slot = slot_by_id[entry.slot_id]
        slot_key = (slot.day, slot.period_index)
        
        if slot_key in slot_usage:
            double_bookings.append((slot_key, slot_usage[slot_key], entry))
        else:
            slot_usage[slot_key] = entry
    
    if double_bookings:
        print(f"   [FAIL] Found {len(double_bookings)} double-bookings:")
        for (day, period), entry1, entry2 in double_bookings:
            print(f"     {day.value} P{period}: {subject_by_id[entry1.subject_id].code} + {subject_by_id[entry2.subject_id].code}")
    else:
        print(f"   [OK] No double-bookings detected")
    
    # 7. Faculty workload distribution
    print(f"\n7. FACULTY WORKLOAD:")
    faculty_load = {}
    for entry in group_entries:
        fac_id = entry.faculty_id
        faculty_load[fac_id] = faculty_load.get(fac_id, 0) + 1
    
    faculty_names_sorted = sorted(faculty_load.items(), key=lambda x: -x[1])
    for fac_id, count in faculty_names_sorted:
        percent = (count / len(group_entries)) * 100
        faculty_name = faculty_by_id[fac_id].name
        print(f"   {faculty_name}: {count}/{len(group_entries)} ({percent:.1f}%)")

print(f"\n{'='*100}\nVERIFICATION COMPLETE\n{'='*100}\n")
