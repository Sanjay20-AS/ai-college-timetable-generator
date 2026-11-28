"""
Period Allocation Strategy for Realistic Timetable Generation

This module implements intelligent strategies for allocating subjects to time periods,
ensuring realistic academic schedules that match real college timetables.

Key Principles:
1. Theory dominance in morning periods (9-12)
2. Labs concentrated in mid-to-afternoon (1-5 PM)
3. Specialized sessions (seminars, placements) in late afternoon (4-5 PM)
4. Balanced daily load distribution
5. Minimal gaps between classes for student convenience
6. Faculty teaching load spread across days
"""

from typing import Dict, List, Set, Tuple, Any
from uuid import UUID
from enum import Enum
from dataclasses import dataclass

from app import models


class PeriodType(Enum):
    """Classification of time periods in the academic day"""
    EARLY_MORNING = "early_morning"      # P1-P2 (9-11 AM) - Best for theory
    LATE_MORNING = "late_morning"        # P3 (11-12) - Theory or lab intro
    LUNCH = "lunch"                       # P4 (12-1 PM) - Break
    EARLY_AFTERNOON = "early_afternoon"  # P5 (1-2 PM) - Labs, practicals
    LATE_AFTERNOON = "late_afternoon"    # P6 (2-3 PM) - Labs, advanced topics
    EVENING = "evening"                  # P7 (3-4 PM) - Optional/special sessions


@dataclass
class PeriodAllocationScore:
    """Score for a candidate assignment based on academic quality"""
    base_score: int = 0                  # 0 = excellent, higher = worse
    theory_quality: int = 0              # Penalty for theory scheduling
    lab_quality: int = 0                 # Penalty for lab scheduling
    gap_quality: int = 0                 # Penalty for schedule gaps
    faculty_load: int = 0                # Penalty for workload imbalance
    total_score: int = 0                 # Aggregate score


