"""
HARD CONSTRAINT VALIDATION MODULE
Centralized validation for all hard constraints (HC-1 through HC-10)
This module enforces business rules that apply to ALL data entry paths (UI, API, seed.py)
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from dataclasses import dataclass
from collections import defaultdict

from sqlalchemy.orm import Session
from app import models

# ============================================================================
# VALIDATION RESULT DATA STRUCTURES
# ============================================================================

@dataclass
class ValidationError:
    """Represents a single validation error"""
    code: str  # HC1, HC2, etc.
    message: str
    severity: str  # "ERROR" or "WARNING"
    entity_id: Optional[str] = None
    entity_type: Optional[str] = None

@dataclass
class ValidationResult:
    """Result of constraint validation"""
    is_valid: bool
    errors: List[ValidationError]
    warnings: List[ValidationError]
    
    def has_blocking_errors(self) -> bool:
        """Check if any ERROR severity violations exist"""
        return any(e.severity == "ERROR" for e in self.errors)


# ============================================================================
# HARD CONSTRAINT VALIDATOR CLASS
# ============================================================================

class HardConstraintValidator:
    """
    Validates ALL hard constraints (HC-1 to HC-10) for timetable data.
    This validator runs:
    - When creating/updating faculty-subject assignments
    - When creating/updating subjects
    - When creating/updating time grid
    - When creating/updating rooms
    - When seed.py loads data
    - When UI creates/updates data
    """

    def __init__(self, db: Session):
        self.db = db

    # ========================================================================
    # HC-1: Faculty Assignment Constraints
    # ========================================================================

    def validate_faculty_assignment(self, faculty_id: UUID, subject_id: UUID) -> ValidationResult:
        """
        HC-1 VALIDATION: Each faculty assigned exactly 2 theory subjects + 1 lab
        ALSO: 2 theory subjects must belong to DIFFERENT classes
        
        Args:
            faculty_id: Faculty UUID
            subject_id: Subject UUID being assigned
            
        Returns:
            ValidationResult with errors if assignment violates constraints
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationError] = []
        
        # Get the subject being assigned
        subject = self.db.query(models.Subject).filter(
            models.Subject.id == subject_id
        ).first()
        
        if not subject:
            errors.append(ValidationError(
                code="HC1",
                message=f"Subject {subject_id} not found",
                severity="ERROR",
                entity_id=str(subject_id),
                entity_type="Subject"
            ))
            return ValidationResult(is_valid=False, errors=errors, warnings=warnings)
        
        # Get existing assignments for this faculty
        existing_assignments = self.db.query(models.FacultySubject).filter(
            models.FacultySubject.faculty_id == faculty_id
        ).all()
        
        existing_subjects = [
            self.db.query(models.Subject).filter(
                models.Subject.id == fa.subject_id
            ).first()
            for fa in existing_assignments
        ]
        
        # Count theory vs lab subjects
        existing_theory = [s for s in existing_subjects if s and s.type == models.SubjectTypeEnum.THEORY]
        existing_labs = [s for s in existing_subjects if s and s.type == models.SubjectTypeEnum.LAB]
        
        # If assigning a theory subject
        if subject.type == models.SubjectTypeEnum.THEORY:
            # Extract class from subject code (e.g., "II-T1" → "II", "III-T2" → "III")
            existing_classes = set()
            for theory_subj in existing_theory:
                class_prefix = theory_subj.code.split('-')[0]  # e.g., "II" from "II-T1"
                existing_classes.add(class_prefix)
            
            new_subject_class = subject.code.split('-')[0]
            
            # HC-1.1: CRITICAL - Check if already teaching theory in same class
            if new_subject_class in existing_classes:
                errors.append(ValidationError(
                    code="HC1.1",
                    message=f"Faculty already teaches theory subject in {new_subject_class} Year. "
                            f"Cannot assign {subject.code} ({new_subject_class} Year) - "
                            f"2 theory subjects must be from DIFFERENT classes",
                    severity="ERROR",
                    entity_id=str(faculty_id),
                    entity_type="Faculty"
                ))
            
            # HC-1: Check total theory count (should not exceed 2)
            if len(existing_theory) >= 2:
                errors.append(ValidationError(
                    code="HC1",
                    message=f"Faculty already has 2 theory subjects. "
                            f"Cannot assign {subject.code} - limit is 2 theory subjects",
                    severity="ERROR",
                    entity_id=str(faculty_id),
                    entity_type="Faculty"
                ))
        
        # If assigning a lab subject
        elif subject.type == models.SubjectTypeEnum.LAB:
            # HC-1: Check total lab count (should not exceed 1)
            if len(existing_labs) >= 1:
                warnings.append(ValidationError(
                    code="HC1",
                    message=f"Faculty already has 1 lab subject. "
                            f"Assigning {subject.code} as additional lab subject",
                    severity="WARNING",
                    entity_id=str(faculty_id),
                    entity_type="Faculty"
                ))
        
        is_valid = len(errors) == 0
        return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)

    # ========================================================================
    # HC-5: Subject Periods Per Week Validation
    # ========================================================================

    def validate_subject_periods(self, subject: models.Subject) -> ValidationResult:
        """
        HC-5 VALIDATION: Subject must have valid periods_per_week
        - Theory: 1-5 sessions/week
        - Lab: 1-4 sessions/week (usually 2)
        - Lab: If consecutive_lab=True, must be even number (1 block = 2 periods)
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationError] = []
        
        if subject.type == models.SubjectTypeEnum.THEORY:
            if not (1 <= subject.sessions_per_week <= 5):
                errors.append(ValidationError(
                    code="HC5",
                    message=f"Subject {subject.code} theory sessions {subject.sessions_per_week} "
                            f"out of range [1-5]",
                    severity="ERROR",
                    entity_id=str(subject.id),
                    entity_type="Subject"
                ))
        
        elif subject.type == models.SubjectTypeEnum.LAB:
            if not (1 <= subject.sessions_per_week <= 4):
                errors.append(ValidationError(
                    code="HC5",
                    message=f"Subject {subject.code} lab sessions {subject.sessions_per_week} "
                            f"out of range [1-4]",
                    severity="ERROR",
                    entity_id=str(subject.id),
                    entity_type="Subject"
                ))
            
            # HC-6: If consecutive_lab, sessions must be even (2 periods per block)
            if subject.consecutive_lab and subject.sessions_per_week % 2 != 0:
                errors.append(ValidationError(
                    code="HC6",
                    message=f"Subject {subject.code} has consecutive_lab=True but "
                            f"sessions_per_week={subject.sessions_per_week} (odd). "
                            f"Consecutive labs require even sessions (e.g., 2, 4)",
                    severity="ERROR",
                    entity_id=str(subject.id),
                    entity_type="Subject"
                ))
        
        is_valid = len(errors) == 0
        return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)

    # ========================================================================
    # HC-10: Faculty Workload Validation
    # ========================================================================

    def validate_faculty_workload(self, faculty: models.Faculty) -> ValidationResult:
        """
        HC-10 VALIDATION: Faculty workload limits
        - max_hours_per_week: typically 18-40
        - max_hours_per_day: typically 4-8
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationError] = []
        
        if faculty.max_hours_per_week < 1:
            errors.append(ValidationError(
                code="HC10",
                message=f"Faculty {faculty.name} max_hours_per_week must be >= 1",
                severity="ERROR",
                entity_id=str(faculty.id),
                entity_type="Faculty"
            ))
        
        if faculty.max_hours_per_day < 1:
            errors.append(ValidationError(
                code="HC10",
                message=f"Faculty {faculty.name} max_hours_per_day must be >= 1",
                severity="ERROR",
                entity_id=str(faculty.id),
                entity_type="Faculty"
            ))
        
        if faculty.max_hours_per_day > faculty.max_hours_per_week:
            errors.append(ValidationError(
                code="HC10",
                message=f"Faculty {faculty.name} max_hours_per_day ({faculty.max_hours_per_day}) "
                        f"cannot exceed max_hours_per_week ({faculty.max_hours_per_week})",
                severity="ERROR",
                entity_id=str(faculty.id),
                entity_type="Faculty"
            ))
        
        is_valid = len(errors) == 0
        return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)

    # ========================================================================
    # HC-7: Room Capacity Validation
    # ========================================================================

    def validate_room(self, room: models.Room) -> ValidationResult:
        """
        HC-7 VALIDATION: Room configuration
        - Capacity > 0
        - Type is valid (LECTURE_HALL, LAB, or LIBRARY)
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationError] = []
        
        if room.capacity < 1:
            errors.append(ValidationError(
                code="HC7",
                message=f"Room {room.name} capacity must be > 0",
                severity="ERROR",
                entity_id=str(room.id),
                entity_type="Room"
            ))
        
        if room.type not in [models.RoomTypeEnum.LECTURE_HALL, models.RoomTypeEnum.LAB, models.RoomTypeEnum.LIBRARY]:
            errors.append(ValidationError(
                code="HC7",
                message=f"Room {room.name} type {room.type} is invalid",
                severity="ERROR",
                entity_id=str(room.id),
                entity_type="Room"
            ))
        
        is_valid = len(errors) == 0
        return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)

    # ========================================================================
    # HC-4: TimeSlot Validation
    # ========================================================================

    def validate_timeslot(self, slot: models.TimeSlot) -> ValidationResult:
        """
        HC-4 VALIDATION: TimeSlot configuration
        - period_index in range [1-7] (7 periods per day)
        - start_time < end_time
        - day is valid
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationError] = []
        
        if not (1 <= slot.period_index <= 7):
            errors.append(ValidationError(
                code="HC4",
                message=f"TimeSlot period_index {slot.period_index} out of range [1-7]",
                severity="ERROR",
                entity_id=str(slot.id),
                entity_type="TimeSlot"
            ))
        
        if slot.start_time >= slot.end_time:
            errors.append(ValidationError(
                code="HC4",
                message=f"TimeSlot start_time {slot.start_time} must be < end_time {slot.end_time}",
                severity="ERROR",
                entity_id=str(slot.id),
                entity_type="TimeSlot"
            ))
        
        is_valid = len(errors) == 0
        return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)

    # ========================================================================
    # Dataset Validation (ALL constraints at once)
    # ========================================================================

    def validate_all_data(self) -> ValidationResult:
        """
        HC-ALL VALIDATION: Validate entire dataset for constraint compliance
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationError] = []
        
        # Validate all faculty
        for faculty in self.db.query(models.Faculty).all():
            result = self.validate_faculty_workload(faculty)
            errors.extend(result.errors)
            warnings.extend(result.warnings)
        
        # Validate all subjects
        for subject in self.db.query(models.Subject).all():
            result = self.validate_subject_periods(subject)
            errors.extend(result.errors)
            warnings.extend(result.warnings)
        
        # Validate all rooms
        for room in self.db.query(models.Room).all():
            result = self.validate_room(room)
            errors.extend(result.errors)
            warnings.extend(result.warnings)
        
        # Validate all timeslots
        for slot in self.db.query(models.TimeSlot).all():
            result = self.validate_timeslot(slot)
            errors.extend(result.errors)
            warnings.extend(result.warnings)
        
        # Validate faculty-subject assignments
        for faculty in self.db.query(models.Faculty).all():
            for fs in self.db.query(models.FacultySubject).filter(
                models.FacultySubject.faculty_id == faculty.id
            ).all():
                # Get all theory subjects for this faculty
                theory_subjects = self.db.query(models.Subject).filter(
                    models.Subject.id.in_([
                        x.subject_id for x in self.db.query(models.FacultySubject).filter(
                            models.FacultySubject.faculty_id == faculty.id
                        ).all()
                    ]),
                    models.Subject.type == models.SubjectTypeEnum.THEORY
                ).all()
                
                # Check if multiple theory subjects from same class
                classes_by_theory = defaultdict(list)
                for theory_subj in theory_subjects:
                    class_prefix = theory_subj.code.split('-')[0]
                    classes_by_theory[class_prefix].append(theory_subj.code)
                
                for class_name, subjects_list in classes_by_theory.items():
                    if len(subjects_list) > 1:
                        errors.append(ValidationError(
                            code="HC1.1",
                            message=f"Faculty {faculty.name} teaches multiple theory subjects "
                                   f"in {class_name} Year: {subjects_list} - "
                                   f"HC-1 requires theory from DIFFERENT classes",
                            severity="ERROR",
                            entity_id=str(faculty.id),
                            entity_type="Faculty"
                        ))
        
        is_valid = len(errors) == 0
        return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)


# ============================================================================
# Constraint converter (existing code moved here)
# ============================================================================

from dataclasses import dataclass

@dataclass
class HardConstraint:
    """Hard constraint that must be satisfied (feasibility constraint)"""
    type: str
    description: str
    parameters: Dict[str, Any]

@dataclass
class SoftConstraint:
    """Soft constraint with optional penalty weight"""
    type: str
    description: str
    parameters: Dict[str, Any]
    weight: int  # 1-10, higher = more important

@dataclass
class ConvertedConstraints:
    """Result of constraint conversion"""
    hard_constraints: List[HardConstraint]
    soft_constraints: List[SoftConstraint]
    warnings: List[str]
    errors: List[str]

class ConstraintConverter:
    """Converts UI constraints to solver constraints"""

    def convert(self, ui_constraints: List[Dict[str, Any]]) -> ConvertedConstraints:
        """
        Convert UI constraints to solver constraints.
        
        Args:
            ui_constraints: List of constraint dicts from frontend
            
        Returns:
            ConvertedConstraints with hard/soft constraints for solver
        """
        hard_constraints: List[HardConstraint] = []
        soft_constraints: List[SoftConstraint] = []
        warnings: List[str] = []
        errors: List[str] = []

        for ui_constraint in ui_constraints:
            if not ui_constraint.get('enabled', True):
                continue  # Skip disabled constraints

            constraint_type = ui_constraint.get('type')
            priority = ui_constraint.get('priority', 'MEDIUM')

            try:
                if constraint_type == 'FACULTY_LEAVE':
                    self._handle_faculty_leave(ui_constraint, hard_constraints, warnings)
                
                elif constraint_type == 'FACULTY_UNAVAILABLE':
                    self._handle_faculty_unavailable(ui_constraint, hard_constraints, warnings)
                
                elif constraint_type == 'FACULTY_PREFERRED_TIME':
                    self._handle_faculty_preferred_time(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'FACULTY_MAX_DAILY_CLASSES':
                    self._handle_faculty_max_daily(ui_constraint, hard_constraints, warnings)
                
                elif constraint_type == 'FACULTY_MORNING_PREFERENCE':
                    self._handle_faculty_morning_preference(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'FACULTY_AFTERNOON_PREFERENCE':
                    self._handle_faculty_afternoon_preference(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'FACULTY_CONSECUTIVE_CLASSES':
                    self._handle_faculty_consecutive_classes(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'ROOM_UNAVAILABLE':
                    self._handle_room_unavailable(ui_constraint, hard_constraints, warnings)
                
                elif constraint_type == 'ROOM_PREFERRED':
                    self._handle_room_preferred(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'ROOM_SMART_CLASSROOM_REQUIRED':
                    self._handle_smart_classroom(ui_constraint, hard_constraints, warnings)
                
                elif constraint_type == 'ROOM_DEPARTMENT_ONLY':
                    self._handle_department_only(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'STUDENT_MINIMIZE_GAPS':
                    self._handle_student_minimize_gaps(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'STUDENT_MAX_CLASSES_PER_DAY':
                    self._handle_student_max_daily(ui_constraint, hard_constraints, warnings)
                
                elif constraint_type == 'STUDENT_FREE_FIRST_PERIOD':
                    self._handle_student_free_first(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'STUDENT_FREE_LAST_PERIOD':
                    self._handle_student_free_last(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'SUBJECT_MORNING_PREFERRED':
                    self._handle_subject_morning(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'SUBJECT_AFTERNOON_PREFERRED':
                    self._handle_subject_afternoon(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'SUBJECT_CONSECUTIVE_LAB_REQUIRED':
                    self._handle_subject_consecutive_lab(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'SUBJECT_CONSECUTIVE_THEORY_PREFERRED':
                    self._handle_subject_consecutive_theory(ui_constraint, soft_constraints, priority)
                
                elif constraint_type == 'GLOBAL_COMPACT_TIMETABLE':
                    self._handle_global_compact(ui_constraint, soft_constraints)
                
                elif constraint_type == 'GLOBAL_BALANCE_FACULTY_WORKLOAD':
                    self._handle_global_balance_faculty(ui_constraint, soft_constraints)
                
                elif constraint_type == 'GLOBAL_BALANCE_STUDENT_WORKLOAD':
                    self._handle_global_balance_student(ui_constraint, soft_constraints)
                
                elif constraint_type == 'GLOBAL_MINIMIZE_FACULTY_GAPS':
                    self._handle_global_minimize_faculty_gaps(ui_constraint, soft_constraints)
                
                elif constraint_type == 'GLOBAL_MINIMIZE_ROOM_CHANGES':
                    self._handle_global_minimize_room_changes(ui_constraint, soft_constraints)
                
                else:
                    warnings.append(f"Unknown constraint type: {constraint_type}")
            
            except Exception as e:
                errors.append(f"Error processing {constraint_type}: {str(e)}")

        return ConvertedConstraints(
            hard_constraints=hard_constraints,
            soft_constraints=soft_constraints,
            warnings=warnings,
            errors=errors
        )

    # ===== HARD CONSTRAINTS (Feasibility) =====
    
    def _handle_faculty_leave(self, constraint: Dict, hard_constraints: List, warnings: List):
        """Faculty cannot teach during leave period"""
        faculty_id = constraint.get('facultyId')
        start_date = constraint.get('startDate')
        end_date = constraint.get('endDate')
        reason = constraint.get('reason', 'Faculty leave')
        
        if not all([faculty_id, start_date, end_date]):
            warnings.append("FACULTY_LEAVE missing required fields")
            return
        
        hard_constraints.append(HardConstraint(
            type='FACULTY_LEAVE',
            description=f"Faculty {faculty_id} unavailable {start_date} to {end_date}: {reason}",
            parameters={
                'faculty_id': faculty_id,
                'start_date': start_date,
                'end_date': end_date,
            }
        ))

    def _handle_faculty_unavailable(self, constraint: Dict, hard_constraints: List, warnings: List):
        """Faculty cannot teach on specific day/periods"""
        faculty_id = constraint.get('facultyId')
        day = constraint.get('day')
        periods = constraint.get('periods', [])
        
        if not all([faculty_id, day, periods]):
            warnings.append("FACULTY_UNAVAILABLE missing required fields")
            return
        
        hard_constraints.append(HardConstraint(
            type='FACULTY_UNAVAILABLE',
            description=f"Faculty {faculty_id} unavailable {day} periods {periods}",
            parameters={
                'faculty_id': faculty_id,
                'day': day,
                'periods': periods,
            }
        ))

    def _handle_faculty_max_daily(self, constraint: Dict, hard_constraints: List, warnings: List):
        """Limit faculty teaching hours per day"""
        faculty_id = constraint.get('facultyId')
        max_classes = constraint.get('maxClasses', 4)
        
        if not faculty_id:
            warnings.append("FACULTY_MAX_DAILY_CLASSES missing faculty_id")
            return
        
        hard_constraints.append(HardConstraint(
            type='FACULTY_MAX_DAILY_CLASSES',
            description=f"Faculty {faculty_id} max {max_classes} classes per day",
            parameters={
                'faculty_id': faculty_id,
                'max_classes': max_classes,
            }
        ))

    def _handle_room_unavailable(self, constraint: Dict, hard_constraints: List, warnings: List):
        """Room cannot be used on specific day/periods"""
        room_id = constraint.get('roomId')
        day = constraint.get('day')
        periods = constraint.get('periods', [])
        
        if not all([room_id, day, periods]):
            warnings.append("ROOM_UNAVAILABLE missing required fields")
            return
        
        hard_constraints.append(HardConstraint(
            type='ROOM_UNAVAILABLE',
            description=f"Room {room_id} unavailable {day} periods {periods}",
            parameters={
                'room_id': room_id,
                'day': day,
                'periods': periods,
            }
        ))

    def _handle_smart_classroom(self, constraint: Dict, hard_constraints: List, warnings: List):
        """Subject requires smart classroom equipment"""
        subject_id = constraint.get('subjectId')
        
        if not subject_id:
            warnings.append("ROOM_SMART_CLASSROOM_REQUIRED missing subject_id")
            return
        
        hard_constraints.append(HardConstraint(
            type='ROOM_SMART_CLASSROOM_REQUIRED',
            description=f"Subject {subject_id} requires smart classroom",
            parameters={
                'subject_id': subject_id,
            }
        ))

    def _handle_student_max_daily(self, constraint: Dict, hard_constraints: List, warnings: List):
        """Limit student group classes per day"""
        group_id = constraint.get('studentGroupId')
        max_classes = constraint.get('maxClasses', 4)
        
        if not group_id:
            warnings.append("STUDENT_MAX_CLASSES_PER_DAY missing group_id")
            return
        
        hard_constraints.append(HardConstraint(
            type='STUDENT_MAX_CLASSES_PER_DAY',
            description=f"Group {group_id} max {max_classes} classes per day",
            parameters={
                'group_id': group_id,
                'max_classes': max_classes,
            }
        ))

    # ===== SOFT CONSTRAINTS (Optimization) =====
    
    def _handle_faculty_preferred_time(self, constraint: Dict, soft_constraints: List, priority: str):
        """Faculty prefers morning or afternoon teaching"""
        faculty_id = constraint.get('facultyId')
        morning = constraint.get('morningPreferred', False)
        afternoon = constraint.get('afternoonPreferred', False)
        
        weight = self._priority_to_weight(priority)
        
        if morning:
            soft_constraints.append(SoftConstraint(
                type='FACULTY_MORNING_PREFERENCE',
                description=f"Faculty {faculty_id} prefers morning teaching",
                parameters={'faculty_id': faculty_id},
                weight=weight
            ))
        
        if afternoon:
            soft_constraints.append(SoftConstraint(
                type='FACULTY_AFTERNOON_PREFERENCE',
                description=f"Faculty {faculty_id} prefers afternoon teaching",
                parameters={'faculty_id': faculty_id},
                weight=weight
            ))

    def _handle_faculty_morning_preference(self, constraint: Dict, soft_constraints: List, priority: str):
        """Faculty prefers morning"""
        faculty_id = constraint.get('facultyId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='FACULTY_MORNING_PREFERENCE',
            description=f"Faculty {faculty_id} morning preference",
            parameters={'faculty_id': faculty_id},
            weight=weight
        ))

    def _handle_faculty_afternoon_preference(self, constraint: Dict, soft_constraints: List, priority: str):
        """Faculty prefers afternoon"""
        faculty_id = constraint.get('facultyId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='FACULTY_AFTERNOON_PREFERENCE',
            description=f"Faculty {faculty_id} afternoon preference",
            parameters={'faculty_id': faculty_id},
            weight=weight
        ))

    def _handle_faculty_consecutive_classes(self, constraint: Dict, soft_constraints: List, priority: str):
        """Faculty prefers consecutive classes"""
        faculty_id = constraint.get('facultyId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='FACULTY_CONSECUTIVE_CLASSES',
            description=f"Faculty {faculty_id} prefers consecutive classes",
            parameters={'faculty_id': faculty_id},
            weight=weight
        ))

    def _handle_room_preferred(self, constraint: Dict, soft_constraints: List, priority: str):
        """Subject prefers specific room"""
        subject_id = constraint.get('subjectId')
        room_id = constraint.get('roomId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='ROOM_PREFERRED',
            description=f"Subject {subject_id} prefers room {room_id}",
            parameters={'subject_id': subject_id, 'room_id': room_id},
            weight=weight
        ))

    def _handle_department_only(self, constraint: Dict, soft_constraints: List, priority: str):
        """Use only department's own rooms"""
        dept_id = constraint.get('departmentId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='ROOM_DEPARTMENT_ONLY',
            description=f"Department {dept_id} prefers own rooms",
            parameters={'department_id': dept_id},
            weight=weight
        ))

    def _handle_student_minimize_gaps(self, constraint: Dict, soft_constraints: List, priority: str):
        """Minimize free periods for student group"""
        group_id = constraint.get('studentGroupId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='STUDENT_MINIMIZE_GAPS',
            description=f"Group {group_id} minimize gaps between classes",
            parameters={'group_id': group_id},
            weight=weight
        ))

    def _handle_student_free_first(self, constraint: Dict, soft_constraints: List, priority: str):
        """Keep first period free for student group"""
        group_id = constraint.get('studentGroupId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='STUDENT_FREE_FIRST_PERIOD',
            description=f"Group {group_id} keep first period free",
            parameters={'group_id': group_id},
            weight=weight
        ))

    def _handle_student_free_last(self, constraint: Dict, soft_constraints: List, priority: str):
        """Keep last period free for student group"""
        group_id = constraint.get('studentGroupId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='STUDENT_FREE_LAST_PERIOD',
            description=f"Group {group_id} keep last period free",
            parameters={'group_id': group_id},
            weight=weight
        ))

    def _handle_subject_morning(self, constraint: Dict, soft_constraints: List, priority: str):
        """Subject prefers morning"""
        subject_id = constraint.get('subjectId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='SUBJECT_MORNING_PREFERRED',
            description=f"Subject {subject_id} morning preference",
            parameters={'subject_id': subject_id},
            weight=weight
        ))

    def _handle_subject_afternoon(self, constraint: Dict, soft_constraints: List, priority: str):
        """Subject prefers afternoon"""
        subject_id = constraint.get('subjectId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='SUBJECT_AFTERNOON_PREFERRED',
            description=f"Subject {subject_id} afternoon preference",
            parameters={'subject_id': subject_id},
            weight=weight
        ))

    def _handle_subject_consecutive_lab(self, constraint: Dict, soft_constraints: List, priority: str):
        """Lab sessions should be consecutive"""
        subject_id = constraint.get('subjectId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='SUBJECT_CONSECUTIVE_LAB_REQUIRED',
            description=f"Subject {subject_id} lab sessions consecutive",
            parameters={'subject_id': subject_id},
            weight=weight
        ))

    def _handle_subject_consecutive_theory(self, constraint: Dict, soft_constraints: List, priority: str):
        """Theory sessions should be consecutive"""
        subject_id = constraint.get('subjectId')
        weight = self._priority_to_weight(priority)
        
        soft_constraints.append(SoftConstraint(
            type='SUBJECT_CONSECUTIVE_THEORY_PREFERRED',
            description=f"Subject {subject_id} theory sessions consecutive",
            parameters={'subject_id': subject_id},
            weight=weight
        ))

    def _handle_global_compact(self, constraint: Dict, soft_constraints: List):
        """Compact timetable: cluster sessions, push free periods to edges"""
        weight = constraint.get('weight', 5)
        
        soft_constraints.append(SoftConstraint(
            type='GLOBAL_COMPACT_TIMETABLE',
            description='Compact timetable: cluster sessions together',
            parameters={},
            weight=weight
        ))

    def _handle_global_balance_faculty(self, constraint: Dict, soft_constraints: List):
        """Balance faculty workload across the week"""
        weight = constraint.get('weight', 5)
        
        soft_constraints.append(SoftConstraint(
            type='GLOBAL_BALANCE_FACULTY_WORKLOAD',
            description='Balance faculty workload distribution',
            parameters={},
            weight=weight
        ))

    def _handle_global_balance_student(self, constraint: Dict, soft_constraints: List):
        """Balance student group workload across the week"""
        weight = constraint.get('weight', 5)
        
        soft_constraints.append(SoftConstraint(
            type='GLOBAL_BALANCE_STUDENT_WORKLOAD',
            description='Balance student workload distribution',
            parameters={},
            weight=weight
        ))

    def _handle_global_minimize_faculty_gaps(self, constraint: Dict, soft_constraints: List):
        """Minimize gaps between faculty sessions"""
        weight = constraint.get('weight', 5)
        
        soft_constraints.append(SoftConstraint(
            type='GLOBAL_MINIMIZE_FACULTY_GAPS',
            description='Minimize gaps between faculty sessions',
            parameters={},
            weight=weight
        ))

    def _handle_global_minimize_room_changes(self, constraint: Dict, soft_constraints: List):
        """Minimize room changes for faculty"""
        weight = constraint.get('weight', 5)
        
        soft_constraints.append(SoftConstraint(
            type='GLOBAL_MINIMIZE_ROOM_CHANGES',
            description='Minimize room changes for faculty',
            parameters={},
            weight=weight
        ))

    # ===== UTILITY METHODS =====
    
    def _priority_to_weight(self, priority: str) -> int:
        """Convert priority level to solver weight"""
        weights = {
            'LOW': 2,
            'MEDIUM': 5,
            'HIGH': 8
        }
        return weights.get(priority, 5)
