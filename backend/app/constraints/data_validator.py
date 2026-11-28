"""
DATA VALIDATOR MODULE
Helper functions for validating and creating timetable data.
This module provides safe data creation that enforces all constraints.
Used by: API endpoints, seed.py, and UI
"""

from typing import Dict, List, Optional, Tuple
from uuid import UUID
from sqlalchemy.orm import Session

from app import models
from app.constraints.converter import HardConstraintValidator, ValidationResult, ValidationError


class DataValidator:
    """
    Centralized data validation for all entity creation and updates.
    Ensures constraints are enforced regardless of data source (UI, API, seed.py).
    """

    def __init__(self, db: Session):
        self.db = db
        self.constraint_validator = HardConstraintValidator(db)

    # ========================================================================
    # FACULTY OPERATIONS
    # ========================================================================

    def create_faculty(
        self,
        name: str,
        email: str,
        designation: str,
        department_id: UUID,
        max_hours_per_week: int = 40,
        max_hours_per_day: int = 8,
    ) -> Tuple[Optional[models.Faculty], Optional[ValidationResult]]:
        """
        Create faculty with constraint validation.
        
        Returns:
            (faculty_object, validation_result)
            If validation_result.has_blocking_errors(), faculty_object will be None
        """
        faculty = models.Faculty(
            name=name,
            email=email,
            designation=designation,
            department_id=department_id,
            max_hours_per_week=max_hours_per_week,
            max_hours_per_day=max_hours_per_day,
        )
        
        # Validate workload limits
        validation_result = self.constraint_validator.validate_faculty_workload(faculty)
        
        if validation_result.has_blocking_errors():
            return None, validation_result
        
        try:
            self.db.add(faculty)
            self.db.flush()
            return faculty, validation_result
        except Exception as e:
            validation_result.errors.append(ValidationError(
                code="DB_ERROR",
                message=f"Failed to create faculty: {str(e)}",
                severity="ERROR",
                entity_id=None,
                entity_type="Faculty"
            ))
            validation_result.is_valid = False
            return None, validation_result

    def assign_subject_to_faculty(
        self,
        faculty_id: UUID,
        subject_id: UUID,
    ) -> Tuple[Optional[models.FacultySubject], Optional[ValidationResult]]:
        """
        Assign subject to faculty with constraint validation (HC-1).
        
        HC-1 CHECKS:
        - Faculty max 2 theory subjects
        - Faculty max 1 lab subject (with warning for additional)
        - 2 theory subjects must be from DIFFERENT classes
        
        Returns:
            (faculty_subject_object, validation_result)
            If validation_result.has_blocking_errors(), object will be None
        """
        # Validate the assignment
        validation_result = self.constraint_validator.validate_faculty_assignment(
            faculty_id, subject_id
        )
        
        if validation_result.has_blocking_errors():
            return None, validation_result
        
        try:
            faculty_subject = models.FacultySubject(
                faculty_id=faculty_id,
                subject_id=subject_id,
            )
            self.db.add(faculty_subject)
            self.db.flush()
            return faculty_subject, validation_result
        except Exception as e:
            validation_result.errors.append(ValidationError(
                code="DB_ERROR",
                message=f"Failed to assign subject to faculty: {str(e)}",
                severity="ERROR",
                entity_id=str(faculty_id),
                entity_type="Faculty"
            ))
            validation_result.is_valid = False
            return None, validation_result

    # ========================================================================
    # SUBJECT OPERATIONS
    # ========================================================================

    def create_subject(
        self,
        name: str,
        code: str,
        department_id: UUID,
        credit_hours: int,
        sessions_per_week: int,
        subject_type: models.SubjectTypeEnum,
        requires_room_type: models.RoomTypeEnum,
        consecutive_lab: bool = False,
        category: str = "REGULAR",
        allow_any_faculty: bool = False,
    ) -> Tuple[Optional[models.Subject], Optional[ValidationResult]]:
        """
        Create subject with constraint validation (HC-5, HC-6).
        
        HC-5 CHECKS:
        - Theory: 1-5 sessions/week
        - Lab: 1-4 sessions/week
        
        HC-6 CHECKS:
        - If consecutive_lab=True, sessions must be even (2, 4, etc.)
        
        Returns:
            (subject_object, validation_result)
        """
        subject = models.Subject(
            name=name,
            code=code,
            department_id=department_id,
            credit_hours=credit_hours,
            sessions_per_week=sessions_per_week,
            type=subject_type,
            requires_room_type=requires_room_type,
            consecutive_lab=consecutive_lab,
            category=category,
            allow_any_faculty=allow_any_faculty,
        )
        
        # Validate periods and lab configuration
        validation_result = self.constraint_validator.validate_subject_periods(subject)
        
        if validation_result.has_blocking_errors():
            return None, validation_result
        
        try:
            self.db.add(subject)
            self.db.flush()
            return subject, validation_result
        except Exception as e:
            validation_result.errors.append(ValidationError(
                code="DB_ERROR",
                message=f"Failed to create subject: {str(e)}",
                severity="ERROR",
                entity_id=None,
                entity_type="Subject"
            ))
            validation_result.is_valid = False
            return None, validation_result

    # ========================================================================
    # ROOM OPERATIONS
    # ========================================================================

    def create_room(
        self,
        name: str,
        room_type: models.RoomTypeEnum,
        capacity: int,
        equipment_tags: Optional[List[str]] = None,
    ) -> Tuple[Optional[models.Room], Optional[ValidationResult]]:
        """
        Create room with constraint validation (HC-7).
        
        HC-7 CHECKS:
        - Capacity > 0
        - Type is valid (LECTURE_HALL or LAB)
        
        Returns:
            (room_object, validation_result)
        """
        room = models.Room(
            name=name,
            type=room_type,
            capacity=capacity,
            equipment_tags=equipment_tags or [],
        )
        
        # Validate room configuration
        validation_result = self.constraint_validator.validate_room(room)
        
        if validation_result.has_blocking_errors():
            return None, validation_result
        
        try:
            self.db.add(room)
            self.db.flush()
            return room, validation_result
        except Exception as e:
            validation_result.errors.append(ValidationError(
                code="DB_ERROR",
                message=f"Failed to create room: {str(e)}",
                severity="ERROR",
                entity_id=None,
                entity_type="Room"
            ))
            validation_result.is_valid = False
            return None, validation_result

    # ========================================================================
    # TIMESLOT OPERATIONS
    # ========================================================================

    def create_timeslot(
        self,
        day: models.DayEnum,
        period_index: int,
        start_time,
        end_time,
    ) -> Tuple[Optional[models.TimeSlot], Optional[ValidationResult]]:
        """
        Create timeslot with constraint validation (HC-4).
        
        HC-4 CHECKS:
        - period_index in [1-7]
        - start_time < end_time
        
        Returns:
            (timeslot_object, validation_result)
        """
        slot = models.TimeSlot(
            day=day,
            period_index=period_index,
            start_time=start_time,
            end_time=end_time,
        )
        
        # Validate timeslot configuration
        validation_result = self.constraint_validator.validate_timeslot(slot)
        
        if validation_result.has_blocking_errors():
            return None, validation_result
        
        try:
            self.db.add(slot)
            self.db.flush()
            return slot, validation_result
        except Exception as e:
            validation_result.errors.append(ValidationError(
                code="DB_ERROR",
                message=f"Failed to create timeslot: {str(e)}",
                severity="ERROR",
                entity_id=None,
                entity_type="TimeSlot"
            ))
            validation_result.is_valid = False
            return None, validation_result

    # ========================================================================
    # BATCH OPERATIONS (for seed.py)
    # ========================================================================

    def validate_all_data(self) -> ValidationResult:
        """
        Validate entire database for constraint compliance.
        Used by seed.py to verify data integrity after loading.
        
        Returns:
            ValidationResult with all errors and warnings
        """
        return self.constraint_validator.validate_all_data()

    def get_validation_report(self) -> Dict[str, any]:
        """
        Generate human-readable validation report of current state.
        
        Returns:
            Dictionary with report sections
        """
        result = self.validate_all_data()
        
        report = {
            "is_valid": result.is_valid,
            "has_blocking_errors": result.has_blocking_errors(),
            "total_errors": len(result.errors),
            "total_warnings": len(result.warnings),
            "errors": [
                {
                    "code": e.code,
                    "message": e.message,
                    "entity_type": e.entity_type,
                    "entity_id": e.entity_id,
                }
                for e in result.errors
            ],
            "warnings": [
                {
                    "code": e.code,
                    "message": e.message,
                    "entity_type": e.entity_type,
                    "entity_id": e.entity_id,
                }
                for e in result.warnings
            ],
        }
        
        return report

    # ========================================================================
    # HELPER FUNCTIONS
    # ========================================================================

    def get_faculty_theory_subjects(self, faculty_id: UUID) -> List[models.Subject]:
        """Get all theory subjects assigned to faculty"""
        return self.db.query(models.Subject).join(
            models.FacultySubject,
            models.FacultySubject.subject_id == models.Subject.id
        ).filter(
            models.FacultySubject.faculty_id == faculty_id,
            models.Subject.type == models.SubjectTypeEnum.THEORY
        ).all()

    def get_faculty_lab_subjects(self, faculty_id: UUID) -> List[models.Subject]:
        """Get all lab subjects assigned to faculty"""
        return self.db.query(models.Subject).join(
            models.FacultySubject,
            models.FacultySubject.subject_id == models.Subject.id
        ).filter(
            models.FacultySubject.faculty_id == faculty_id,
            models.Subject.type == models.SubjectTypeEnum.LAB
        ).all()

    def get_faculty_by_class(self, faculty_id: UUID) -> Dict[str, List[models.Subject]]:
        """Get faculty's subjects organized by class (year)"""
        theory_subjects = self.get_faculty_theory_subjects(faculty_id)
        
        by_class = {}
        for subject in theory_subjects:
            class_prefix = subject.code.split('-')[0]  # "II", "III", "IV"
            if class_prefix not in by_class:
                by_class[class_prefix] = []
            by_class[class_prefix].append(subject)
        
        return by_class

    def check_faculty_can_teach_theory_in_class(
        self, faculty_id: UUID, class_year: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Check if faculty can teach another theory subject in given class year.
        
        Returns:
            (can_teach, reason_if_not)
        """
        by_class = self.get_faculty_by_class(faculty_id)
        
        if class_year in by_class and len(by_class[class_year]) > 0:
            subjects = ", ".join([s.code for s in by_class[class_year]])
            return False, f"Already teaches {subjects} in {class_year} Year"
        
        all_theory = self.get_faculty_theory_subjects(faculty_id)
        if len(all_theory) >= 2:
            return False, f"Already teaches {len(all_theory)} theory subjects (max 2)"
        
        return True, None

    def get_class_by_subject_code(self, subject_code: str) -> str:
        """Extract class year from subject code (e.g., 'II-T1' -> 'II')"""
        return subject_code.split('-')[0]

    # ========================================================================
    # TRANSACTION HELPERS
    # ========================================================================

    def commit(self):
        """Commit all pending changes"""
        self.db.commit()

    def rollback(self):
        """Rollback all pending changes"""
        self.db.rollback()
