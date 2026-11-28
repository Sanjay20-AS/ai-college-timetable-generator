"""
Timetable Validation Module

Pre-generation checks:
1. Verify all required sessions can be scheduled
2. Check hard constraint feasibility upfront
3. Validate room capacities
4. Verify faculty availability

Post-generation checks:
1. All required sessions scheduled
2. No conflicts (faculty, room, student group)
3. Weekly requirements met
4. No unnecessary free slots
5. Proper distribution of session types
"""

from collections import defaultdict
from typing import List, Dict, Tuple, Any, Set
from uuid import UUID

from sqlalchemy.orm import Session as DBSession
from app import models


class TimetableValidator:
    """Validates timetable feasibility before and after generation"""

    @staticmethod
    def validate_pre_generation(
        db: DBSession,
    ) -> Tuple[bool, List[str], List[str]]:
        """
        Validate that timetable generation is feasible BEFORE solving.
        
        Returns:
            (is_feasible, blockers, warnings)
        """
        blockers = []
        warnings = []
        
        # Check 1: Verify all groups have subjects assigned
        groups = db.query(models.StudentGroup).all()
        for group in groups:
            group_subjects = db.query(models.StudentGroupSubject).filter_by(
                student_group_id=group.id
            ).count()
            
            if group_subjects == 0:
                blockers.append(
                    f"Student group '{group.name}' has no subjects assigned. "
                    f"Cannot generate timetable."
                )
        
        # Check 2: Verify all subjects have faculty assignments
        subjects = db.query(models.Subject).all()
        for subject in subjects:
            faculty_mappings = db.query(models.FacultySubject).filter_by(
                subject_id=subject.id
            ).count()
            
            if faculty_mappings == 0 and not subject.allow_any_faculty:
                warnings.append(
                    f"Subject '{subject.code}' has no faculty assignments. "
                    f"Will allow any faculty (if enabled)."
                )
        
        # Check 3: Verify room capacity vs group sizes
        rooms = db.query(models.Room).all()
        for room in rooms:
            # Find largest group
            largest_group = db.query(models.StudentGroup).order_by(
                models.StudentGroup.size.desc()
            ).first()
            
            if largest_group and largest_group.size > room.capacity:
                warnings.append(
                    f"Room '{room.name}' (capacity {room.capacity}) is smaller "
                    f"than largest student group '{largest_group.name}' "
                    f"(size {largest_group.size})"
                )
        
        # Check 4: Verify sufficient timeslots
        timeslots = db.query(models.TimeSlot).count()
        total_required_sessions = 0
        
        for group in groups:
            for subject_mapping in db.query(models.StudentGroupSubject).filter_by(
                student_group_id=group.id
            ).all():
                subject = db.query(models.Subject).filter_by(
                    id=subject_mapping.subject_id
                ).first()
                if subject:
                    total_required_sessions += subject.sessions_per_week
        
        if timeslots < total_required_sessions:
            blockers.append(
                f"Insufficient timeslots ({timeslots}) for required sessions "
                f"({total_required_sessions}). Need at least {total_required_sessions} slots."
            )
        
        # Check 5: Verify faculty workload is reasonable
        faculty_members = db.query(models.Faculty).all()
        for faculty in faculty_members:
            if faculty.max_hours_per_week < 5:
                warnings.append(
                    f"Faculty '{faculty.name}' has very low max hours "
                    f"({faculty.max_hours_per_week}/week). May create bottleneck."
                )
        
        return len(blockers) == 0, blockers, warnings

    @staticmethod
    def validate_post_generation(
        db: DBSession,
        version_id: UUID,
    ) -> Tuple[bool, List[str], List[str]]:
        """
        Validate generated timetable for correctness.
        
        Returns:
            (is_valid, errors, warnings)
        """
        errors = []
        warnings = []
        
        entries = db.query(models.TimetableEntry).filter_by(
            timetable_version_id=version_id
        ).all()
        
        if not entries:
            errors.append("No timetable entries generated")
            return False, errors, warnings
        
        # Check 1: No faculty conflicts
        faculty_slot_map: Dict[Tuple[UUID, UUID], List[models.TimetableEntry]] = defaultdict(list)
        for entry in entries:
            key = (entry.faculty_id, entry.slot_id)
            faculty_slot_map[key].append(entry)
        
        for (faculty_id, slot_id), entries_in_slot in faculty_slot_map.items():
            if len(entries_in_slot) > 1:
                faculty = db.query(models.Faculty).filter_by(id=faculty_id).first()
                slot = db.query(models.TimeSlot).filter_by(id=slot_id).first()
                errors.append(
                    f"Faculty conflict: {faculty.name if faculty else 'Unknown'} "
                    f"has {len(entries_in_slot)} classes in slot {slot.id}"
                )
        
        # Check 2: No room conflicts
        room_slot_map: Dict[Tuple[UUID, UUID], List[models.TimetableEntry]] = defaultdict(list)
        for entry in entries:
            key = (entry.room_id, entry.slot_id)
            room_slot_map[key].append(entry)
        
        for (room_id, slot_id), entries_in_slot in room_slot_map.items():
            if len(entries_in_slot) > 1:
                room = db.query(models.Room).filter_by(id=room_id).first()
                slot = db.query(models.TimeSlot).filter_by(id=slot_id).first()
                errors.append(
                    f"Room conflict: {room.name if room else 'Unknown'} "
                    f"has {len(entries_in_slot)} classes in slot {slot.id}"
                )
        
        # Check 3: No student group conflicts
        group_slot_map: Dict[Tuple[UUID, UUID], List[models.TimetableEntry]] = defaultdict(list)
        for entry in entries:
            key = (entry.student_group_id, entry.slot_id)
            group_slot_map[key].append(entry)
        
        for (group_id, slot_id), entries_in_slot in group_slot_map.items():
            if len(entries_in_slot) > 1:
                group = db.query(models.StudentGroup).filter_by(id=group_id).first()
                slot = db.query(models.TimeSlot).filter_by(id=slot_id).first()
                warnings.append(
                    f"Student group conflict: {group.name if group else 'Unknown'} "
                    f"has {len(entries_in_slot)} classes in slot {slot.id}"
                )
        
        # Check 4: Verify all required sessions are scheduled
        groups = db.query(models.StudentGroup).all()
        for group in groups:
            for subject_mapping in db.query(models.StudentGroupSubject).filter_by(
                student_group_id=group.id
            ).all():
                subject = db.query(models.Subject).filter_by(
                    id=subject_mapping.subject_id
                ).first()
                
                if not subject:
                    continue
                
                scheduled_count = db.query(models.TimetableEntry).filter(
                    models.TimetableEntry.timetable_version_id == version_id,
                    models.TimetableEntry.student_group_id == group.id,
                    models.TimetableEntry.subject_id == subject.id,
                ).count()
                
                if scheduled_count < subject.sessions_per_week:
                    errors.append(
                        f"{subject.code} for {group.name}: "
                        f"Only {scheduled_count}/{subject.sessions_per_week} sessions scheduled"
                    )
        
        # Check 5: Verify room capacities
        for entry in entries:
            room = db.query(models.Room).filter_by(id=entry.room_id).first()
            group = db.query(models.StudentGroup).filter_by(
                id=entry.student_group_id
            ).first()
            
            if room and group and group.size > room.capacity:
                errors.append(
                    f"Capacity violation: {group.name} ({group.size} students) "
                    f"assigned to {room.name} (capacity {room.capacity})"
                )
        
        # Check 6: Warn about excessive institutional sessions
        institutional_sessions = db.query(models.TimetableEntry).filter(
            models.TimetableEntry.timetable_version_id == version_id,
        ).join(
            models.Subject,
            models.TimetableEntry.subject_id == models.Subject.id
        ).filter(
            models.Subject.category == "INSTITUTIONAL"
        ).count()
        
        total_sessions = len(entries)
        institutional_ratio = institutional_sessions / total_sessions if total_sessions > 0 else 0
        
        if institutional_ratio > 0.15:  # More than 15%
            warnings.append(
                f"High institutional session ratio: {institutional_ratio*100:.1f}% "
                f"(recommended: 5-10%)"
            )
        
        # Check 7: Check for excessive gaps
        gaps_per_group: Dict[UUID, int] = defaultdict(int)
        for group in groups:
            for day in models.DayEnum:
                day_entries = [
                    e for e in entries
                    if e.student_group_id == group.id
                    and db.query(models.TimeSlot).filter_by(id=e.slot_id).first().day == day
                ]
                
                if len(day_entries) < 2:
                    continue
                
                sorted_entries = sorted(
                    day_entries,
                    key=lambda e: db.query(models.TimeSlot).filter_by(
                        id=e.slot_id
                    ).first().period_index
                )
                
                for i in range(len(sorted_entries) - 1):
                    slot1 = db.query(models.TimeSlot).filter_by(
                        id=sorted_entries[i].slot_id
                    ).first()
                    slot2 = db.query(models.TimeSlot).filter_by(
                        id=sorted_entries[i+1].slot_id
                    ).first()
                    
                    gap = slot2.period_index - slot1.period_index - 1
                    if gap > 1:  # More than 1 gap
                        gaps_per_group[group.id] += gap
        
        for group_id, total_gaps in gaps_per_group.items():
            if total_gaps > 5:
                group = db.query(models.StudentGroup).filter_by(id=group_id).first()
                warnings.append(
                    f"High gap count for {group.name}: {total_gaps} free periods "
                    f"between classes. Consider compacting."
                )
        
        return len(errors) == 0, errors, warnings

    @staticmethod
    def generate_validation_report(
        db: DBSession,
        version_id: UUID,
    ) -> Dict[str, Any]:
        """
        Generate comprehensive validation report.
        
        Returns:
            Validation report dict
        """
        is_valid, errors, warnings = TimetableValidator.validate_post_generation(
            db, version_id
        )
        
        entries = db.query(models.TimetableEntry).filter_by(
            timetable_version_id=version_id
        ).all()
        
        # Calculate metrics
        total_theory = sum(
            1 for e in entries
            if db.query(models.Subject).filter_by(id=e.subject_id).first().type == models.SubjectTypeEnum.THEORY
        )
        total_labs = sum(
            1 for e in entries
            if db.query(models.Subject).filter_by(id=e.subject_id).first().type == models.SubjectTypeEnum.LAB
        )
        total_institutional = sum(
            1 for e in entries
            if db.query(models.Subject).filter_by(id=e.subject_id).first().category == "INSTITUTIONAL"
        )
        
        return {
            "is_valid": is_valid,
            "total_errors": len(errors),
            "total_warnings": len(warnings),
            "errors": errors,
            "warnings": warnings,
            "metrics": {
                "total_entries": len(entries),
                "theory_sessions": total_theory,
                "lab_sessions": total_labs,
                "institutional_sessions": total_institutional,
                "theory_ratio": total_theory / len(entries) if entries else 0,
                "lab_ratio": total_labs / len(entries) if entries else 0,
                "institutional_ratio": total_institutional / len(entries) if entries else 0,
            }
        }
