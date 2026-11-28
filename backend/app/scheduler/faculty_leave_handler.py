"""
Faculty Leave Regeneration Handler

When a faculty member takes leave:
1. Identify all sessions taught by that faculty
2. Remove those assignments from the timetable
3. Re-solve ONLY those sessions (keeping other assignments locked)
4. Minimize changes to the timetable
5. Maintain all hard constraints
"""

from collections import defaultdict
from typing import List, Dict, Set, Tuple, Any, Optional
from uuid import UUID
from datetime import datetime

from sqlalchemy.orm import Session as DBSession
from app import models


class FacultyLeaveHandler:
    """Handles faculty leave constraint regeneration"""

    @staticmethod
    def identify_affected_sessions(
        db: DBSession,
        faculty_id: UUID,
        leave_date: Optional[datetime] = None,
    ) -> List[models.TimetableEntry]:
        """
        Identify all timetable entries taught by faculty on leave date.
        
        Args:
            db: Database session
            faculty_id: Faculty member taking leave
            leave_date: Specific date of leave (if None, all future dates affected)
        
        Returns:
            List of affected timetable entries
        """
        query = db.query(models.TimetableEntry).filter(
            models.TimetableEntry.faculty_id == faculty_id
        )
        
        if leave_date:
            # Filter to specific date
            query = query.join(
                models.TimeSlot,
                models.TimetableEntry.slot_id == models.TimeSlot.id
            ).filter(
                models.TimeSlot.day == leave_date.strftime('%a').upper()[:3]
            )
        
        return query.all()

    @staticmethod
    def get_locked_entries(
        db: DBSession,
        timetable_version_id: UUID,
        exclude_entry_ids: Set[UUID],
    ) -> List[Tuple[UUID, UUID, UUID, UUID]]:
        """
        Get all entries that should remain locked during regeneration.
        
        Args:
            db: Database session
            timetable_version_id: Current timetable version
            exclude_entry_ids: Entry IDs to exclude from locking (being re-solved)
        
        Returns:
            List of (group_id, subject_id, slot_id, faculty_id) tuples for locked entries
        """
        locked_entries = db.query(
            models.TimetableEntry.student_group_id,
            models.TimetableEntry.subject_id,
            models.TimetableEntry.slot_id,
            models.TimetableEntry.faculty_id,
        ).filter(
            models.TimetableEntry.timetable_version_id == timetable_version_id,
            ~models.TimetableEntry.id.in_(exclude_entry_ids)
        ).all()
        
        return locked_entries

    @staticmethod
    def calculate_minimization_penalty(
        db: DBSession,
        original_entries: List[models.TimetableEntry],
        new_entries: List[models.TimetableEntry],
    ) -> int:
        """
        Calculate penalty score for changes made during regeneration.
        Lower is better (minimal changes).
        
        Scoring:
        - Room change: +5 points
        - Period change (same day): +3 points
        - Day change: +7 points
        - Faculty change: +10 points (shouldn't happen in regeneration)
        
        Args:
            db: Database session
            original_entries: Original timetable entries before regeneration
            new_entries: New timetable entries after regeneration
        
        Returns:
            Total penalty score
        """
        penalty = 0
        
        # Build maps for quick lookup
        original_map = {
            (e.student_group_id, e.subject_id): {
                'slot_id': e.slot_id,
                'faculty_id': e.faculty_id,
                'room_id': e.room_id
            }
            for e in original_entries
        }
        
        new_map = {
            (e.student_group_id, e.subject_id): {
                'slot_id': e.slot_id,
                'faculty_id': e.faculty_id,
                'room_id': e.room_id
            }
            for e in new_entries
        }
        
        # Compare entries
        for key in original_map:
            if key not in new_map:
                penalty += 10  # Entry removed (major change)
                continue
            
            orig = original_map[key]
            new = new_map[key]
            
            # Faculty change (shouldn't happen)
            if orig['faculty_id'] != new['faculty_id']:
                penalty += 10
            
            # Room change
            if orig['room_id'] != new['room_id']:
                penalty += 5
            
            # Slot change
            if orig['slot_id'] != new['slot_id']:
                # Check if same day
                orig_slot = db.query(models.TimeSlot).filter_by(id=orig['slot_id']).first()
                new_slot = db.query(models.TimeSlot).filter_by(id=new['slot_id']).first()
                
                if orig_slot and new_slot:
                    if orig_slot.day != new_slot.day:
                        penalty += 7  # Day change
                    else:
                        penalty += 3  # Period change on same day
        
        return penalty

    @staticmethod
    def create_regeneration_request(
        affected_entry_ids: List[UUID],
        locked_entry_tuples: List[Tuple[UUID, UUID, UUID, UUID]],
        faculty_id: UUID,
        leave_reason: str = "Faculty leave",
    ) -> Dict[str, Any]:
        """
        Create a regeneration request that can be passed to the solver.
        
        Args:
            affected_entry_ids: IDs of entries to re-solve
            locked_entry_tuples: Entries to keep locked
            faculty_id: Faculty taking leave
            leave_reason: Reason for leave
        
        Returns:
            Regeneration request dict
        """
        return {
            "type": "faculty_leave_regeneration",
            "affected_entry_ids": affected_entry_ids,
            "locked_entries": locked_entry_tuples,
            "faculty_id": str(faculty_id),
            "leave_reason": leave_reason,
            "regenerate_only_affected": True,
            "minimize_changes": True,
        }

    @staticmethod
    def validate_regeneration_feasibility(
        db: DBSession,
        faculty_id: UUID,
        leave_date: datetime,
        timetable_version_id: UUID,
    ) -> Tuple[bool, List[str]]:
        """
        Validate that regeneration is feasible.
        
        Args:
            db: Database session
            faculty_id: Faculty taking leave
            leave_date: Date of leave
            timetable_version_id: Current timetable version
        
        Returns:
            (is_feasible, error_messages)
        """
        errors = []
        
        # Get affected sessions
        affected = FacultyLeaveHandler.identify_affected_sessions(
            db, faculty_id, leave_date
        )
        
        if not affected:
            return True, []  # No sessions affected, already feasible
        
        # Check if alternative slots exist for affected sessions
        for entry in affected:
            subject = db.query(models.Subject).filter_by(id=entry.subject_id).first()
            group = db.query(models.StudentGroup).filter_by(
                id=entry.student_group_id
            ).first()
            
            if not subject or not group:
                errors.append(f"Missing subject or group for entry {entry.id}")
                continue
            
            # Count available slots for this group-subject combo
            occupied_slots = db.query(models.TimetableEntry).filter(
                models.TimetableEntry.student_group_id == entry.student_group_id,
                models.TimetableEntry.subject_id == entry.subject_id,
                models.TimetableEntry.timetable_version_id == timetable_version_id,
                models.TimetableEntry.id != entry.id,  # Exclude current
            ).count()
            
            total_slots = db.query(models.TimeSlot).count()
            available = total_slots - occupied_slots
            
            if available < 1:
                errors.append(
                    f"No available slots for {subject.code} - {group.name} "
                    f"after faculty leave"
                )
        
        return len(errors) == 0, errors

    @staticmethod
    def estimate_regeneration_impact(
        db: DBSession,
        faculty_id: UUID,
        leave_date: datetime,
        timetable_version_id: UUID,
    ) -> Dict[str, Any]:
        """
        Estimate the impact of faculty leave on timetable.
        
        Args:
            db: Database session
            faculty_id: Faculty taking leave
            leave_date: Date of leave
            timetable_version_id: Current timetable version
        
        Returns:
            Impact analysis dict
        """
        affected = FacultyLeaveHandler.identify_affected_sessions(
            db, faculty_id, leave_date
        )
        
        faculty = db.query(models.Faculty).filter_by(id=faculty_id).first()
        
        # Calculate statistics
        affected_groups = set(e.student_group_id for e in affected)
        affected_subjects = set(e.subject_id for e in affected)
        affected_rooms = set(e.room_id for e in affected)
        
        return {
            "faculty_name": faculty.name if faculty else "Unknown",
            "leave_date": leave_date.isoformat() if leave_date else "Unknown",
            "affected_sessions": len(affected),
            "affected_student_groups": len(affected_groups),
            "affected_subjects": len(affected_subjects),
            "affected_rooms": len(affected_rooms),
            "regeneration_severity": "low" if len(affected) <= 5 else (
                "medium" if len(affected) <= 10 else "high"
            ),
            "estimated_regeneration_time_ms": len(affected) * 500,  # Rough estimate
        }
