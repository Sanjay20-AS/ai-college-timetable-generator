from datetime import date, datetime, time
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RoleEnum(str, Enum):
    admin = "admin"
    coordinator = "coordinator"
    faculty = "faculty"
    student = "student"


class SubjectTypeEnum(str, Enum):
    THEORY = "THEORY"
    LAB = "LAB"


class RoomTypeEnum(str, Enum):
    LECTURE_HALL = "LECTURE_HALL"
    LAB = "LAB"
    LIBRARY = "LIBRARY"


class NotifyChannelEnum(str, Enum):
    IN_APP = "IN_APP"
    EMAIL = "EMAIL"
    BOTH = "BOTH"


class DayEnum(str, Enum):
    MON = "MON"
    TUE = "TUE"
    WED = "WED"
    THU = "THU"
    FRI = "FRI"
    SAT = "SAT"


class TimetableStatusEnum(str, Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class SolverStatusEnum(str, Enum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"


class ChangeRequestStatusEnum(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserProfile(BaseModel):
    id: UUID
    name: str
    email: EmailStr
    role: RoleEnum
    status: bool
    model_config = ConfigDict(from_attributes=True)


class DashboardSummary(BaseModel):
    departments: int
    faculty: int
    subjects: int
    rooms: int
    student_groups: int
    timetable_versions: int
    published_versions: int
    notifications: int


class DepartmentBase(BaseModel):
    name: str
    code: str


class DepartmentCreate(DepartmentBase):
    pass


class DepartmentUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None


class DepartmentResponse(DepartmentBase):
    id: UUID
    model_config = ConfigDict(from_attributes=True)


class FacultyBase(BaseModel):
    name: str
    email: EmailStr
    designation: Optional[str] = None
    department_id: UUID
    max_hours_per_week: int = 18
    max_hours_per_day: int = 4
    unavailable_slots: List[UUID] = Field(default_factory=list)
    preferred_slots: List[UUID] = Field(default_factory=list)
    preferred_periods: List[int] = Field(default_factory=list)
    leave_slots: List[UUID] = Field(default_factory=list)


class FacultyCreate(FacultyBase):
    expertise_subject_ids: List[UUID] = Field(default_factory=list)


class FacultyUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    designation: Optional[str] = None
    department_id: Optional[UUID] = None
    max_hours_per_week: Optional[int] = None
    max_hours_per_day: Optional[int] = None
    unavailable_slots: Optional[List[UUID]] = None
    preferred_slots: Optional[List[UUID]] = None
    preferred_periods: Optional[List[int]] = None
    leave_slots: Optional[List[UUID]] = None
    expertise_subject_ids: Optional[List[UUID]] = None


class FacultyResponse(FacultyBase):
    id: UUID
    expertise_subject_ids: List[UUID] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)


class SubjectBase(BaseModel):
    name: str
    code: str
    department_id: UUID
    credit_hours: int
    sessions_per_week: int
    type: SubjectTypeEnum
    requires_room_type: RoomTypeEnum
    preferred_period_type: str = "ANY"
    consecutive_lab: bool = False
    category: str = "REGULAR"
    allow_any_faculty: bool = False


class SubjectCreate(SubjectBase):
    pass


class SubjectUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    department_id: Optional[UUID] = None
    credit_hours: Optional[int] = None
    sessions_per_week: Optional[int] = None
    type: Optional[SubjectTypeEnum] = None
    requires_room_type: Optional[RoomTypeEnum] = None
    preferred_period_type: Optional[str] = None
    consecutive_lab: Optional[bool] = None


class SubjectResponse(SubjectBase):
    id: UUID
    model_config = ConfigDict(from_attributes=True)


class RoomBase(BaseModel):
    name: str
    type: RoomTypeEnum
    capacity: int
    equipment_tags: List[str] = Field(default_factory=list)


class RoomCreate(RoomBase):
    pass


class RoomUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[RoomTypeEnum] = None
    capacity: Optional[int] = None
    equipment_tags: Optional[List[str]] = None


class RoomResponse(RoomBase):
    id: UUID
    model_config = ConfigDict(from_attributes=True)


class StudentGroupBase(BaseModel):
    name: str
    department_id: UUID
    size: int
    subject_ids: List[UUID] = Field(default_factory=list)


class StudentGroupCreate(StudentGroupBase):
    pass


class StudentGroupUpdate(BaseModel):
    name: Optional[str] = None
    department_id: Optional[UUID] = None
    size: Optional[int] = None
    subject_ids: Optional[List[UUID]] = None


class StudentGroupResponse(StudentGroupBase):
    id: UUID
    model_config = ConfigDict(from_attributes=True)


class TimeSlotBase(BaseModel):
    day: DayEnum
    period_index: int
    start_time: time
    end_time: time


class TimeSlotCreate(TimeSlotBase):
    pass


class TimeSlotResponse(TimeSlotBase):
    id: UUID
    model_config = ConfigDict(from_attributes=True)


class NotificationPreferenceBase(BaseModel):
    student_id: UUID
    student_group_id: UUID
    notify_on_publish: bool = False
    notify_channel: NotifyChannelEnum = NotifyChannelEnum.IN_APP


class NotificationPreferenceCreate(NotificationPreferenceBase):
    pass


class NotificationPreferenceResponse(NotificationPreferenceBase):
    id: UUID
    model_config = ConfigDict(from_attributes=True)


class TimetableEntryResponse(BaseModel):
    id: UUID
    timetable_version_id: UUID
    subject_id: UUID
    faculty_id: UUID
    room_id: UUID
    student_group_id: UUID
    slot_id: UUID
    subject_name: Optional[str] = None
    subject_code: Optional[str] = None
    subject_type: Optional[SubjectTypeEnum] = None
    subject_category: Optional[str] = None
    faculty_name: Optional[str] = None
    room_name: Optional[str] = None
    group_name: Optional[str] = None
    day: Optional[DayEnum] = None
    period_index: Optional[int] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    is_relaxed: bool = False
    notes: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class TimetableVersionResponse(BaseModel):
    id: UUID
    status: TimetableStatusEnum
    generated_at: Optional[datetime] = None
    generation_time_ms: Optional[int] = None
    solver_status: SolverStatusEnum
    source_version_id: Optional[UUID] = None
    summary_json: Dict[str, Any] = Field(default_factory=dict)
    constraint_report_json: Dict[str, Any] = Field(default_factory=dict)
    model_config = ConfigDict(from_attributes=True)


class GenerationRequest(BaseModel):
    timeout_seconds: int = 120
    prefer_partial: bool = False


class GenerationJobResponse(BaseModel):
    job_id: str
    status: str
    message: str
    version_id: Optional[UUID] = None
    solver_status: Optional[SolverStatusEnum] = None
    conflict_report: Dict[str, Any] = Field(default_factory=dict)
    summary: Dict[str, Any] = Field(default_factory=dict)


class ValidationReport(BaseModel):
    passed: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    blockers: List[str] = Field(default_factory=list)
    ready_to_generate: bool = False


class ExplainSlotRequest(BaseModel):
    entry_id: UUID


class ExplainSlotResponse(BaseModel):
    entry_id: UUID
    explanation: str
    trace: Dict[str, Any]
    cached: bool = False


class UtilizationItem(BaseModel):
    label: str
    value: float


class ReportResponse(BaseModel):
    version_id: UUID
    title: str
    generated_at: datetime
    items: List[UtilizationItem] = Field(default_factory=list)
    details: Dict[str, Any] = Field(default_factory=dict)


class ChangeRequestBase(BaseModel):
    faculty_id: Optional[UUID] = None
    date_range: Optional[str] = None
    reason: str


class ChangeRequestCreate(ChangeRequestBase):
    pass


class ChangeRequestUpdate(BaseModel):
    status: ChangeRequestStatusEnum


class ChangeRequestResponse(ChangeRequestBase):
    id: UUID
    requested_by: UUID
    status: ChangeRequestStatusEnum
    created_at: datetime
    impact_summary: Dict[str, Any] = Field(default_factory=dict)
    model_config = ConfigDict(from_attributes=True)


class NotificationResponse(BaseModel):
    id: UUID
    student_id: UUID
    student_group_id: UUID
    timetable_version_id: UUID
    message: str
    channel: NotifyChannelEnum
    is_read: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class DataImportResponse(BaseModel):
    imported: int
    entity: str
    warnings: List[str] = Field(default_factory=list)