class PeriodAllocator:
    """Intelligent period allocation for realistic timetables"""

    # Period mapping: period_index -> PeriodType
    PERIOD_CLASSIFICATION = {
        1: PeriodType.EARLY_MORNING,
        2: PeriodType.EARLY_MORNING,
        3: PeriodType.LATE_MORNING,
        4: PeriodType.LUNCH,
        5: PeriodType.EARLY_AFTERNOON,
        6: PeriodType.LATE_AFTERNOON,
        7: PeriodType.EVENING,
    }

    @staticmethod
    def get_period_type(period_index: int) -> PeriodType:
        """Get the academic classification of a period"""
        return PeriodAllocator.PERIOD_CLASSIFICATION.get(
            period_index, PeriodType.LATE_AFTERNOON
        )

    @staticmethod
    def is_theory_optimal_period(period_index: int) -> bool:
        """Check if period is optimal for theory classes (P1-P3)"""
        return period_index in (1, 2, 3)

    @staticmethod
    def is_lab_optimal_period(period_index: int) -> bool:
        """Check if period is optimal for lab classes (P5-P6)"""
        return period_index in (5, 6)

    @staticmethod
    def is_lunch_period(period_index: int) -> bool:
        """Check if period is lunch break"""
        return period_index == 4

    @staticmethod
    def calculate_period_score(
        subject: models.Subject,
        period_index: int,
        faculty_workload: Dict[UUID, int],
        faculty_id: UUID,
        day_load: Dict[Tuple[UUID, models.DayEnum], int],
        day: models.DayEnum,
    ) -> PeriodAllocationScore:
        """
        Calculate a comprehensive score for assigning a subject to a period.
        
        Lower scores are better.
        
        Args:
            subject: The subject being scheduled
            period_index: The period index (1-7)
            faculty_workload: Current workload per faculty
            faculty_id: Faculty member teaching this
            day_load: Current load per (faculty, day)
            day: Day of week
            
        Returns:
            PeriodAllocationScore with detailed breakdown
        """
        score = PeriodAllocationScore()
        
        # THEORY SCHEDULING QUALITY
        if subject.type == models.SubjectTypeEnum.THEORY:
            if period_index in (1, 2):
                score.theory_quality = 0  # Optimal: early morning
            elif period_index == 3:
                score.theory_quality = 1  # Good: late morning
            elif period_index in (5, 6):
                score.theory_quality = 8  # Poor: afternoon
            elif period_index == 7:
                score.theory_quality = 12  # Very poor: evening
            else:
                score.theory_quality = 5   # Moderate
        
        # LAB SCHEDULING QUALITY
        elif subject.type == models.SubjectTypeEnum.LAB:
            if period_index in (5, 6):
                score.lab_quality = 0  # Optimal: afternoon
            elif period_index in (3, 4):
                score.lab_quality = 2  # Good: around lunch
            elif period_index in (1, 2):
                score.lab_quality = 10  # Poor: morning
            elif period_index == 7:
                score.lab_quality = 5   # Moderate: evening
            else:
                score.lab_quality = 3
        
        # FACULTY WORKLOAD BALANCE
        current_workload = faculty_workload.get(faculty_id, 0)
        current_day_load = day_load.get((faculty_id, day), 0)
        
        # Penalize if faculty already has max daily load
        if current_day_load >= 4:
            score.faculty_load += 20  # Strong penalty
        elif current_day_load >= 3:
            score.faculty_load += 10  # Moderate penalty
        
        # Prefer distributing workload across days
        if current_workload >= 15:
            score.faculty_load += 5  # Penalty if near weekly max
        
        # AGGREGATE SCORE
        score.base_score = (
            score.theory_quality +
            score.lab_quality +
            score.faculty_load
        )
        score.total_score = score.base_score
        
        return score

    @staticmethod
    def recommend_periods_for_subject(
        subject: models.Subject,
        sessions_needed: int,
    ) -> List[Tuple[int, int]]:
        """
        Recommend ideal period allocations for a subject.
        
        Returns list of (period, priority_weight) where priority_weight
        indicates how important it is to use that period (higher = better).
        
        Args:
            subject: Subject to allocate
            sessions_needed: Number of weekly sessions required
            
        Returns:
            List of (period_index, priority_weight) tuples
        """
        recommendations = []
        
        if subject.type == models.SubjectTypeEnum.THEORY:
            # Theory subjects: prefer P1-3 (morning)
            # Ideal: spread across different days in morning periods
            if sessions_needed >= 4:
                recommendations.extend([
                    (1, 100),  # Highest priority
                    (2, 100),
                    (3, 95),
                    (5, 10),   # Acceptable but lower priority
                    (6, 5),
                ])
            elif sessions_needed == 3:
                recommendations.extend([
                    (1, 100),
                    (2, 100),
                    (3, 95),
                    (5, 20),
                ])
            elif sessions_needed == 2:
                recommendations.extend([
                    (1, 100),
                    (2, 100),
                    (3, 95),
                ])
            else:
                recommendations.extend([
                    (1, 100),
                    (2, 95),
                    (3, 90),
                ])
        
        elif subject.type == models.SubjectTypeEnum.LAB:
            # Lab subjects: prefer P5-6 (afternoon, 2-4 PM)
            # Also acceptable: P3-4 (around lunch)
            if sessions_needed == 4:
                recommendations.extend([
                    (5, 100),  # Highest priority
                    (6, 100),
                    (3, 60),   # Mid-priority: around lunch
                    (1, 10),
                    (2, 5),
                ])
            elif sessions_needed == 2:
                recommendations.extend([
                    (5, 100),
                    (6, 100),
                    (3, 80),
                    (4, 75),   # Lab can be just before/after lunch
                ])
            else:
                recommendations.extend([
                    (5, 100),
                    (6, 95),
                    (4, 80),
                    (3, 75),
                ])
        
        else:  # Institutional/Special sessions
            # Seminars, placements, workshops: prefer late afternoon (P5-6, P7)
            recommendations.extend([
                (6, 100),  # Highest priority
                (7, 95),
                (5, 85),
                (3, 50),   # Acceptable alternative
                (2, 20),
            ])
        
        return recommendations

    @staticmethod
    def identify_gap_opportunities(
        group_schedule: Dict[Tuple[int, int], bool],  # (day_idx, period) -> True if occupied
        timeslots: List[models.TimeSlot],
    ) -> List[Tuple[int, int]]:
        """
        Identify time slots that would create undesirable gaps in student schedule.
        
        Args:
            group_schedule: Current schedule occupancy
            timeslots: All available timeslots
            
        Returns:
            List of (day, period) tuples that should be avoided
        """
        gaps_to_avoid = []
        
        # Group timeslots by day
        slots_by_day = {}
        for slot in timeslots:
            if slot.day not in slots_by_day:
                slots_by_day[slot.day] = []
            slots_by_day[slot.day].append(slot.period_index)
        
        # For each day, check for problematic gaps
        for day, periods in slots_by_day.items():
            periods_sorted = sorted(periods)
            
            # Check for gaps in the middle of the day
            for i in range(len(periods_sorted) - 1):
                p1 = periods_sorted[i]
                p2 = periods_sorted[i + 1]
                
                # Skip lunch gap (between P4 and P5)
                if p1 == 4 and p2 == 5:
                    continue
                
                # If there's a gap > 1 period, mark the empty period as problematic
                if p2 - p1 > 1:
                    for gap_period in range(p1 + 1, p2):
                        if gap_period != 4:  # Don't penalize lunch
                            gaps_to_avoid.append((day, gap_period))
        
        return gaps_to_avoid

    @staticmethod
    def calculate_schedule_compactness(
        group_schedule: Dict[models.DayEnum, List[int]],  # day -> list of periods
    ) -> float:
        """
        Calculate how compact/efficient a student schedule is (0.0 to 1.0).
        
        1.0 = perfect compactness (no gaps except lunch)
        0.0 = highly fragmented (many gaps)
        
        Args:
            group_schedule: Schedule with occupied periods per day
            
        Returns:
            Compactness score (higher is better)
        """
        if not group_schedule:
            return 0.0
        
        total_gaps = 0
        max_possible_gaps = 0
        
        for day, periods in group_schedule.items():
            if not periods or len(periods) < 2:
                continue
            
            periods_sorted = sorted(periods)
            # Count gaps in this day
            for i in range(len(periods_sorted) - 1):
                p1 = periods_sorted[i]
                p2 = periods_sorted[i + 1]
                
                # Skip lunch gap
                if not (p1 == 4 and p2 == 5):
                    gap_size = p2 - p1 - 1
                    total_gaps += gap_size
            
            # Maximum possible gaps for this day
            max_possible_gaps += len(periods_sorted) - 1
        
        if max_possible_gaps == 0:
            return 1.0
        
        compactness = 1.0 - (total_gaps / max_possible_gaps)
        return max(0.0, min(1.0, compactness))

    @staticmethod
    def calculate_daily_load_distribution(
        faculty_schedule: Dict[Tuple[UUID, models.DayEnum], int],  # (faculty, day) -> count
        max_daily_hours: int = 4,
    ) -> float:
        """
        Calculate how well faculty load is distributed across days (0.0 to 1.0).
        
        1.0 = perfectly balanced
        0.0 = highly concentrated on few days
        
        Args:
            faculty_schedule: Load per (faculty, day)
            max_daily_hours: Maximum classes per day
            
        Returns:
            Distribution score (higher is better)
        """
        if not faculty_schedule:
            return 1.0
        
        # Calculate variance across all faculty
        all_loads = list(faculty_schedule.values())
        if not all_loads:
            return 1.0
        
        avg_load = sum(all_loads) / len(all_loads)
        variance = sum((x - avg_load) ** 2 for x in all_loads) / len(all_loads)
        
        # Normalize variance (lower variance = higher score)
        max_variance = (max_daily_hours ** 2)  # Theoretical maximum
        distribution = 1.0 - min(1.0, variance / max_variance)
        
        return distribution

    @staticmethod
    def validate_period_constraints(
        subject: models.Subject,
        period_index: int,
        faculty: models.Faculty,
    ) -> Tuple[bool, str]:
        """
        Validate that a subject can be scheduled in a given period for a faculty.
        
        Args:
            subject: Subject being scheduled
            period_index: Period index
            faculty: Faculty member
            
        Returns:
            (is_valid, reason_if_invalid)
        """
        # Check period-specific constraints
        if subject.preferred_period_type == "MORNING" and period_index >= 4:
            return False, f"Subject {subject.code} requires morning period (P1-3)"
        
        if subject.preferred_period_type == "AFTERNOON" and period_index < 4:
            return False, f"Subject {subject.code} requires afternoon period (P5-7)"
        
        # Check faculty availability
        if subject.type == models.SubjectTypeEnum.LAB:
            if period_index <= 2:
                return False, f"Faculty {faculty.name} likely unavailable for early morning lab"
        
        return True, ""


