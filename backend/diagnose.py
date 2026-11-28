from app.database.database import SessionLocal
from app import models
from collections import defaultdict

db = SessionLocal()
try:
    faculties = db.query(models.Faculty).all()
    subjects = db.query(models.Subject).all()
    rooms = db.query(models.Room).all()
    groups = db.query(models.StudentGroup).all()
    timeslots = db.query(models.TimeSlot).all()
    faculty_subjects = db.query(models.FacultySubject).all()
    group_subjects = db.query(models.StudentGroupSubject).all()
    
    eligible_faculty_by_subject = defaultdict(list)
    for relation in faculty_subjects:
        eligible_faculty_by_subject[relation.subject_id].append(relation.faculty_id)
    subjects_by_group = defaultdict(list)
    for relation in group_subjects:
        subjects_by_group[relation.student_group_id].append(relation.subject_id)
    
    slot_by_id = {slot.id: slot for slot in timeslots}
    subject_by_id = {subject.id: subject for subject in subjects}
    faculty_by_id = {faculty.id: faculty for faculty in faculties}
    room_by_id = {room.id: room for room in rooms}
    group_by_id = {group.id: group for group in groups}
    
    print("Checking candidate counts...")
    single_candidate_sessions = []
    for group in groups:
        for subject_id in subjects_by_group.get(group.id, []):
            subject = subject_by_id[subject_id]
            for session_index in range(subject.sessions_per_week):
                eligible_faculty_ids = eligible_faculty_by_subject.get(subject_id, [])
                candidate_count = 0
                candidates = []
                for faculty_id in eligible_faculty_ids:
                    faculty = faculty_by_id[faculty_id]
                    for room in rooms:
                        if room.type != subject.requires_room_type:
                            continue
                        if room.capacity < group.size:
                            continue
                        for slot in timeslots:
                            if slot.id in set(faculty.unavailable_slots or []):
                                continue
                            candidate_count += 1
                            candidates.append((faculty.name, room.name, slot.day.value, slot.period_index))
                if candidate_count == 1:
                    single_candidate_sessions.append(f"{group.name} - {subject.code} session {session_index+1}: {candidates[0]}")
    
    print(f"Total sessions with exactly 1 candidate: {len(single_candidate_sessions)}")
    for msg in single_candidate_sessions:
        print(f"  {msg}")
finally:
    db.close()
