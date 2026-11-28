from __future__ import annotations

import datetime as dt
import time

from sqlalchemy import text

from app.core.auth import get_password_hash
from app.database.database import SessionLocal, engine
from app import models
from app.scheduler.engine import TimetableScheduler

PASSWORD = "Demo@1234"

START_TIME = time.perf_counter()


def log(message: str) -> None:
    elapsed = time.perf_counter() - START_TIME
    print(f"[{elapsed:6.1f}s] {message}", flush=True)



def make_slots():
    slots = []
    days = [models.DayEnum.MON, models.DayEnum.TUE, models.DayEnum.WED, models.DayEnum.THU, models.DayEnum.FRI, models.DayEnum.SAT]
    for day in days:
        for period_index in range(1, 7):
            start_hour = 9 + (period_index - 1)
            if period_index >= 4:
                start_hour += 1
            slots.append(
                models.TimeSlot(
                    day=day,
                    period_index=period_index,
                    start_time=dt.time(hour=start_hour, minute=0),
                    end_time=dt.time(hour=start_hour + 1, minute=0),
                )
            )
    return slots


def slot_lookup(slots):
    return {(slot.day.value, slot.period_index): slot for slot in slots}


def slot_ids_for(slot_map, day, periods):
    return [slot_map[(day, p)].id for p in periods if (day, p) in slot_map]