class ScheduleQualityMetrics:
    """Calculate and track schedule quality metrics"""

    @staticmethod
    def calculate_overall_quality(
        entries: List[models.TimetableEntry],
        subjects: List[models.Subject],
        groups: List[models.StudentGroup],
        faculties: List[models.Faculty],
        timeslots: List[models.TimeSlot],
    ) -> Dict[str, Any]:
        """
        Calculate comprehensive schedule quality metrics.
        
        Args:
            entries: Generated timetable entries
            subjects: All subjects
            groups: All student groups
            faculties: All faculty
            timeslots: All timeslots
            
        Returns:
            Dictionary with quality metrics
        """
        metrics = {
            "theory_morning_percentage": 0.0,
            "lab_afternoon_percentage": 0.0,
            "average_gaps_per_group": 0.0,
            "faculty_workload_balance": 0.0,
            "schedule_compactness": 0.0,
            "subject_day_distribution": 0.0,
            "overall_quality_score": 0.0,
        }
        
        if not entries:
            return metrics
        
        subject_by_id = {s.id: s for s in subjects}
        group_by_id = {g.id: g for g in groups}
        faculty_by_id = {f.id: f for f in faculties}
        slot_by_id = {s.id: s for s in timeslots}
        
        # METRIC 1: Theory in morning
        theory_entries = [
            e for e in entries
            if subject_by_id[e.subject_id].type == models.SubjectTypeEnum.THEORY
        ]
        theory_morning = sum(
            1 for e in theory_entries
            if slot_by_id[e.slot_id].period_index <= 3
        )
        metrics["theory_morning_percentage"] = (
            (theory_morning / len(theory_entries) * 100)
            if theory_entries else 0.0
        )
        
        # METRIC 2: Lab in afternoon
        lab_entries = [
            e for e in entries
            if subject_by_id[e.subject_id].type == models.SubjectTypeEnum.LAB
        ]
        lab_afternoon = sum(
            1 for e in lab_entries
            if slot_by_id[e.slot_id].period_index >= 5
        )
        metrics["lab_afternoon_percentage"] = (
            (lab_afternoon / len(lab_entries) * 100)
            if lab_entries else 0.0
        )
        
        # METRIC 3: Average gaps per group
        total_gaps = 0
        for group in groups:
            group_entries = [e for e in entries if e.student_group_id == group.id]
            if not group_entries:
                continue
            
            # Count gaps for this group
            for day in models.DayEnum:
                day_slots = sorted(
                    [s for s in timeslots if s.day == day],
                    key=lambda s: s.period_index,
                )
                for slot in day_slots:
                    has_class = any(
                        e.slot_id == slot.id for e in group_entries
                    )
                    if has_class:
                        # Count gaps after this slot
                        for next_slot in day_slots:
                            if next_slot.period_index > slot.period_index + 1:
                                has_next = any(
                                    e.slot_id == next_slot.id
                                    for e in group_entries
                                )
                                if has_next:
                                    gap_size = next_slot.period_index - slot.period_index - 1
                                    if gap_size > 0 and slot.period_index != 4:
                                        total_gaps += gap_size
        
        metrics["average_gaps_per_group"] = (
            (total_gaps / len(groups))
            if groups else 0.0
        )
        
        # METRIC 4: Faculty workload balance (variance)
        faculty_loads = {}
        for e in entries:
            faculty_loads[e.faculty_id] = faculty_loads.get(e.faculty_id, 0) + 1
        
        if faculty_loads:
            avg_load = sum(faculty_loads.values()) / len(faculty_loads)
            variance = sum(
                (load - avg_load) ** 2 for load in faculty_loads.values()
            ) / len(faculty_loads)
            # Normalize: lower variance is better (0 = perfect, 1 = worst)
            max_variance = (max(f.max_hours_per_week for f in faculties)) ** 2
            metrics["faculty_workload_balance"] = 1.0 - min(1.0, variance / max_variance)
        
        # METRIC 5: Overall compactness (simplified)
        metrics["schedule_compactness"] = 1.0 - (
            metrics["average_gaps_per_group"] / 10.0  # Normalize
        )
        metrics["schedule_compactness"] = max(0.0, min(1.0, metrics["schedule_compactness"]))
        
        # METRIC 6: Overall quality score (weighted combination)
        metrics["overall_quality_score"] = (
            (metrics["theory_morning_percentage"] / 100) * 0.25 +  # 25%
            (metrics["lab_afternoon_percentage"] / 100) * 0.25 +   # 25%
            (1.0 - metrics["average_gaps_per_group"] / 10) * 0.25 +  # 25%
            metrics["faculty_workload_balance"] * 0.25              # 25%
        )
        metrics["overall_quality_score"] = max(0.0, min(1.0, metrics["overall_quality_score"]))
        
        return metrics
