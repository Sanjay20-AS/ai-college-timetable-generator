from __future__ import annotations

import csv
import io
import json
import os
import threading
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4
from urllib import error, request

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from openpyxl import load_workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models, schemas
from app.core.auth import create_access_token, decode_token, get_password_hash, verify_password
from app.database.database import SessionLocal, get_db
from app.scheduler.engine import TimetableScheduler
from app.constraints.data_validator import DataValidator
from app.constraints.converter import HardConstraintValidator

router = APIRouter()
security = HTTPBearer(auto_error=False)

jobs: Dict[str, Dict[str, Any]] = {}
jobs_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> models.User:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication token required")
    try:
        payload = decode_token(credentials.credentials)
    except Exception as exc:  # pragma: no cover - handled as auth failure
        raise HTTPException(status_code=401, detail="Invalid token") from exc

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    user = db.get(models.User, UUID(user_id))
    if not user or not user.status:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


def require_roles(*roles: schemas.RoleEnum):
    def dependency(current_user: models.User = Depends(get_current_user)) -> models.User:
        if current_user.role.value not in {role.value for role in roles}:
            raise HTTPException(status_code=403, detail="Insufficient role permissions")
        return current_user

    return dependency


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def entity_to_dict(entity: Any, exclude: Optional[set[str]] = None) -> Dict[str, Any]:
    exclude = exclude or set()
    payload: Dict[str, Any] = {}
    for column in entity.__table__.columns:
        if column.name in exclude:
            continue
        value = getattr(entity, column.name)
        if isinstance(value, datetime):
            payload[column.name] = value.isoformat()
        elif isinstance(value, UUID):
            payload[column.name] = str(value)
        elif isinstance(value, list):
            payload[column.name] = [str(item) if isinstance(item, UUID) else item for item in value]
        elif hasattr(value, "value"):
            payload[column.name] = value.value
        else:
            payload[column.name] = value
    return payload


def get_latest_version(db: Session) -> Optional[models.TimetableVersion]:
    return (
        db.query(models.TimetableVersion)
        .order_by(models.TimetableVersion.created_at.desc(), models.TimetableVersion.generated_at.desc().nullslast())
        .first()
    )


def serialize_entry(entry: models.TimetableEntry) -> Dict[str, Any]:
    slot = entry.slot
    subject = entry.subject
    faculty = entry.faculty
    room = entry.room
    group = entry.student_group
    return {
        "id": str(entry.id),
        "timetable_version_id": str(entry.timetable_version_id),
        "subject_id": str(entry.subject_id),
        "faculty_id": str(entry.faculty_id),
        "room_id": str(entry.room_id),
        "student_group_id": str(entry.student_group_id),
        "slot_id": str(entry.slot_id),
        "subject_name": subject.name if subject else None,
        "subject_code": subject.code if subject else None,
        "subject_type": subject.type.value if subject else None,
        "subject_category": subject.category if subject else None,
        "faculty_name": faculty.name if faculty else None,
        "room_name": room.name if room else None,
        "group_name": group.name if group else None,
        "day": slot.day.value if slot else None,
        "period_index": slot.period_index if slot else None,
        "start_time": slot.start_time.isoformat() if slot else None,
        "end_time": slot.end_time.isoformat() if slot else None,
        "is_relaxed": entry.is_relaxed,
        "notes": entry.notes,
    }


def dataset_validation_report(db: Session) -> schemas.ValidationReport:
    departments = db.query(models.Department).count()
    faculties = db.query(models.Faculty).all()
    subjects = db.query(models.Subject).all()
    rooms = db.query(models.Room).count()
    groups = db.query(models.StudentGroup).count()
    slots = db.query(models.TimeSlot).count()

    blockers: List[str] = []
    warnings: List[str] = []
    passed: List[str] = []

    if departments:
        passed.append("Departments configured")
    else:
        blockers.append("At least one department is required")

    if faculties:
        passed.append("Faculty records exist")
    else:
        blockers.append("At least one faculty member is required")

    if subjects:
        passed.append("Subjects configured")
    else:
        blockers.append("At least one subject is required")

    if rooms:
        passed.append("Rooms configured")
    else:
        blockers.append("At least one room is required")

    if groups:
        passed.append("Student groups configured")
    else:
        blockers.append("At least one student group is required")

    if slots:
        passed.append("Timeslots configured")
    else:
        blockers.append("At least one timeslot is required")

    faculty_subjects = db.query(models.FacultySubject).all()
    mapped_faculty_by_subject: Dict[Any, set] = defaultdict(set)
    for relation in faculty_subjects:
        mapped_faculty_by_subject[relation.subject_id].add(relation.faculty_id)

    # Keep this in sync with TimetableScheduler candidate generation:
    # allow_any_faculty subjects can use every faculty member, while other
    # subjects require an explicit FacultySubject qualification.
    subjects_with_eligible_faculty = 0
    subjects_without_eligible_faculty = []
    for subject in subjects:
        eligible_faculty_count = (
            len(faculties)
            if subject.allow_any_faculty
            else len(mapped_faculty_by_subject.get(subject.id, set()))
        )
        if eligible_faculty_count:
            subjects_with_eligible_faculty += 1
        else:
            subjects_without_eligible_faculty.append(subject)

    for subject in subjects_without_eligible_faculty:
        blockers.append(f"Subject {subject.code} has no eligible faculty candidates")

    if subjects:
        passed.append(
            f"Faculty eligibility coverage: "
            f"{subjects_with_eligible_faculty}/{len(subjects)} subjects have eligible faculty candidates"
        )

    subjects_without_group = (
        db.query(models.Subject)
        .outerjoin(models.StudentGroupSubject, models.StudentGroupSubject.subject_id == models.Subject.id)
        .group_by(models.Subject.id)
        .having(func.count(models.StudentGroupSubject.id) == 0)
        .all()
    )
    for subject in subjects_without_group:
        warnings.append(f"Subject {subject.code} is not mapped to any student group")

    return schemas.ValidationReport(
        passed=passed,
        warnings=warnings,
        blockers=blockers,
        ready_to_generate=len(blockers) == 0,
    )


