import enum
import uuid
from datetime import datetime, time

from sqlalchemy import Boolean, Column, DateTime, Enum as SQLEnum, ForeignKey, Integer, String, Time
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import relationship

from .database.database import Base


class RoleEnum(str, enum.Enum):
    admin = "admin"
    coordinator = "coordinator"
    faculty = "faculty"
    student = "student"


class SubjectTypeEnum(str, enum.Enum):
    THEORY = "THEORY"
    LAB = "LAB"


class RoomTypeEnum(str, enum.Enum):
    LECTURE_HALL = "LECTURE_HALL"
    LAB = "LAB"
    LIBRARY = "LIBRARY"


class NotifyChannelEnum(str, enum.Enum):
    IN_APP = "IN_APP"
    EMAIL = "EMAIL"
    BOTH = "BOTH"


class DayEnum(str, enum.Enum):
    MON = "MON"
    TUE = "TUE"
    WED = "WED"
    THU = "THU"
    FRI = "FRI"
    SAT = "SAT"


class TimetableStatusEnum(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class SolverStatusEnum(str, enum.Enum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"


class ChangeRequestStatusEnum(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(SQLEnum(RoleEnum), nullable=False, default=RoleEnum.student)
    status = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Department(Base):
    __tablename__ = "departments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    code = Column(String, unique=True, nullable=False)

    faculties = relationship("Faculty", back_populates="department", cascade="all, delete-orphan")
    subjects = relationship("Subject", back_populates="department", cascade="all, delete-orphan")
    student_groups = relationship("StudentGroup", back_populates="department", cascade="all, delete-orphan")


class Faculty(Base):
    """
    Faculty member with subject assignments and workload constraints.
    
    Hard Constraints (HC-1, HC-2, HC-3, HC-10):
    - HC-1: Faculty must have exactly 2 theory subjects from DIFFERENT classes
    - HC-2: Faculty must have exactly 1 lab subject (enforced via FacultySubject count)
    - HC-3: Faculty cannot appear in two different classes/slots at the same time
    - HC-10: Faculty's workload must not exceed max_hours_per_week or max_hours_per_day
    
    All constraints are validated before creating/updating FacultySubject relationships
    through DataValidator.assign_subject_to_faculty().
    """
    __tablename__ = "faculty"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    designation = Column(String, nullable=True)
    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id"), nullable=False)
    max_hours_per_week = Column(Integer, default=18, nullable=False, comment="HC-10: Max teaching hours per week")
    max_hours_per_day = Column(Integer, default=4, nullable=False, comment="HC-10: Max teaching hours per day")
    unavailable_slots = Column(ARRAY(UUID(as_uuid=True)), default=list)
    preferred_slots = Column(ARRAY(UUID(as_uuid=True)), default=list)
    preferred_periods = Column(ARRAY(Integer), default=list)
    leave_slots = Column(ARRAY(UUID(as_uuid=True)), default=list)

    department = relationship("Department", back_populates="faculties")
    expertise_subjects = relationship("FacultySubject", back_populates="faculty", cascade="all, delete-orphan")


class Subject(Base):
    """
    Subject (theory or lab) taught in a class.
    
    Hard Constraints (HC-4, HC-5, HC-6):
    - HC-4: Timeslot validation - periods must be within valid range (1-7)
    - HC-5: Subject periods/week must match scheduled sessions exactly
    - HC-6: Lab subjects with consecutive_lab=True must occupy 2 continuous periods
    
    Constraints are validated before creation through DataValidator.create_subject().
    """
    __tablename__ = "subjects"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    code = Column(String, nullable=False)
    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id"), nullable=False)
    credit_hours = Column(Integer, nullable=False)
    sessions_per_week = Column(Integer, nullable=False, comment="HC-5: Exact number of sessions required per week")
    type = Column(SQLEnum(SubjectTypeEnum), nullable=False)
    requires_room_type = Column(SQLEnum(RoomTypeEnum), nullable=False)
    preferred_period_type = Column(String, default="ANY", nullable=False)
    consecutive_lab = Column(Boolean, default=False, nullable=False, comment="HC-6: If True, lab must occupy 2 consecutive periods")
    category = Column(String, default="REGULAR", nullable=False)
    allow_any_faculty = Column(Boolean, default=False, nullable=False)

    department = relationship("Department", back_populates="subjects")
    eligible_faculty = relationship("FacultySubject", back_populates="subject", cascade="all, delete-orphan")
    student_group_subjects = relationship("StudentGroupSubject", back_populates="subject", cascade="all, delete-orphan")


class FacultySubject(Base):
    """
    Faculty-Subject assignment relationship.
    
    Hard Constraints (HC-1, HC-2):
    - HC-1: Faculty can have max 2 theory subjects from DIFFERENT classes
    - HC-2: Faculty can have max 1 lab subject
    
    Constraint validation occurs in DataValidator.assign_subject_to_faculty()
    before this record is created. Do NOT create FacultySubject records directly;
    always use DataValidator.assign_subject_to_faculty() for safe creation.
    """
    __tablename__ = "faculty_subjects"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    faculty_id = Column(UUID(as_uuid=True), ForeignKey("faculty.id"), nullable=False)
    subject_id = Column(UUID(as_uuid=True), ForeignKey("subjects.id"), nullable=False)

    faculty = relationship("Faculty", back_populates="expertise_subjects")
    subject = relationship("Subject", back_populates="eligible_faculty")


class Room(Base):
    """
    Physical room (lecture hall or lab).
    
    Hard Constraints (HC-7, HC-8, HC-9):
    - HC-7: Room type (LECTURE_HALL or LAB) must match subject requirement
    - HC-8: Two classes cannot use the same lab room at the same time
    - HC-9: Class's fixed classroom is reserved for its theory periods
    
    Room validation occurs in DataValidator.create_room() before creation.
    """
    __tablename__ = "rooms"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    type = Column(SQLEnum(RoomTypeEnum), nullable=False, comment="HC-7: Room type (LECTURE_HALL or LAB)")
    capacity = Column(Integer, nullable=False)
    equipment_tags = Column(ARRAY(String), default=list)


class StudentGroup(Base):
    __tablename__ = "student_groups"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id"), nullable=False)
    size = Column(Integer, nullable=False)
    semester = Column(Integer, nullable=True)  # Semester number (1-8)
    academic_year = Column(String, nullable=True)  # e.g., "2026-27"

    department = relationship("Department", back_populates="student_groups")
    subjects = relationship("StudentGroupSubject", back_populates="student_group", cascade="all, delete-orphan")


class StudentGroupSubject(Base):
    __tablename__ = "student_group_subjects"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_group_id = Column(UUID(as_uuid=True), ForeignKey("student_groups.id"), nullable=False)
    subject_id = Column(UUID(as_uuid=True), ForeignKey("subjects.id"), nullable=False)

    student_group = relationship("StudentGroup", back_populates="subjects")
    subject = relationship("Subject", back_populates="student_group_subjects")


class TimeSlot(Base):
    """
    Scheduled time period (day + period index).
    
    Hard Constraints (HC-4, HC-10):
    - HC-4: Period index must be valid (1-7 for 7-period days)
    - HC-10: Timeslot availability affects faculty workload calculations
    
    Timeslot validation occurs in DataValidator.create_timeslot() before creation.
    """
    __tablename__ = "timeslots"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    day = Column(SQLEnum(DayEnum), nullable=False)
    period_index = Column(Integer, nullable=False, comment="HC-4: Must be 1-7 for valid teaching periods")
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)


class TimetableVersion(Base):
    __tablename__ = "timetable_versions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    status = Column(SQLEnum(TimetableStatusEnum), default=TimetableStatusEnum.DRAFT, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    generated_at = Column(DateTime, nullable=True)
    generation_time_ms = Column(Integer, nullable=True)
    solver_status = Column(SQLEnum(SolverStatusEnum), default=SolverStatusEnum.UNKNOWN, nullable=False)
    source_version_id = Column(UUID(as_uuid=True), ForeignKey("timetable_versions.id"), nullable=True)
    summary_json = Column(JSONB, default=dict)
    constraint_report_json = Column(JSONB, default=dict)
    trace_cache_json = Column(JSONB, default=dict)
    explanation_cache_json = Column(JSONB, default=dict)

    entries = relationship("TimetableEntry", back_populates="version", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="version", cascade="all, delete-orphan")


class TimetableEntry(Base):
    """
    Single timetable entry (class, subject, faculty, room, timeslot).
    
    Hard Constraints (HC-3, HC-5, HC-8, HC-10):
    - HC-3: Faculty cannot have duplicate entries at the same timeslot
    - HC-5: All scheduled entries for a subject must equal sessions_per_week
    - HC-8: Lab room cannot have duplicate entries at the same timeslot
    - HC-10: One entry per (class, day, period) cell
    
    Entries are created only by the CP-SAT scheduler, which enforces all constraints.
    Do NOT create TimetableEntry records directly.
    """
    __tablename__ = "timetable_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    timetable_version_id = Column(UUID(as_uuid=True), ForeignKey("timetable_versions.id"), nullable=False)
    subject_id = Column(UUID(as_uuid=True), ForeignKey("subjects.id"), nullable=False)
    faculty_id = Column(UUID(as_uuid=True), ForeignKey("faculty.id"), nullable=False, comment="HC-3, HC-10: Validates against HC-2 (no double-booking)")
    room_id = Column(UUID(as_uuid=True), ForeignKey("rooms.id"), nullable=False, comment="HC-8: Lab rooms validated for no overlap")
    student_group_id = Column(UUID(as_uuid=True), ForeignKey("student_groups.id"), nullable=False)
    slot_id = Column(UUID(as_uuid=True), ForeignKey("timeslots.id"), nullable=False, comment="HC-10: (class, day, period) uniqueness")
    is_relaxed = Column(Boolean, default=False, nullable=False)
    notes = Column(String, nullable=True)

    version = relationship("TimetableVersion", back_populates="entries")
    subject = relationship("Subject")
    faculty = relationship("Faculty")
    room = relationship("Room")
    student_group = relationship("StudentGroup")
    slot = relationship("TimeSlot")


class StudentNotificationPreference(Base):
    __tablename__ = "student_notification_preferences"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    student_group_id = Column(UUID(as_uuid=True), ForeignKey("student_groups.id"), nullable=False)
    notify_on_publish = Column(Boolean, default=False, nullable=False)
    notify_channel = Column(SQLEnum(NotifyChannelEnum), default=NotifyChannelEnum.IN_APP, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    student_group_id = Column(UUID(as_uuid=True), ForeignKey("student_groups.id"), nullable=False)
    timetable_version_id = Column(UUID(as_uuid=True), ForeignKey("timetable_versions.id"), nullable=False)
    message = Column(String, nullable=False)
    channel = Column(SQLEnum(NotifyChannelEnum), nullable=False, default=NotifyChannelEnum.IN_APP)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    version = relationship("TimetableVersion", back_populates="notifications")


class ChangeRequest(Base):
    __tablename__ = "change_requests"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    requested_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    faculty_id = Column(UUID(as_uuid=True), ForeignKey("faculty.id"), nullable=True)
    date_range = Column(String, nullable=True)
    reason = Column(String, nullable=False)
    status = Column(SQLEnum(ChangeRequestStatusEnum), default=ChangeRequestStatusEnum.PENDING, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    impact_summary = Column(JSONB, default=dict)

