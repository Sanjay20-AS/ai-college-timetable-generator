"""
Database seeding script for II Year and III Year CSBS with distinct curricula
Generates two concurrent timetables with 9 shared faculty members
"""

import sys
import time
from pathlib import Path

if __package__ in (None, ''):
    sys.path.append(str(Path(__file__).resolve().parents[0]))

from app.database.database import engine, SessionLocal
from app import models
from app.constraints.data_validator import DataValidator
from app.scheduler.engine_new import TimetableScheduler
from sqlalchemy import text


def log(msg):
    """Helper to print timestamped log messages"""
    elapsed = time.time() - log.start_time if hasattr(log, 'start_time') else 0
    print(f"[{elapsed:6.1f}s] {msg}", flush=True)


log.start_time = time.time()


def seed_data():
    """Seed database with II Year and III Year CSBS curricula"""
    db = SessionLocal()
    validator = DataValidator(db)

    try:
        # --- Database reset ---
        log("Resetting database...")
        
        # Check connectivity
        log("Checking database connectivity...")
        try:
            db.execute(text("SELECT 1"))
        except Exception as e:
            log(f"[ERROR] Cannot connect to database: {e}")
            raise

        # Terminate other connections
        log("Terminating other database connections...")
        try:
            db.execute(text("""
                SELECT pg_terminate_backend(pg_stat_activity.pid)
                FROM pg_stat_activity
                WHERE pg_stat_activity.datname = current_database()
                AND pid <> pg_backend_pid()
            """))
            db.commit()
        except Exception as e:
            log(f"[WARN] Could not terminate connections: {e}")

        # Set lock timeout
        log("Setting short lock timeout...")
        db.execute(text("SET lock_timeout = '5s'"))
        db.commit()

        log("Starting drop_all()...")
        models.Base.metadata.drop_all(bind=engine)
        log("drop_all() finished.")

        log("Starting create_all()...")
        models.Base.metadata.create_all(bind=engine)
        log("create_all() finished.")

        # --- Department ---
        log("Creating department...")
        dept = models.Department(
            name="Computer Science and Business Systems",
            code="CSBS"
        )
        db.add(dept)
        db.flush()

        # --- Users ---
        log("Creating users...")
        # Generate proper bcrypt hashes for default passwords
        import bcrypt
        default_password = "password123"  # Default password for all users
        password_hash = bcrypt.hashpw(default_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        
        admin_user = models.User(
            name="Admin User",
            email="admin@college.edu",
            password_hash=password_hash,
            role=models.RoleEnum.admin,
        )
        db.add(admin_user)
        
        faculty_user = models.User(
            name="Faculty User",
            email="faculty@college.edu",
            password_hash=password_hash,
            role=models.RoleEnum.faculty,
        )
        db.add(faculty_user)
        
        student_users = []
        for i in range(2):
            student = models.User(
                name=f"Student {i+1}",
                email=f"student{i+1}@college.edu",
                password_hash=password_hash,
                role=models.RoleEnum.student,
            )
            db.add(student)
            student_users.append(student)
        
        db.flush()
        log(f"[OK] Created users with default password: {default_password}")

        # --- Rooms (for 126 total slots: 42 II Year + 42 III Year + 42 IV Year) ---
        log("Creating rooms for 126-slot curriculum (II + III + IV Year)...")
        rooms_data = [
            # Lecture halls (need more capacity for concurrent years)
            ("LH-01", models.RoomTypeEnum.LECTURE_HALL, 60),
            ("LH-02", models.RoomTypeEnum.LECTURE_HALL, 60),
            ("LH-03", models.RoomTypeEnum.LECTURE_HALL, 60),
            ("LH-04", models.RoomTypeEnum.LECTURE_HALL, 60),
            ("LH-05", models.RoomTypeEnum.LECTURE_HALL, 60),
            ("LH-06", models.RoomTypeEnum.LECTURE_HALL, 60),
            ("LH-07", models.RoomTypeEnum.LECTURE_HALL, 60),
            ("LH-08", models.RoomTypeEnum.LECTURE_HALL, 60),
            # Labs (capacity 60 for both years' lab sessions)
            ("Lab-01", models.RoomTypeEnum.LAB, 60),
            ("Lab-02", models.RoomTypeEnum.LAB, 60),
            ("Lab-03", models.RoomTypeEnum.LAB, 60),
            ("Lab-04", models.RoomTypeEnum.LAB, 60),
            # Library (shared by both years)
            ("Library-01", models.RoomTypeEnum.LIBRARY, 60),
        ]
        
        rooms = []
        for name, room_type, capacity in rooms_data:
            room, validation = validator.create_room(
                name=name,
                room_type=room_type,
                capacity=capacity,
                equipment_tags=[],
            )
            if room:
                rooms.append(room)

        # --- Timeslots (6 days x 7 periods) ---
        log("Creating timeslots (6 days x 7 teaching periods)...")
        slots = []
        periods = [
            (1, "09:00", "10:00"),
            (2, "10:00", "11:00"),
            (3, "11:00", "12:00"),
            (4, "12:00", "13:00"),
            (5, "14:00", "15:00"),
            (6, "15:00", "16:00"),
            (7, "16:00", "17:00"),
        ]
        
        for day in models.DayEnum:
            for period_idx, start, end in periods:
                slot, validation = validator.create_timeslot(
                    day=day,
                    period_index=period_idx,
                    start_time=start,
                    end_time=end,
                )
                if slot:
                    slots.append(slot)

        # --- Faculty (9 CSBS Faculty shared by all three years) ---
        log("Creating 9 CSBS faculty members (shared by II, III & IV Year)...")
        faculty_data = [
            ("Mr. RAGUNATH D", "ragunath.d@college.edu", "Assistant Professor (Sr.Gr.)", 60, 10),
            ("Mr. Sivachandran K", "sivachandran.k@college.edu", "Assistant Professor (Sr.Gr.)", 60, 10),
            ("Dr. Gopalakrishnan K", "gopalakrishnan.k@college.edu", "Assistant Professor (Sl.Gr.)", 60, 10),
            ("Dr. Prabhu T N", "prabhu.tn@college.edu", "Assistant Professor (Sl.Gr.)", 60, 10),
            ("Mrs. JANANI B", "janani.b@college.edu", "Assistant Professor (O.G.)", 60, 10),
            ("Mrs. N Jeevitha", "jeevitha.n@college.edu", "Assistant Professor (O.G.)", 60, 10),
            ("Mrs. N Suganya", "suganya.n@college.edu", "Assistant Professor (O.G.)", 60, 10),
            ("Mrs. Praveena R", "praveena.r@college.edu", "Assistant Professor", 60, 10),
            ("Mrs. SARANYA K", "saranya.k@college.edu", "Assistant Professor (Sr.Gr.)", 60, 10),
        ]
        
        faculty = {}
        for name, email, designation, max_week, max_day in faculty_data:
            fac, validation = validator.create_faculty(
                name=name,
                email=email,
                designation=designation,
                department_id=dept.id,
                max_hours_per_week=max_week,
                max_hours_per_day=max_day,
            )
            if not fac:
                log(f"[WARN] Failed to create faculty {name}")
            else:
                faculty[email] = fac

        # --- Student Groups (II Year, III Year, and IV Year) ---
        log("Creating classes (II Year, III Year, and IV Year)...")
        groups = [
            models.StudentGroup(name="II Year", department=dept, size=50, semester=3, academic_year="2026-27"),
            models.StudentGroup(name="III Year", department=dept, size=50, semester=5, academic_year="2026-27"),
            models.StudentGroup(name="IV Year", department=dept, size=50, semester=7, academic_year="2026-27"),
        ]
        db.add_all(groups)
        db.flush()
        group_lookup = {g.name: g for g in groups}

        # --- II YEAR SUBJECTS (42 SLOTS) ---
        log("Creating II Year subjects (42 slots total)...")
        
        ii_year_subjects = [
            # CORE THEORY GROUP 1 (8 slots)
            ("Data Structures & Algorithms", "CORE-DSA", 3, 4, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Object Oriented Programming", "CORE-OOP", 3, 4, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            
            # CORE THEORY GROUP 2 (12 slots)
            ("Operating Systems", "CORE-OS", 3, 3, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Computer Organization", "CORE-COA", 3, 3, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Discrete Mathematics", "CORE-DM", 3, 3, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Accounting & Finance", "CORE-ACC", 3, 3, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            
            # LABS (6 slots - P5-P6 atomic blocks)
            ("DSA Lab", "LAB-DSA", 1, 2, models.SubjectTypeEnum.LAB, True, "REGULAR", True, None),
            ("OOP Lab", "LAB-OOP", 1, 2, models.SubjectTypeEnum.LAB, True, "REGULAR", True, None),
            ("OS Lab", "LAB-OS", 1, 2, models.SubjectTypeEnum.LAB, True, "REGULAR", True, None),
            
            # FILLERS (16 slots)
            ("Aptitude (II)", "FILL2-APT", 1, 3, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Mini Project (II)", "FILL2-PROJ", 1, 2, models.SubjectTypeEnum.THEORY, False, "FILLER", True, models.RoomTypeEnum.LAB),
            ("Placement Training (II)", "FILL2-PLACE", 1, 3, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("E-Learning (II)", "FILL2-EL", 1, 3, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Seminar (II)", "FILL2-SEM", 1, 4, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Library (II)", "FILL2-LIB", 1, 1, models.SubjectTypeEnum.THEORY, False, "FILLER", True, models.RoomTypeEnum.LIBRARY),
        ]

        # --- III YEAR SUBJECTS (42 SLOTS) ---
        log("Creating III Year subjects (42 slots total)...")
        
        iii_year_subjects = [
            # CORE THEORY GROUP 1 (8 slots)
            ("Database Management Systems", "CORE-DBMS", 3, 4, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Web Technologies", "CORE-WEB", 3, 4, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            
            # CORE THEORY GROUP 2 (12 slots)
            ("Computer Networks", "CORE-CN", 3, 3, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Software Engineering", "CORE-SE", 3, 3, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Formal Languages & Automata", "CORE-FLAT", 3, 3, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Business Analytics", "CORE-BUS", 3, 3, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            
            # LABS (6 slots - P5-P6 atomic blocks)
            ("DBMS Lab", "LAB-DBMS", 1, 2, models.SubjectTypeEnum.LAB, True, "REGULAR", True, None),
            ("Web Lab", "LAB-WEB", 1, 2, models.SubjectTypeEnum.LAB, True, "REGULAR", True, None),
            ("Networks Lab", "LAB-CN", 1, 2, models.SubjectTypeEnum.LAB, True, "REGULAR", True, None),
            
            # FILLERS (16 slots)
            ("Aptitude (III)", "FILL3-APT", 1, 3, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Mini Project (III)", "FILL3-PROJ", 1, 2, models.SubjectTypeEnum.THEORY, False, "FILLER", True, models.RoomTypeEnum.LAB),
            ("Placement Training (III)", "FILL3-PLACE", 1, 4, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("E-Learning (III)", "FILL3-EL", 1, 3, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Seminar (III)", "FILL3-SEM", 1, 3, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Library (III)", "FILL3-LIB", 1, 1, models.SubjectTypeEnum.THEORY, False, "FILLER", True, models.RoomTypeEnum.LIBRARY),
        ]

        # --- IV YEAR SUBJECTS (42 SLOTS) ---
        log("Creating IV Year subjects (42 slots total)...")
        
        iv_year_subjects = [
            # CORE THEORY (16 slots)
            ("Enterprise AI & Cognitive Computing", "CORE-AI", 4, 4, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Cloud Infrastructure & DevOps", "CORE-CLOUD", 4, 4, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("Financial Management & Fintech Systems", "CORE-FIN", 4, 4, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            ("IT Governance, Risk & Ethics", "CORE-GOV", 4, 4, models.SubjectTypeEnum.THEORY, False, "REGULAR", True, None),
            
            # LABS (4 slots - P5-P6 atomic blocks)
            ("AI & Analytics Lab", "LAB-AI", 1, 2, models.SubjectTypeEnum.LAB, True, "REGULAR", True, None),
            ("Cloud Systems Lab", "LAB-CLOUD", 1, 2, models.SubjectTypeEnum.LAB, True, "REGULAR", True, None),
            
            # CAPSTONE PROJECT (4 slots - P6-P7 atomic blocks in LAB)
            ("Major Capstone Project", "FILL4-CAPSTONE", 1, 4, models.SubjectTypeEnum.THEORY, False, "FILLER", True, models.RoomTypeEnum.LAB),
            
            # FILLERS (18 slots)
            ("Advanced Coding & Aptitude (IV)", "FILL4-APT", 1, 3, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Interview Prep & Mock Drives (IV)", "FILL4-PLACE", 1, 5, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Industrial Seminars (IV)", "FILL4-SEM", 1, 5, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Professional Certifications (IV)", "FILL4-EL", 1, 4, models.SubjectTypeEnum.THEORY, False, "FILLER", True, None),
            ("Library & Literature Survey (IV)", "FILL4-LIB", 1, 1, models.SubjectTypeEnum.THEORY, False, "FILLER", True, models.RoomTypeEnum.LIBRARY),
        ]

        # Create all subjects
        subject_lookup = {}
        for subjects_data in [ii_year_subjects, iii_year_subjects, iv_year_subjects]:
            for name, code, credit, sessions, subj_type, consecutive, category, allow_any, override_room_type in subjects_data:
                # Use override room type if provided, otherwise determine from subject type
                if override_room_type:
                    room_type = override_room_type
                else:
                    room_type = models.RoomTypeEnum.LAB if subj_type == models.SubjectTypeEnum.LAB else models.RoomTypeEnum.LECTURE_HALL
                
                subj, validation = validator.create_subject(
                    name=name,
                    code=code,
                    department_id=dept.id,
                    credit_hours=credit,
                    sessions_per_week=sessions,
                    subject_type=subj_type,
                    requires_room_type=room_type,
                    consecutive_lab=consecutive,
                    category=category,
                    allow_any_faculty=allow_any,
                )
                if not subj:
                    log(f"[WARN] Failed to create subject {code}")
                else:
                    subject_lookup[code] = subj

        # Verify curriculum totals
        log("Verifying curriculum totals...")
        for year_name, subjects_data in [("II Year", ii_year_subjects), ("III Year", iii_year_subjects), ("IV Year", iv_year_subjects)]:
            total = sum(s[3] for s in subjects_data)
            log(f"    {year_name}: {total} slots")
            if total != 42:
                raise RuntimeError(f"{year_name} curriculum total {total} != 42 slots")
        log("[OK] All three curricula validated - exactly 42 slots each")

        # --- Curriculum mapping ---
        log("Mapping subjects to student groups...")
        
        ii_year_codes = [s[1] for s in ii_year_subjects]
        iii_year_codes = [s[1] for s in iii_year_subjects]
        iv_year_codes = [s[1] for s in iv_year_subjects]
        
        class_subjects = {
            "II Year": ii_year_codes,
            "III Year": iii_year_codes,
            "IV Year": iv_year_codes,
        }
        
        for class_name, codes in class_subjects.items():
            for code in codes:
                if code in subject_lookup:
                    db.add(models.StudentGroupSubject(
                        student_group_id=group_lookup[class_name].id,
                        subject_id=subject_lookup[code].id,
                    ))

        # --- Faculty expertise assignments (optional guidance) ---
        log("Assigning faculty expertise (optional guidance)...")
        faculty_assignments = {
            "ragunath.d@college.edu": ["CORE-DSA", "CORE-OOP", "LAB-DSA", "LAB-OOP", "CORE-AI", "LAB-AI"],
            "sivachandran.k@college.edu": ["CORE-DBMS", "CORE-OS", "LAB-DBMS", "LAB-OS", "CORE-CLOUD", "LAB-CLOUD"],
            "gopalakrishnan.k@college.edu": ["CORE-CN", "CORE-COA", "LAB-CN", "CORE-GOV"],
            "prabhu.tn@college.edu": ["CORE-SE", "CORE-WEB", "CORE-DM", "CORE-FIN"],
            "janani.b@college.edu": ["CORE-WEB", "LAB-WEB", "FILL4-CAPSTONE"],
            "jeevitha.n@college.edu": ["CORE-FLAT", "FILL2-APT", "FILL3-APT", "FILL4-APT"],
            "suganya.n@college.edu": ["CORE-BUS", "FILL2-PROJ", "FILL3-PROJ", "FILL4-CAPSTONE"],
            "praveena.r@college.edu": ["CORE-ACC", "FILL2-EL", "FILL3-EL", "FILL4-EL"],
            "saranya.k@college.edu": ["FILL2-SEM", "FILL3-SEM", "FILL2-PLACE", "FILL3-PLACE", "FILL4-SEM", "FILL4-PLACE"],
        }
        
        assigned_count = 0
        for email, subject_codes in faculty_assignments.items():
            for code in subject_codes:
                if email in faculty and code in subject_lookup:
                    fs, validation = validator.assign_subject_to_faculty(
                        faculty_id=faculty[email].id,
                        subject_id=subject_lookup[code].id,
                    )
                    if fs:
                        assigned_count += 1
        
        log(f"[OK] Successfully assigned {assigned_count} subject-faculty expertise pairs")

        log("Creating notification preferences...")
        if len(student_users) >= 2:
            preferences = [
                models.StudentNotificationPreference(
                    student_id=student_users[0].id,
                    student_group_id=group_lookup["II Year"].id,
                    notify_on_publish=True,
                    notify_channel=models.NotifyChannelEnum.EMAIL,
                ),
                models.StudentNotificationPreference(
                    student_id=student_users[1].id,
                    student_group_id=group_lookup["III Year"].id,
                    notify_on_publish=True,
                    notify_channel=models.NotifyChannelEnum.EMAIL,
                ),
            ]
            db.add_all(preferences)
        
        log("Validating all data for constraint compliance...")
        log(f"    Rooms created: {len(rooms)}")
        log(f"    Faculties created: {len(faculty)}")
        log(f"    Timeslots: {len(slots)}")
        log(f"    Subjects created: {len(subject_lookup)}")
        log(f"    Student groups: {len(groups)}")
        
        validation_result = validator.validate_all_data()
        
        if validation_result.has_blocking_errors():
            log(f"[ERROR] Data validation failed with {len(validation_result.errors)} errors")
            for error in validation_result.errors[:5]:
                log(f"   - {error.code}: {error.message}")
            raise RuntimeError("Data validation failed")
        
        log("[OK] Data validation passed")
        db.commit()

        # --- Timetable Generation for ALL THREE years concurrently ---
        log("Generating concurrent timetables for II Year, III Year, and IV Year (120s timeout)...")
        scheduler = TimetableScheduler(db)
        result = scheduler.generate_timetable(timeout_seconds=120)
        
        if result.version is None:
            raise RuntimeError(
                "CP-SAT could not generate timetables. "
                f"Status: {result.status}. Conflict report: {result.conflict_report}"
            )

        result_version = result.version
        log(f"[OK] CP-SAT succeeded: status={result.status.value}")
        log(f"    Solver status: {result.summary.get('solver_status', 'N/A')}")
        log(f"    Variables: {result.summary.get('variables', 'N/A')}")

        result_version.status = models.TimetableStatusEnum.PUBLISHED
        db.commit()
        log(f"[OK] Generated timetable version: {result_version.id}")

        # --- Post-generation validation ---
        log("Post-generation validation...")
        entries = db.query(models.TimetableEntry).filter(
            models.TimetableEntry.timetable_version_id == result_version.id
        ).all()
        log(f"    Total entries generated: {len(entries)}")
        
        for group in groups:
            group_entries = [e for e in entries if e.student_group_id == group.id]
            log(f"    {group.name}: {len(group_entries)}/42 sessions")
        
        # Validate no cross-year faculty double-booking
        log("Validating no cross-year faculty double-booking...")
        group_by_id = {g.id: g for g in groups}
        faculty_by_id = {f.id: f for f in faculty.values()}
        
        faculty_slots = {}
        double_bookings = []
        for entry in entries:
            slot = next((s for s in slots if s.id == entry.slot_id), None)
            if slot:
                key = (entry.faculty_id, slot.day, slot.period_index)
                if key in faculty_slots:
                    other_entry = faculty_slots[key]
                    other_group = group_by_id[other_entry.student_group_id]
                    this_group = group_by_id[entry.student_group_id]
                    fac = faculty_by_id[entry.faculty_id]
                    double_bookings.append(
                        f"{fac.name} teaching {this_group.name} and {other_group.name} "
                        f"on {slot.day.value} P{slot.period_index}"
                    )
                else:
                    faculty_slots[key] = entry
        
        if double_bookings:
            log(f"[ERROR] Found {len(double_bookings)} cross-year double-bookings:")
            for db_msg in double_bookings[:5]:
                log(f"    {db_msg}")
            raise RuntimeError("Cross-year double-booking detected")
        else:
            log("[OK] No cross-year faculty double-bookings detected")
        
        log("[OK] Seeding complete - CONCURRENT TIMETABLES FOR II, III & IV YEAR GENERATED")

    except Exception as e:
        db.rollback()
        log(f"[ERROR] Seeding failed: {str(e)}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_data()