def import_rows_from_upload(file: UploadFile) -> List[Dict[str, Any]]:
    data = file.file.read()
    if file.filename and file.filename.lower().endswith(".csv"):
        stream = io.StringIO(data.decode("utf-8-sig"))
        return list(csv.DictReader(stream))
    workbook = load_workbook(io.BytesIO(data), data_only=True)
    worksheet = workbook.active
    rows = list(worksheet.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(cell).strip() if cell is not None else "" for cell in rows[0]]
    records = []
    for values in rows[1:]:
        record = {headers[index]: values[index] for index in range(len(headers)) if headers[index]}
        records.append(record)
    return records


def create_or_update_notifications(db: Session, version: models.TimetableVersion) -> int:
    notifications_created = 0
    affected_group_ids = {entry.student_group_id for entry in version.entries}
    preferences = (
        db.query(models.StudentNotificationPreference)
        .filter(models.StudentNotificationPreference.notify_on_publish.is_(True))
        .all()
    )
    for preference in preferences:
        if preference.student_group_id not in affected_group_ids:
            continue
        student_id = preference.student_id
        message = f"New timetable version {str(version.id)[:8]} published for your group"
        db.add(
            models.Notification(
                student_id=student_id,
                student_group_id=preference.student_group_id,
                timetable_version_id=version.id,
                message=message,
                channel=preference.notify_channel,
            )
        )
        notifications_created += 1
    return notifications_created