def seed_data():
    log("Resetting database...")
    with engine.begin() as conn:
        log("Checking database connectivity...")
        conn.execute(text("SELECT 1"))
        log("Terminating other database connections...")
        conn.execute(text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()"))
        log("Setting short lock timeout...")
        conn.execute(text("SET lock_timeout = '5s'"))
        conn.execute(text("SET statement_timeout = '30s'"))
    log("Starting drop_all()...")
    models.Base.metadata.drop_all(bind=engine)
    log("drop_all() finished.")
    log("Starting create_all()...")
    models.Base.metadata.create_all(bind=engine)
    log("create_all() finished.")

    db = SessionLocal()
    try:
        log("Creating departments...")
        cse = models.Department(name="Computer Science and Engineering", code="CSE")
        ece = models.Department(name="Electronics and Communication Engineering", code="ECE")
        me = models.Department(name="Mechanical Engineering", code="ME")
        db.add_all([cse, ece, me])
        db.flush()

        log("Creating users...")
        admin = models.User(name="Admin User", email="admin@college.edu", password_hash=get_password_hash(PASSWORD), role=models.RoleEnum.admin)
        coordinator = models.User(name="Coordinator User", email="coordinator@college.edu", password_hash=get_password_hash(PASSWORD), role=models.RoleEnum.coordinator)
        faculty_user = models.User(name="Faculty User", email="faculty@college.edu", password_hash=get_password_hash(PASSWORD), role=models.RoleEnum.faculty)
        # NOTE: demo student users are scoped to CSE-3A and CSE-3B only (see "Demo scope" note
        # below). ECE/ME student logins are kept out of the seed for now since those groups
        # have no subject/faculty mapping yet — logging in as one would show an empty timetable.
        student_users = [
            models.User(name="Student CSE A", email="cse3a@college.edu", password_hash=get_password_hash(PASSWORD), role=models.RoleEnum.student),
            models.User(name="Student CSE B", email="cse3b@college.edu", password_hash=get_password_hash(PASSWORD), role=models.RoleEnum.student),
        ]
        db.add_all([admin, coordinator, faculty_user, *student_users])

        log("Creating rooms...")
        rooms = [
            models.Room(name="A-101", type=models.RoomTypeEnum.LECTURE_HALL, capacity=80, equipment_tags=["projector", "smart_board", "whiteboard"]),
            models.Room(name="A-102", type=models.RoomTypeEnum.LECTURE_HALL, capacity=60, equipment_tags=["projector", "whiteboard"]),
            models.Room(name="A-201", type=models.RoomTypeEnum.LECTURE_HALL, capacity=45, equipment_tags=["projector", "whiteboard"]),
            models.Room(name="A-202", type=models.RoomTypeEnum.LECTURE_HALL, capacity=35, equipment_tags=["whiteboard"]),
            models.Room(name="A-301", type=models.RoomTypeEnum.LECTURE_HALL, capacity=60, equipment_tags=["projector", "video_conference"]),
            models.Room(name="CS Lab 1", type=models.RoomTypeEnum.LAB, capacity=50, equipment_tags=["pcs", "linux", "projector"]),
            models.Room(name="CS Lab 2", type=models.RoomTypeEnum.LAB, capacity=45, equipment_tags=["pcs", "windows", "projector"]),
            models.Room(name="CS Lab 3", type=models.RoomTypeEnum.LAB, capacity=40, equipment_tags=["pcs", "gpus", "projector"]),
            models.Room(name="EC Lab 1", type=models.RoomTypeEnum.LAB, capacity=40, equipment_tags=["oscilloscopes", "kits", "projector"]),
            models.Room(name="EC Lab 2", type=models.RoomTypeEnum.LAB, capacity=35, equipment_tags=["oscilloscopes", "kits", "smart_board"]),
            models.Room(name="ME Lab", type=models.RoomTypeEnum.LAB, capacity=40, equipment_tags=["machinery", "kits", "projector"]),
            models.Room(name="Workshop", type=models.RoomTypeEnum.LAB, capacity=35, equipment_tags=["lathe", "welding", "fitting_equipment"]),
            models.Room(name="A-103", type=models.RoomTypeEnum.LECTURE_HALL, capacity=45, equipment_tags=["projector", "smart_board", "whiteboard"]),
            models.Room(name="A-302", type=models.RoomTypeEnum.LECTURE_HALL, capacity=50, equipment_tags=["projector", "smart_board", "whiteboard"]),
            models.Room(name="Seminar Hall", type=models.RoomTypeEnum.LECTURE_HALL, capacity=120, equipment_tags=["projector", "video_conference", "smart_board", "pa_system"]),
            models.Room(name="CS Lab 4", type=models.RoomTypeEnum.LAB, capacity=30, equipment_tags=["pcs", "projector"]),
            models.Room(name="EC Lab 3", type=models.RoomTypeEnum.LAB, capacity=30, equipment_tags=["kits", "smart_board", "projector"]),
            models.Room(name="ME Lab 2", type=models.RoomTypeEnum.LAB, capacity=30, equipment_tags=["machinery", "projector"]),
        ]
        db.add_all(rooms)
        db.flush()

        log("Creating timeslots...")
        slots = make_slots()
        db.add_all(slots)
        db.flush()
        slot_map = slot_lookup(slots)

        log("Creating faculty...")
        faculty = [
            models.Faculty(name="Prof. Iyer", email="iyer@college.edu", designation="Professor", department=cse, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "FRI", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Rao", email="rao@college.edu", designation="Professor", department=cse, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "WED", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Reddy", email="reddy@college.edu", designation="Associate Professor", department=cse, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "MON", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Menon", email="menon@college.edu", designation="Associate Professor", department=cse, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "THU", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Krishnan", email="krishnan@college.edu", designation="Assistant Professor", department=cse, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "TUE", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Venkat", email="venkat@college.edu", designation="Assistant Professor", department=cse, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "WED", [1, 2, 3]), preferred_slots=[], preferred_periods=[4, 5, 6], leave_slots=[]),
            models.Faculty(name="Prof. Lakshmi", email="lakshmi@college.edu", designation="Assistant Professor", department=cse, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "MON", [1, 2, 3]), preferred_slots=[], preferred_periods=[4, 5, 6], leave_slots=[]),
            models.Faculty(name="Prof. Arjun", email="arjun@college.edu", designation="Assistant Professor", department=cse, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "THU", [1, 2, 3]), preferred_slots=[], preferred_periods=[4, 5, 6], leave_slots=[]),
            models.Faculty(name="Prof. Priya", email="priya@college.edu", designation="Assistant Professor", department=cse, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "MON", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Karthik", email="karthik@college.edu", designation="Assistant Professor", department=cse, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "TUE", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Sharma", email="sharma@college.edu", designation="Professor", department=ece, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "FRI", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Gupta", email="gupta@college.edu", designation="Associate Professor", department=ece, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "WED", [1, 2, 3]), preferred_slots=[], preferred_periods=[4, 5, 6], leave_slots=[]),
            models.Faculty(name="Prof. Nair", email="nair@college.edu", designation="Assistant Professor", department=ece, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "THU", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Padma", email="padma@college.edu", designation="Assistant Professor", department=ece, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "MON", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Ravi", email="ravi@college.edu", designation="Assistant Professor", department=ece, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "TUE", [1, 2, 3]), preferred_slots=[], preferred_periods=[4, 5, 6], leave_slots=[]),
            models.Faculty(name="Prof. Singh", email="singh@college.edu", designation="Professor", department=me, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "FRI", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Das", email="das@college.edu", designation="Associate Professor", department=me, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "WED", [1, 2, 3]), preferred_slots=[], preferred_periods=[4, 5, 6], leave_slots=[]),
            models.Faculty(name="Prof. Verma", email="verma@college.edu", designation="Assistant Professor", department=me, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "THU", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Anita", email="anita@college.edu", designation="Assistant Professor", department=me, max_hours_per_week=16, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "MON", [4, 5, 6]), preferred_slots=[], preferred_periods=[1, 2, 3], leave_slots=[]),
            models.Faculty(name="Prof. Suresh", email="suresh@college.edu", designation="Assistant Professor", department=me, max_hours_per_week=18, max_hours_per_day=4, unavailable_slots=slot_ids_for(slot_map, "TUE", [1, 2, 3]), preferred_slots=[], preferred_periods=[4, 5, 6], leave_slots=[]),
        ]
        db.add_all(faculty)
        db.flush()

        log("Creating subjects...")
        subjects = [
            models.Subject(name="Data Structures", code="CSE301", department=cse, credit_hours=3, sessions_per_week=3, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="MORNING", consecutive_lab=False, category="REGULAR", allow_any_faculty=False),
            models.Subject(name="Data Structures Lab", code="CSE301L", department=cse, credit_hours=2, sessions_per_week=2, type=models.SubjectTypeEnum.LAB, requires_room_type=models.RoomTypeEnum.LAB, preferred_period_type="AFTERNOON", consecutive_lab=True, category="REGULAR", allow_any_faculty=False),
            models.Subject(name="Operating Systems", code="CSE302", department=cse, credit_hours=3, sessions_per_week=3, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="MORNING", consecutive_lab=False, category="REGULAR", allow_any_faculty=False),
            models.Subject(name="Operating Systems Lab", code="CSE302L", department=cse, credit_hours=2, sessions_per_week=1, type=models.SubjectTypeEnum.LAB, requires_room_type=models.RoomTypeEnum.LAB, preferred_period_type="AFTERNOON", consecutive_lab=False, category="REGULAR", allow_any_faculty=False),
            models.Subject(name="Database Management Systems", code="CSE303", department=cse, credit_hours=3, sessions_per_week=3, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="MORNING", consecutive_lab=False, category="REGULAR", allow_any_faculty=False),
            models.Subject(name="DBMS Lab", code="CSE303L", department=cse, credit_hours=2, sessions_per_week=1, type=models.SubjectTypeEnum.LAB, requires_room_type=models.RoomTypeEnum.LAB, preferred_period_type="AFTERNOON", consecutive_lab=False, category="REGULAR", allow_any_faculty=False),
            models.Subject(name="Library", code="CSE401", department=cse, credit_hours=0, sessions_per_week=1, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="ANY", consecutive_lab=False, category="INSTITUTIONAL", allow_any_faculty=True),
            models.Subject(name="Aptitude Training", code="CSE402", department=cse, credit_hours=0, sessions_per_week=2, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="MORNING", consecutive_lab=False, category="INSTITUTIONAL", allow_any_faculty=True),
            models.Subject(name="Placement Training", code="CSE403", department=cse, credit_hours=0, sessions_per_week=2, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="MORNING", consecutive_lab=False, category="INSTITUTIONAL", allow_any_faculty=True),
            models.Subject(name="Project Work", code="CSE404", department=cse, credit_hours=2, sessions_per_week=2, type=models.SubjectTypeEnum.LAB, requires_room_type=models.RoomTypeEnum.LAB, preferred_period_type="AFTERNOON", consecutive_lab=True, category="INSTITUTIONAL", allow_any_faculty=True),
            models.Subject(name="Mentoring Hour", code="CSE405", department=cse, credit_hours=0, sessions_per_week=1, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="ANY", consecutive_lab=False, category="INSTITUTIONAL", allow_any_faculty=True),
            models.Subject(name="Seminar / Technical Talk", code="CSE406", department=cse, credit_hours=0, sessions_per_week=1, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="ANY", consecutive_lab=False, category="INSTITUTIONAL", allow_any_faculty=True),
            models.Subject(name="Value Added Course", code="CSE407", department=cse, credit_hours=1, sessions_per_week=1, type=models.SubjectTypeEnum.THEORY, requires_room_type=models.RoomTypeEnum.LECTURE_HALL, preferred_period_type="ANY", consecutive_lab=False, category="INSTITUTIONAL", allow_any_faculty=True),
        ]
        db.add_all(subjects)
        db.flush()

        # --- Demo scope note ---
        # Only CSE-3A and CSE-3B are seeded as student groups for the generated timetable.
        # ECE-3A was removed from this seed: it was previously created with no subject
        # mapping, which produced an empty timetable for that group. ECE/ME departments,
        # faculty, and rooms are still seeded above (so Data Setup screens show a realistic
        # multi-department dataset), but no timetable is generated for them yet — add an
        # ECE/ME subject list + StudentGroupSubject mapping + faculty expertise mapping
        # (mirroring the CSE block below) when there's time to build and test it properly.
        log("Mapping curriculum to student groups...")
        groups = [
            models.StudentGroup(name="CSE-3A", department=cse, size=45),
            models.StudentGroup(name="CSE-3B", department=cse, size=42),
        ]
        db.add_all(groups)
        db.flush()

        subject_lookup = {subject.code: subject for subject in subjects}
        group_lookup = {group.name: group for group in groups}

        for group_name in ["CSE-3A", "CSE-3B"]:
            for subject_id in [subject_lookup[code].id for code in ["CSE301", "CSE301L", "CSE302", "CSE302L", "CSE303", "CSE303L", "CSE401", "CSE402", "CSE403", "CSE404", "CSE405", "CSE406", "CSE407"]]:
                db.add(models.StudentGroupSubject(student_group_id=group_lookup[group_name].id, subject_id=subject_id))

        log("Creating faculty expertise mapping...")
        expertise = {
            "iyer@college.edu": ["CSE301", "CSE303", "CSE401", "CSE402", "CSE405", "CSE406", "CSE407"],
            "rao@college.edu": ["CSE302", "CSE403", "CSE406", "CSE407"],
            "menon@college.edu": ["CSE301L", "CSE302L", "CSE303L", "CSE404"],
            "krishnan@college.edu": ["CSE301L", "CSE302L", "CSE303L", "CSE404"],
            "venkat@college.edu": ["CSE301", "CSE302", "CSE402", "CSE405"],
            "priya@college.edu": ["CSE303", "CSE401", "CSE403", "CSE406", "CSE407"],
        }
        faculty_lookup = {person.email: person for person in faculty}
        for email, subject_codes in expertise.items():
            for code in subject_codes:
                db.add(models.FacultySubject(faculty_id=faculty_lookup[email].id, subject_id=subject_lookup[code].id))

        log("Creating notification preferences...")
        # Both entries are scoped to the fully-mapped CSE groups so the notify-toggle
        # demo has real data to point at. Re-add an ECE/ME entry once those groups
        # have subjects and a corresponding student login.
        preferences = [
            models.StudentNotificationPreference(student_id=student_users[0].id, student_group_id=group_lookup["CSE-3A"].id, notify_on_publish=True, notify_channel=models.NotifyChannelEnum.IN_APP),
            models.StudentNotificationPreference(student_id=student_users[1].id, student_group_id=group_lookup["CSE-3B"].id, notify_on_publish=True, notify_channel=models.NotifyChannelEnum.EMAIL),
        ]
        db.add_all(preferences)
        db.commit()

        log("Generating initial timetable...")
        scheduler = TimetableScheduler(db)
        result = scheduler.generate_timetable(timeout_seconds=30)
        if result.version is None:
            log("Initial timetable generation failed. CP-SAT could not find a solution.")
            log(f"Conflict Report: {result.conflict_report}")
        else:
            result.version.status = models.TimetableStatusEnum.PUBLISHED
            db.commit()
            log(f"Generated timetable version: {result.version.id}")

        log("Seeding complete.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_data()