def fetch_version_or_404(db: Session, version_id: UUID) -> models.TimetableVersion:
    version = db.get(models.TimetableVersion, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Timetable version not found")
    return version


def fetch_entry_or_404(db: Session, entry_id: UUID) -> models.TimetableEntry:
    entry = db.get(models.TimetableEntry, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Timetable entry not found")
    return entry


def gemini_explanation(trace: Dict[str, Any], version: models.TimetableVersion, entry_id: UUID) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        subject = trace["subject"]["name"]
        faculty = trace["assigned_faculty"]["name"]
        room = trace["assigned_room"]["name"]
        exclusions = trace.get("excluded_faculty", [])[:2]
        if exclusions:
            reasons = "; ".join(f"{item['name']}: {item['reason']}" for item in exclusions)
            return f"{faculty} was assigned to {subject} in {room} because the trace shows the alternatives were constrained by: {reasons}."
        return f"{faculty} was assigned to {subject} in {room} because the solver trace shows the slot satisfied the binding hard constraints."

    prompt = {
        "slot_trace": trace,
        "instructions": [
            "Use only the provided structured trace.",
            "Do not invent reasons that are not present in the trace.",
            "Return one concise paragraph explaining why this assignment happened.",
        ],
    }
    payload = json.dumps(
        {
            "contents": [
                {
                    "parts": [{"text": json.dumps(prompt, indent=2)}],
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "topP": 0.8,
                "maxOutputTokens": 256,
            },
        }
    ).encode("utf-8")
    req = request.Request(
        url=f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=15) as response:
            body = json.loads(response.read().decode("utf-8"))
        candidates = body.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            if parts:
                return parts[0].get("text", "Explanation unavailable.")
    except error.URLError:
        pass
    return f"Explanation unavailable for entry {entry_id}."


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

@router.post("/auth/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role.value})
    return schemas.TokenResponse(access_token=token)


@router.get("/auth/profile", response_model=schemas.UserProfile)
def profile(current_user: models.User = Depends(get_current_user)):
    return current_user


@router.post("/auth/logout")
def logout(current_user: models.User = Depends(get_current_user)):
    return {"message": "Logged out successfully"}


# ---------------------------------------------------------------------------
# Summary and validation
# ---------------------------------------------------------------------------

@router.get("/dashboard/summary", response_model=schemas.DashboardSummary)
def dashboard_summary(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return schemas.DashboardSummary(
        departments=db.query(models.Department).count(),
        faculty=db.query(models.Faculty).count(),
        subjects=db.query(models.Subject).count(),
        rooms=db.query(models.Room).count(),
        student_groups=db.query(models.StudentGroup).count(),
        timetable_versions=db.query(models.TimetableVersion).count(),
        published_versions=db.query(models.TimetableVersion).filter(models.TimetableVersion.status == models.TimetableStatusEnum.PUBLISHED).count(),
        notifications=db.query(models.Notification).filter(models.Notification.student_id == current_user.id).count(),
    )


@router.get("/data/validate", response_model=schemas.ValidationReport)
def validate_data(db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    return dataset_validation_report(db)


@router.post("/data/import", response_model=schemas.DataImportResponse)
def import_data(
    entity: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    rows = import_rows_from_upload(file)
    imported = 0
    warnings: List[str] = []

    if entity == "departments":
        for row in rows:
            db.add(models.Department(name=str(row["name"]), code=str(row["code"])))
            imported += 1
    elif entity == "rooms":
        for row in rows:
            db.add(
                models.Room(
                    name=str(row["name"]),
                    type=models.RoomTypeEnum[str(row["type"])] if str(row["type"]) in models.RoomTypeEnum.__members__ else models.RoomTypeEnum.LECTURE_HALL,
                    capacity=int(row["capacity"]),
                    equipment_tags=[tag.strip() for tag in str(row.get("equipment_tags", "")).split(",") if tag],
                )
            )
            imported += 1
    elif entity == "subjects":
        for row in rows:
            db.add(
                models.Subject(
                    name=str(row["name"]),
                    code=str(row["code"]),
                    department_id=UUID(str(row["department_id"])),
                    credit_hours=int(row["credit_hours"]),
                    sessions_per_week=int(row["sessions_per_week"]),
                    type=models.SubjectTypeEnum[str(row["type"])] if str(row["type"]) in models.SubjectTypeEnum.__members__ else models.SubjectTypeEnum.THEORY,
                    requires_room_type=models.RoomTypeEnum[str(row["requires_room_type"])] if str(row["requires_room_type"]) in models.RoomTypeEnum.__members__ else models.RoomTypeEnum.LECTURE_HALL,
                )
            )
            imported += 1
    elif entity == "student-groups":
        for row in rows:
            db.add(
                models.StudentGroup(
                    name=str(row["name"]),
                    department_id=UUID(str(row["department_id"])),
                    size=int(row["size"]),
                )
            )
            imported += 1
    elif entity == "faculty":
        for row in rows:
            db.add(
                models.Faculty(
                    name=str(row["name"]),
                    email=str(row["email"]),
                    designation=str(row.get("designation") or ""),
                    department_id=UUID(str(row["department_id"])),
                    max_hours_per_week=int(row.get("max_hours_per_week") or 18),
                    max_hours_per_day=int(row.get("max_hours_per_day") or 4),
                )
            )
            imported += 1
    else:
        raise HTTPException(status_code=400, detail="Unsupported entity")

    db.commit()
    return schemas.DataImportResponse(imported=imported, entity=entity, warnings=warnings)


# ---------------------------------------------------------------------------
# Generic CRUD helpers
# ---------------------------------------------------------------------------

def create_entity(db: Session, model_cls, payload: dict):
    entity = model_cls(**payload)
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


def update_entity(db: Session, entity, payload: dict):
    for key, value in payload.items():
        if value is not None:
            setattr(entity, key, value)
    db.commit()
    db.refresh(entity)
    return entity


# Departments
@router.get("/departments/", response_model=List[schemas.DepartmentResponse])
def list_departments(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.Department).order_by(models.Department.code).all()


@router.post("/departments/", response_model=schemas.DepartmentResponse)
def add_department(payload: schemas.DepartmentCreate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    return create_entity(db, models.Department, payload.model_dump())


@router.put("/departments/{department_id}", response_model=schemas.DepartmentResponse)
def edit_department(department_id: UUID, payload: schemas.DepartmentUpdate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    department = db.get(models.Department, department_id)
    if not department:
        raise HTTPException(status_code=404, detail="Department not found")
    return update_entity(db, department, payload.model_dump(exclude_unset=True))


@router.delete("/departments/{department_id}")
def remove_department(department_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    department = db.get(models.Department, department_id)
    if not department:
        raise HTTPException(status_code=404, detail="Department not found")
    db.delete(department)
    db.commit()
    return {"deleted": True}


# Faculty
@router.get("/faculty/", response_model=List[schemas.FacultyResponse])
def list_faculty(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    faculty_rows = db.query(models.Faculty).order_by(models.Faculty.name).all()
    result = []
    for faculty in faculty_rows:
        payload = schemas.FacultyResponse.model_validate(faculty, from_attributes=True).model_dump()
        payload["expertise_subject_ids"] = [relation.subject_id for relation in faculty.expertise_subjects]
        result.append(payload)
    return result


@router.post("/faculty/", response_model=schemas.FacultyResponse)
def add_faculty(payload: schemas.FacultyCreate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    faculty = models.Faculty(
        name=payload.name,
        email=payload.email,
        designation=payload.designation,
        department_id=payload.department_id,
        max_hours_per_week=payload.max_hours_per_week,
        max_hours_per_day=payload.max_hours_per_day,
        unavailable_slots=list(payload.unavailable_slots),
        preferred_slots=list(payload.preferred_slots),
    )
    db.add(faculty)
    db.flush()
    for subject_id in payload.expertise_subject_ids:
        db.add(models.FacultySubject(faculty_id=faculty.id, subject_id=subject_id))
    db.commit()
    db.refresh(faculty)
    result = schemas.FacultyResponse.model_validate(faculty, from_attributes=True).model_dump()
    result["expertise_subject_ids"] = payload.expertise_subject_ids
    return result


@router.put("/faculty/{faculty_id}", response_model=schemas.FacultyResponse)
def edit_faculty(faculty_id: UUID, payload: schemas.FacultyUpdate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    faculty = db.get(models.Faculty, faculty_id)
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty not found")
    data = payload.model_dump(exclude_unset=True)
    expertise_subject_ids = data.pop("expertise_subject_ids", None)
    update_entity(db, faculty, data)
    if expertise_subject_ids is not None:
        db.query(models.FacultySubject).filter(models.FacultySubject.faculty_id == faculty.id).delete()
        for subject_id in expertise_subject_ids:
            db.add(models.FacultySubject(faculty_id=faculty.id, subject_id=subject_id))
        db.commit()
    result = schemas.FacultyResponse.model_validate(faculty, from_attributes=True).model_dump()
    result["expertise_subject_ids"] = [relation.subject_id for relation in faculty.expertise_subjects]
    return result


@router.delete("/faculty/{faculty_id}")
def remove_faculty(faculty_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    faculty = db.get(models.Faculty, faculty_id)
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty not found")
    db.delete(faculty)
    db.commit()
    return {"deleted": True}


# Subjects
@router.get("/subjects/", response_model=List[schemas.SubjectResponse])
def list_subjects(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.Subject).order_by(models.Subject.code).all()


@router.post("/subjects/", response_model=schemas.SubjectResponse)
def add_subject(payload: schemas.SubjectCreate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    return create_entity(db, models.Subject, payload.model_dump())


@router.put("/subjects/{subject_id}", response_model=schemas.SubjectResponse)
def edit_subject(subject_id: UUID, payload: schemas.SubjectUpdate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    subject = db.get(models.Subject, subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    return update_entity(db, subject, payload.model_dump(exclude_unset=True))


@router.delete("/subjects/{subject_id}")
def remove_subject(subject_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    subject = db.get(models.Subject, subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    db.delete(subject)
    db.commit()
    return {"deleted": True}


# Rooms
@router.get("/rooms/", response_model=List[schemas.RoomResponse])
def list_rooms(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.Room).order_by(models.Room.name).all()


@router.post("/rooms/", response_model=schemas.RoomResponse)
def add_room(payload: schemas.RoomCreate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    return create_entity(db, models.Room, payload.model_dump())


@router.put("/rooms/{room_id}", response_model=schemas.RoomResponse)
def edit_room(room_id: UUID, payload: schemas.RoomUpdate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    room = db.get(models.Room, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    return update_entity(db, room, payload.model_dump(exclude_unset=True))


@router.delete("/rooms/{room_id}")
def remove_room(room_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    room = db.get(models.Room, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    db.delete(room)
    db.commit()
    return {"deleted": True}


# Student groups
@router.get("/student-groups/", response_model=List[schemas.StudentGroupResponse])
def list_student_groups(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    groups = db.query(models.StudentGroup).order_by(models.StudentGroup.name).all()
    result = []
    for group in groups:
        payload = schemas.StudentGroupResponse.model_validate(group, from_attributes=True).model_dump()
        payload["subject_ids"] = [relation.subject_id for relation in group.subjects]
        result.append(payload)
    return result


@router.post("/student-groups/", response_model=schemas.StudentGroupResponse)
def add_student_group(payload: schemas.StudentGroupCreate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    group = models.StudentGroup(
        name=payload.name,
        department_id=payload.department_id,
        size=payload.size,
    )
    db.add(group)
    db.flush()
    for subject_id in payload.subject_ids:
        db.add(models.StudentGroupSubject(student_group_id=group.id, subject_id=subject_id))
    db.commit()
    db.refresh(group)
    result = schemas.StudentGroupResponse.model_validate(group, from_attributes=True).model_dump()
    result["subject_ids"] = payload.subject_ids
    return result


@router.put("/student-groups/{group_id}", response_model=schemas.StudentGroupResponse)
def edit_student_group(group_id: UUID, payload: schemas.StudentGroupUpdate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    group = db.get(models.StudentGroup, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Student group not found")
    data = payload.model_dump(exclude_unset=True)
    subject_ids = data.pop("subject_ids", None)
    update_entity(db, group, data)
    if subject_ids is not None:
        db.query(models.StudentGroupSubject).filter(models.StudentGroupSubject.student_group_id == group.id).delete()
        for subject_id in subject_ids:
            db.add(models.StudentGroupSubject(student_group_id=group.id, subject_id=subject_id))
        db.commit()
    result = schemas.StudentGroupResponse.model_validate(group, from_attributes=True).model_dump()
    result["subject_ids"] = [relation.subject_id for relation in group.subjects]
    return result


@router.delete("/student-groups/{group_id}")
def remove_student_group(group_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    group = db.get(models.StudentGroup, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Student group not found")
    db.delete(group)
    db.commit()
    return {"deleted": True}


# Timeslots
@router.get("/timeslots/", response_model=List[schemas.TimeSlotResponse])
def list_timeslots(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.TimeSlot).order_by(models.TimeSlot.day, models.TimeSlot.period_index).all()


@router.post("/timeslots/", response_model=schemas.TimeSlotResponse)
def add_timeslot(payload: schemas.TimeSlotCreate, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    return create_entity(db, models.TimeSlot, payload.model_dump())


@router.delete("/timeslots/{slot_id}")
def remove_timeslot(slot_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    slot = db.get(models.TimeSlot, slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Timeslot not found")
    db.delete(slot)
    db.commit()
    return {"deleted": True}


# Notification preferences
@router.post("/notifications/preference", response_model=schemas.NotificationPreferenceResponse)
def upsert_notification_preference(payload: schemas.NotificationPreferenceCreate, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    preference = (
        db.query(models.StudentNotificationPreference)
        .filter(
            models.StudentNotificationPreference.student_id == payload.student_id,
            models.StudentNotificationPreference.student_group_id == payload.student_group_id,
        )
        .first()
    )
    if preference:
        update_entity(db, preference, payload.model_dump())
        return preference
    return create_entity(db, models.StudentNotificationPreference, payload.model_dump())


@router.get("/notifications/{student_id}", response_model=List[schemas.NotificationResponse])
def list_notifications(student_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    notifications = (
        db.query(models.Notification)
        .filter(models.Notification.student_id == student_id)
        .order_by(models.Notification.created_at.desc())
        .all()
    )
    return notifications


# Change requests
@router.post("/change-requests", response_model=schemas.ChangeRequestResponse)
def create_change_request(payload: schemas.ChangeRequestCreate, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    change_request = models.ChangeRequest(
        requested_by=current_user.id,
        faculty_id=payload.faculty_id,
        date_range=payload.date_range,
        reason=payload.reason,
        status=models.ChangeRequestStatusEnum.PENDING,
        impact_summary={},
    )
    db.add(change_request)
    db.commit()
    db.refresh(change_request)
    return change_request


@router.get("/change-requests", response_model=List[schemas.ChangeRequestResponse])
def list_change_requests(status: Optional[str] = None, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator))):
    query = db.query(models.ChangeRequest)
    if status:
        query = query.filter(models.ChangeRequest.status == models.ChangeRequestStatusEnum(status.upper()))
    return query.order_by(models.ChangeRequest.created_at.desc()).all()


@router.post("/change-requests/{request_id}/approve", response_model=schemas.ChangeRequestResponse)
def approve_change_request(request_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    change_request = db.get(models.ChangeRequest, request_id)
    if not change_request:
        raise HTTPException(status_code=404, detail="Change request not found")
    change_request.status = models.ChangeRequestStatusEnum.APPROVED
    db.commit()
    db.refresh(change_request)
    return change_request


@router.post("/change-requests/{request_id}/reject", response_model=schemas.ChangeRequestResponse)
def reject_change_request(request_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    change_request = db.get(models.ChangeRequest, request_id)
    if not change_request:
        raise HTTPException(status_code=404, detail="Change request not found")
    change_request.status = models.ChangeRequestStatusEnum.REJECTED
    db.commit()
    db.refresh(change_request)
    return change_request


# ---------------------------------------------------------------------------
# Timetable generation and versioning
# ---------------------------------------------------------------------------

def _run_generation_job(job_id: str, timeout_seconds: int, fixed_version_id: Optional[UUID], locked_entry_ids: Optional[List[UUID]], affected_faculty_ids: Optional[List[UUID]], ui_constraints: Optional[List[Dict[str, Any]]] = None):
    db = SessionLocal()
    try:
        with jobs_lock:
            jobs[job_id]["status"] = "running"
        scheduler = TimetableScheduler(db)
        result = scheduler.generate_timetable(
            timeout_seconds=timeout_seconds,
            fixed_version_id=fixed_version_id,
            locked_entry_ids=locked_entry_ids,
            affected_faculty_ids=affected_faculty_ids,
            ui_constraints=ui_constraints,
        )
        if result.version is None:
            with jobs_lock:
                jobs[job_id].update(
                    {
                        "status": "failed",
                        "message": "Timetable generation failed",
                        "solver_status": result.status.value,
                        "conflict_report": result.conflict_report,
                        "summary": result.summary,
                    }
                )
            return
        with jobs_lock:
            jobs[job_id].update(
                {
                    "status": "completed",
                    "message": "Timetable generated successfully",
                    "version_id": result.version.id,
                    "solver_status": result.status.value,
                    "conflict_report": result.conflict_report,
                    "summary": result.summary,
                }
            )
    except Exception as exc:  # pragma: no cover - surfaced in job response
        with jobs_lock:
            jobs[job_id].update({"status": "failed", "message": str(exc)})
    finally:
        db.close()


@router.post("/timetable/generate", response_model=schemas.GenerationJobResponse)
def generate_timetable(
    payload: schemas.GenerationRequest = Body(default_factory=schemas.GenerationRequest),
    constraints: Optional[List[Dict[str, Any]]] = Body(None, alias="constraints"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    job_id = str(uuid4())
    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "message": "Generation job queued",
            "summary": {},
            "conflict_report": {},
        }
    latest = get_latest_version(db)
    threading.Thread(
        target=_run_generation_job,
        args=(job_id, payload.timeout_seconds, latest.id if payload.prefer_partial and latest else None, None, None, constraints),
        daemon=True,
    ).start()
    return schemas.GenerationJobResponse(job_id=job_id, status="queued", message="Generation job queued")


@router.get("/timetable/status/{job_id}", response_model=schemas.GenerationJobResponse)
def generation_status(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return schemas.GenerationJobResponse(**job)


# ---------------------------------------------------------------------------
# Version listing helpers
# ---------------------------------------------------------------------------

@router.get("/timetable/versions", response_model=List[schemas.TimetableVersionResponse])
def list_versions(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.TimetableVersion).order_by(models.TimetableVersion.generated_at.desc().nullslast()).all()


@router.get("/timetable/latest", response_model=Optional[schemas.TimetableVersionResponse])
def latest_version(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return get_latest_version(db)


# ---------------------------------------------------------------------------
# Timetable entry helpers
# ---------------------------------------------------------------------------

@router.get("/timetable/{version_id}")
def get_timetable(version_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    version = fetch_version_or_404(db, version_id)
    entries = [serialize_entry(entry) for entry in version.entries]
    return {
        "version": schemas.TimetableVersionResponse.model_validate(version, from_attributes=True).model_dump(),
        "entries": entries,
    }


@router.get("/timetable/{version_id}/faculty/{faculty_id}")
def get_faculty_timetable(version_id: UUID, faculty_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    entries = (
        db.query(models.TimetableEntry)
        .filter(models.TimetableEntry.timetable_version_id == version_id, models.TimetableEntry.faculty_id == faculty_id)
        .all()
    )
    return [serialize_entry(entry) for entry in entries]


@router.get("/timetable/{version_id}/room/{room_id}")
def get_room_timetable(version_id: UUID, room_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    entries = (
        db.query(models.TimetableEntry)
        .filter(models.TimetableEntry.timetable_version_id == version_id, models.TimetableEntry.room_id == room_id)
        .all()
    )
    return [serialize_entry(entry) for entry in entries]


@router.get("/timetable/{version_id}/department/{department_id}")
def get_department_timetable(version_id: UUID, department_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    entries = (
        db.query(models.TimetableEntry)
        .join(models.Subject, models.Subject.id == models.TimetableEntry.subject_id)
        .filter(models.TimetableEntry.timetable_version_id == version_id, models.Subject.department_id == department_id)
        .all()
    )
    return [serialize_entry(entry) for entry in entries]


@router.post("/timetable/{version_id}/publish", response_model=schemas.TimetableVersionResponse)
def publish_timetable(version_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    version = fetch_version_or_404(db, version_id)
    db.query(models.TimetableVersion).filter(models.TimetableVersion.id != version.id, models.TimetableVersion.status == models.TimetableStatusEnum.PUBLISHED).update(
        {"status": models.TimetableStatusEnum.ARCHIVED}, synchronize_session=False
    )
    version.status = models.TimetableStatusEnum.PUBLISHED
    db.commit()
    create_or_update_notifications(db, version)
    db.commit()
    db.refresh(version)
    return version


@router.post("/timetable/{version_id}/rollback", response_model=schemas.TimetableVersionResponse)
def rollback_timetable(version_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin))):
    source = fetch_version_or_404(db, version_id)
    clone = models.TimetableVersion(
        status=models.TimetableStatusEnum.PUBLISHED,
        generated_at=datetime.utcnow(),
        generation_time_ms=source.generation_time_ms,
        solver_status=source.solver_status,
        source_version_id=source.id,
        summary_json=source.summary_json,
        constraint_report_json=source.constraint_report_json,
        trace_cache_json=source.trace_cache_json,
        explanation_cache_json=source.explanation_cache_json,
    )
    db.add(clone)
    db.flush()
    for entry in source.entries:
        db.add(
            models.TimetableEntry(
                timetable_version_id=clone.id,
                subject_id=entry.subject_id,
                faculty_id=entry.faculty_id,
                room_id=entry.room_id,
                student_group_id=entry.student_group_id,
                slot_id=entry.slot_id,
                is_relaxed=entry.is_relaxed,
                notes=entry.notes,
            )
        )
    db.commit()
    db.refresh(clone)
    return clone


@router.post("/timetable/{version_id}/regenerate", response_model=schemas.GenerationJobResponse)
def regenerate_timetable(
    version_id: UUID,
    payload: Dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    version = fetch_version_or_404(db, version_id)
    job_id = str(uuid4())
    locked_entry_ids = [UUID(item) for item in payload.get("locked_entry_ids", [])]
    affected_faculty_ids = [UUID(item) for item in payload.get("affected_faculty_ids", [])]
    constraints = payload.get("constraints", None)
    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "message": "Partial regeneration queued",
            "summary": {},
            "conflict_report": {},
        }
    threading.Thread(
        target=_run_generation_job,
        args=(job_id, int(payload.get("timeout_seconds", 60)), version.id, locked_entry_ids, affected_faculty_ids, constraints),
        daemon=True,
    ).start()
    return schemas.GenerationJobResponse(job_id=job_id, status="queued", message="Partial regeneration queued")


# ---------------------------------------------------------------------------
# Explainability
# ---------------------------------------------------------------------------

@router.post("/explain/slot", response_model=schemas.ExplainSlotResponse)
def explain_slot(payload: schemas.ExplainSlotRequest, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    entry = fetch_entry_or_404(db, payload.entry_id)
    version = fetch_version_or_404(db, entry.timetable_version_id)
    cache = version.explanation_cache_json or {}
    trace = (version.trace_cache_json or {}).get(str(entry.id))
    if not trace:
        scheduler = TimetableScheduler(db)
        trace = scheduler.build_trace_for_entry(entry)
        version.trace_cache_json = version.trace_cache_json or {}
        version.trace_cache_json[str(entry.id)] = trace
        db.commit()
    if str(entry.id) in cache:
        return schemas.ExplainSlotResponse(entry_id=entry.id, explanation=cache[str(entry.id)], trace=trace, cached=True)
    explanation = gemini_explanation(trace, version, entry.id)
    version.explanation_cache_json = version.explanation_cache_json or {}
    version.explanation_cache_json[str(entry.id)] = explanation
    db.commit()
    return schemas.ExplainSlotResponse(entry_id=entry.id, explanation=explanation, trace=trace, cached=False)


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

@router.get("/reports/utilization/{version_id}", response_model=schemas.ReportResponse)
def utilization_report(version_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    version = fetch_version_or_404(db, version_id)
    rooms = db.query(models.Room).all()
    room_usage = defaultdict(int)
    for entry in version.entries:
        room_usage[entry.room_id] += 1
    items = []
    for room in rooms:
        items.append(
            schemas.UtilizationItem(
                label=room.name,
                value=round((room_usage[room.id] / max(1, len(version.entries))) * 100, 2),
            )
        )
    return schemas.ReportResponse(
        version_id=version.id,
        title="Resource Utilization Report",
        generated_at=datetime.utcnow(),
        items=items,
        details={"entries": len(version.entries), "rooms": len(rooms)},
    )


@router.get("/reports/conflicts/{version_id}", response_model=schemas.ReportResponse)
def conflict_report(version_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    version = fetch_version_or_404(db, version_id)
    return schemas.ReportResponse(
        version_id=version.id,
        title="Constraint Conflict Report",
        generated_at=datetime.utcnow(),
        items=[schemas.UtilizationItem(label=key, value=float(len(value))) for key, value in (version.constraint_report_json or {}).items() if isinstance(value, list)],
        details=version.constraint_report_json or {},
    )


@router.get("/timetable/{version_id}/export/pdf")
def export_pdf(version_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    version = fetch_version_or_404(db, version_id)
    buffer = io.BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=landscape(letter))
    rows = [["Day", "Period", "Subject", "Faculty", "Room", "Group"]]
    for entry in version.entries:
        slot = entry.slot
        rows.append([
            slot.day.value,
            str(slot.period_index),
            entry.subject.name,
            entry.faculty.name,
            entry.room.name,
            entry.student_group.name,
        ])
    styles = getSampleStyleSheet()
    table = Table(rows, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563eb")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]
        )
    )
    document.build([Paragraph("Timetable Report", styles["Title"]), Spacer(1, 12), table])
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="timetable-{version_id}.pdf"'},
    )


@router.get("/timetable/{version_id}/export/excel")
def export_excel(version_id: UUID, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    version = fetch_version_or_404(db, version_id)
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Timetable"
    sheet.append(["Day", "Period", "Subject", "Faculty", "Room", "Group"])
    for entry in version.entries:
        slot = entry.slot
        sheet.append([
            slot.day.value,
            slot.period_index,
            entry.subject.name,
            entry.faculty.name,
            entry.room.name,
            entry.student_group.name,
        ])
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="timetable-{version_id}.xlsx"'},
    )


# ---------------------------------------------------------------------------
# Root helper
# ---------------------------------------------------------------------------

@router.get("/health")
def health_check():
    return {"status": "ok"}


# ============================================================================
# ENHANCED CRUD ENDPOINTS WITH CONSTRAINT VALIDATION
# These endpoints enforce all hard constraints (HC-1 through HC-10)
# ============================================================================

# ---------------------------------------------------------------------------
# FACULTY ENDPOINTS
# ---------------------------------------------------------------------------

@router.post("/faculty")
def create_faculty_with_validation(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    """
    Create faculty with constraint validation (HC-10: workload limits).
    
    Request body:
    {
        "name": str,
        "email": str,
        "designation": str,
        "department_id": UUID,
        "max_hours_per_week": int (default 40),
        "max_hours_per_day": int (default 8)
    }
    """
    try:
        validator = DataValidator(db)
        
        faculty, validation_result = validator.create_faculty(
            name=payload.get("name"),
            email=payload.get("email"),
            designation=payload.get("designation"),
            department_id=UUID(payload.get("department_id")),
            max_hours_per_week=payload.get("max_hours_per_week", 40),
            max_hours_per_day=payload.get("max_hours_per_day", 8),
        )
        
        if not faculty:
            errors = [f"{e.code}: {e.message}" for e in validation_result.errors]
            raise HTTPException(
                status_code=400,
                detail=f"Constraint validation failed: {'; '.join(errors)}"
            )
        
        db.commit()
        return entity_to_dict(faculty)
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid input: {str(e)}")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create faculty: {str(e)}")


@router.post("/faculty/{faculty_id}/assign-subject/{subject_id}")
def assign_subject_to_faculty_with_validation(
    faculty_id: str,
    subject_id: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    """
    Assign subject to faculty with HC-1 validation:
    - Faculty max 2 theory subjects
    - Faculty max 1 lab subject
    - 2 theory subjects must be from DIFFERENT classes
    
    Returns: assignment details and validation result
    """
    try:
        validator = DataValidator(db)
        
        faculty_obj, validation_result = validator.assign_subject_to_faculty(
            faculty_id=UUID(faculty_id),
            subject_id=UUID(subject_id),
        )
        
        if not faculty_obj:
            errors = [f"{e.code}: {e.message}" for e in validation_result.errors]
            raise HTTPException(
                status_code=400,
                detail=f"HC-1 Constraint violation: {'; '.join(errors)}"
            )
        
        # Include warnings if any
        warnings = [f"{w.code}: {w.message}" for w in validation_result.warnings]
        
        db.commit()
        
        faculty = db.query(models.Faculty).filter(models.Faculty.id == UUID(faculty_id)).first()
        subject = db.query(models.Subject).filter(models.Subject.id == UUID(subject_id)).first()
        
        return {
            "status": "success",
            "faculty": entity_to_dict(faculty),
            "subject": entity_to_dict(subject),
            "warnings": warnings,
            "faculty_by_class": {
                class_name: [s.code for s in subjects]
                for class_name, subjects in validator.get_faculty_by_class(UUID(faculty_id)).items()
            }
        }
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid UUID: {str(e)}")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to assign subject: {str(e)}")


# ---------------------------------------------------------------------------
# SUBJECT ENDPOINTS
# ---------------------------------------------------------------------------

@router.post("/subject")
def create_subject_with_validation(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    """
    Create subject with constraint validation (HC-5: periods, HC-6: consecutive labs).
    
    Request body:
    {
        "name": str,
        "code": str,
        "department_id": UUID,
        "credit_hours": int,
        "sessions_per_week": int,
        "type": "THEORY" or "LAB",
        "requires_room_type": "LECTURE_HALL" or "LAB",
        "consecutive_lab": bool (default false),
        "category": str (default "REGULAR"),
        "allow_any_faculty": bool (default false)
    }
    """
    try:
        validator = DataValidator(db)
        
        subject, validation_result = validator.create_subject(
            name=payload.get("name"),
            code=payload.get("code"),
            department_id=UUID(payload.get("department_id")),
            credit_hours=payload.get("credit_hours"),
            sessions_per_week=payload.get("sessions_per_week"),
            subject_type=models.SubjectTypeEnum(payload.get("type")),
            requires_room_type=models.RoomTypeEnum(payload.get("requires_room_type")),
            consecutive_lab=payload.get("consecutive_lab", False),
            category=payload.get("category", "REGULAR"),
            allow_any_faculty=payload.get("allow_any_faculty", False),
        )
        
        if not subject:
            errors = [f"{e.code}: {e.message}" for e in validation_result.errors]
            raise HTTPException(
                status_code=400,
                detail=f"HC-5/HC-6 Constraint violation: {'; '.join(errors)}"
            )
        
        db.commit()
        return entity_to_dict(subject)
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid input: {str(e)}")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create subject: {str(e)}")


# ---------------------------------------------------------------------------
# ROOM ENDPOINTS
# ---------------------------------------------------------------------------

@router.post("/room")
def create_room_with_validation(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    """
    Create room with constraint validation (HC-7: capacity and type).
    
    Request body:
    {
        "name": str,
        "type": "LECTURE_HALL" or "LAB",
        "capacity": int,
        "equipment_tags": list[str] (optional)
    }
    """
    try:
        validator = DataValidator(db)
        
        room, validation_result = validator.create_room(
            name=payload.get("name"),
            room_type=models.RoomTypeEnum(payload.get("type")),
            capacity=payload.get("capacity"),
            equipment_tags=payload.get("equipment_tags"),
        )
        
        if not room:
            errors = [f"{e.code}: {e.message}" for e in validation_result.errors]
            raise HTTPException(
                status_code=400,
                detail=f"HC-7 Constraint violation: {'; '.join(errors)}"
            )
        
        db.commit()
        return entity_to_dict(room)
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid input: {str(e)}")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create room: {str(e)}")


# ---------------------------------------------------------------------------
# TIMESLOT ENDPOINTS
# ---------------------------------------------------------------------------

@router.post("/timeslot")
def create_timeslot_with_validation(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    """
    Create timeslot with constraint validation (HC-4: period and time).
    
    Request body:
    {
        "day": "MON" | "TUE" | "WED" | "THU" | "FRI" | "SAT",
        "period_index": int (1-7),
        "start_time": "HH:MM" (time string),
        "end_time": "HH:MM" (time string)
    }
    """
    try:
        from datetime import time
        
        validator = DataValidator(db)
        
        # Parse time strings
        start_str = payload.get("start_time")
        end_str = payload.get("end_time")
        
        start_time = datetime.strptime(start_str, "%H:%M").time() if isinstance(start_str, str) else start_str
        end_time = datetime.strptime(end_str, "%H:%M").time() if isinstance(end_str, str) else end_str
        
        slot, validation_result = validator.create_timeslot(
            day=models.DayEnum(payload.get("day")),
            period_index=payload.get("period_index"),
            start_time=start_time,
            end_time=end_time,
        )
        
        if not slot:
            errors = [f"{e.code}: {e.message}" for e in validation_result.errors]
            raise HTTPException(
                status_code=400,
                detail=f"HC-4 Constraint violation: {'; '.join(errors)}"
            )
        
        db.commit()
        return entity_to_dict(slot)
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid input: {str(e)}")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create timeslot: {str(e)}")


# ---------------------------------------------------------------------------
# DATA VALIDATION ENDPOINT
# ---------------------------------------------------------------------------

@router.get("/data/validate-all")
def validate_all_data(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles(schemas.RoleEnum.admin, schemas.RoleEnum.coordinator)),
):
    """
    Validate entire database for constraint compliance (HC-1 through HC-10).
    
    Returns: Validation report with all errors and warnings
    """
    try:
        validator = DataValidator(db)
        report = validator.get_validation_report()
        return report
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Validation failed: {str(e)}")


@router.get("/faculty/{faculty_id}/assignments")
def get_faculty_assignments(
    faculty_id: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Get faculty's subject assignments organized by class, with HC-1 compliance info.
    """
    try:
        validator = DataValidator(db)
        fac_id = UUID(faculty_id)
        
        faculty = db.query(models.Faculty).filter(models.Faculty.id == fac_id).first()
        if not faculty:
            raise HTTPException(status_code=404, detail="Faculty not found")
        
        theory_subjects = validator.get_faculty_theory_subjects(fac_id)
        lab_subjects = validator.get_faculty_lab_subjects(fac_id)
        by_class = validator.get_faculty_by_class(fac_id)
        
        return {
            "faculty_id": str(fac_id),
            "faculty_name": faculty.name,
            "theory_count": len(theory_subjects),
            "lab_count": len(lab_subjects),
            "theory_subjects": [entity_to_dict(s) for s in theory_subjects],
            "lab_subjects": [entity_to_dict(s) for s in lab_subjects],
            "subjects_by_class": {
                class_name: [entity_to_dict(s) for s in subjects]
                for class_name, subjects in by_class.items()
            },
            "hc1_compliance": {
                "has_multiple_theory_in_same_class": any(len(v) > 1 for v in by_class.values()),
                "theory_count_valid": len(theory_subjects) <= 2,
                "lab_count_valid": len(lab_subjects) <= 2,
            }
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid UUID: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get assignments: {str(e)}")
