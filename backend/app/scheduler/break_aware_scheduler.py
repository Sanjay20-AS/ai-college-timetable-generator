"""
Break-Aware Scheduling for Realistic Timetable Generation

This module implements intelligent handling of breaks (lunch, inter-period breaks)
to ensure realistic and practical timetables that respect:
1. Lunch break (P4): Clear demarcation between morning (P1-3) and afternoon (P5-7)
2. Inter-period breaks: Short breaks between consecutive classes
3. Faculty mobility: Adequate time to move between locations
4. Lab setup time: Additional time needed before/after lab sessions
5. Natural clustering: Morning block (P1-3) and afternoon block (P5-7)
"""

from typing import Dict, List, Set, Tuple, Any, Optional
from uuid import UUID
from collections import defaultdict
from enum import Enum
from dataclasses import dataclass

from app import models


class BreakType(Enum):
    """Types of breaks in the academic day"""
    LUNCH = "lunch"                    # P4 (12-1 PM) - Mandatory 1-hour break
    INTER_PERIOD = "inter_period"      # 10 minutes between periods
    CLASS_END = "class_end"            # Time to leave classroom after class
    CLASS_START = "class_start"        # Time to setup classroom before class
    TRANSITION = "transition"          # Time to move between buildings


@dataclass
class BreakConstraint:
    """Constraint related to breaks in schedule"""
    break_type: BreakType
    period_before: Optional[int]       # Period ending before break (None = start of day)
    period_after: Optional[int]        # Period starting after break (None = end of day)
    minimum_gap_minutes: int           # Minimum required gap
    preferred_gap_minutes: int         # Preferred gap (for comfort/quality)
    is_hard_constraint: bool           # Must be satisfied (vs. soft preference)


class BreakAwareScheduler:
    """Implements break-aware scheduling logic"""

    # Standard break definitions for Indian engineering colleges
    STANDARD_BREAK_CONSTRAINTS = [
        # Lunch break: P4 is completely free
        BreakConstraint(
            break_type=BreakType.LUNCH,
            period_before=3,
            period_after=5,
            minimum_gap_minutes=60,
            preferred_gap_minutes=60,
            is_hard_constraint=True,
        ),
        # Inter-period breaks
        BreakConstraint(
            break_type=BreakType.INTER_PERIOD,
            period_before=1,
            period_after=2,
            minimum_gap_minutes=0,  # Back-to-back allowed
            preferred_gap_minutes=10,
            is_hard_constraint=False,
        ),
        BreakConstraint(
            break_type=BreakType.INTER_PERIOD,
            period_before=2,
            period_after=3,
            minimum_gap_minutes=0,
            preferred_gap_minutes=10,
            is_hard_constraint=False,
        ),
        # Morning to afternoon transition (with lunch)
        BreakConstraint(
            break_type=BreakType.TRANSITION,
            period_before=3,
            period_after=5,
            minimum_gap_minutes=60,  # Lunch
            preferred_gap_minutes=75,  # Lunch + a little buffer
            is_hard_constraint=True,
        ),
        # Afternoon inter-period breaks
        BreakConstraint(
            break_type=BreakType.INTER_PERIOD,
            period_before=5,
            period_after=6,
            minimum_gap_minutes=0,
            preferred_gap_minutes=10,
            is_hard_constraint=False,
        ),
        BreakConstraint(
            break_type=BreakType.INTER_PERIOD,
            period_before=6,
            period_after=7,
            minimum_gap_minutes=0,
            preferred_gap_minutes=10,
            is_hard_constraint=False,
        ),
    ]

    @staticmethod
    def validate_break_compliance(
        timeslots: List[models.TimeSlot],
    ) -> Tuple[bool, List[str]]:
        """
        Validate that timeslot definitions respect break constraints.
        
        Returns:
            (is_valid, list_of_issues)
        """
        issues = []
        
        # Group by day
        slots_by_day: Dict[models.DayEnum, List[models.TimeSlot]] = defaultdict(list)
        for slot in timeslots:
            slots_by_day[slot.day].append(slot)
        
        # Check lunch period exists as P4
        for day, day_slots in slots_by_day.items():
            period_indices = {s.period_index for s in day_slots}
            
            if 4 not in period_indices:
                issues.append(f"Day {day.value}: Missing P4 (lunch period)")
            
            # Check that lunch is actually free (no classes scheduled)
            lunch_slots = [s for s in day_slots if s.period_index == 4]
            if lunch_slots and len(lunch_slots) > 1:
                issues.append(f"Day {day.value}: Multiple slots for P4 (lunch)")
        
        # Check time gaps between periods
        for day, day_slots in slots_by_day.items():
            day_slots_sorted = sorted(day_slots, key=lambda s: s.period_index)
            
            for i in range(len(day_slots_sorted) - 1):
                current_slot = day_slots_sorted[i]
                next_slot = day_slots_sorted[i + 1]
                
                # Calculate gap
                gap_minutes = (
                    (next_slot.start_time.hour * 60 + next_slot.start_time.minute) -
                    (current_slot.end_time.hour * 60 + current_slot.end_time.minute)
                )
                
                # Special check: P4 (lunch) should have large gap
                if current_slot.period_index == 3 and next_slot.period_index == 5:
                    if gap_minutes < 60:
                        issues.append(
                            f"Day {day.value}: Lunch break too short ({gap_minutes} min, need 60)"
                        )
        
        return len(issues) == 0, issues

    @staticmethod
    def calculate_break_quality_penalty(
        faculty: models.Faculty,
        day: models.DayEnum,
        periods: List[int],
        timeslots: List[models.TimeSlot],
    ) -> int:
        """
        Calculate penalty for break-related scheduling issues.
        
        Args:
            faculty: Faculty member
            day: Day of week
            periods: Periods faculty teaches (sorted)
            timeslots: All available timeslots
            
        Returns:
            Penalty score (0 = excellent, higher = worse)
        """
        penalty = 0
        
        if not periods or len(periods) < 2:
            return penalty
        
        slot_by_id = {s.id: s for s in timeslots}
        day_slots = sorted([s for s in timeslots if s.day == day], key=lambda s: s.period_index)
        
        periods_sorted = sorted(periods)
        
        # Check for breaks that cross lunch boundary poorly
        crosses_lunch = any(p <= 3 for p in periods_sorted) and any(p >= 5 for p in periods_sorted)
        
        if crosses_lunch and any(p == 4 for p in periods_sorted):
            # Faculty has class at P4 (lunch)? Very bad
            penalty += 100
        elif crosses_lunch:
            # Crosses lunch but respects it - check gap size
            last_morning = max([p for p in periods_sorted if p <= 3], default=None)
            first_afternoon = min([p for p in periods_sorted if p >= 5], default=None)
            
            if last_morning and first_afternoon:
                # Gap between P3 and P5 should be >= 60 minutes (lunch)
                if first_afternoon - last_morning > 1:
                    # Good: has lunch period
                    penalty += 0
                else:
                    # No lunch period? This shouldn't happen with valid timeslots
                    penalty += 50
        
        # Check for isolated periods causing long gaps
        for i in range(len(periods_sorted) - 1):
            gap = periods_sorted[i + 1] - periods_sorted[i]
            
            # Skip lunch gap (3->5 is expected)
            if periods_sorted[i] == 3 and periods_sorted[i + 1] == 5:
                continue
            
            # Penalty for gaps > 1 period (indicates fragmentation)
            if gap > 1:
                penalty += (gap - 1) * 5
        
        # Bonus for compact clusters
        num_clusters = 1
        for i in range(len(periods_sorted) - 1):
            if periods_sorted[i + 1] - periods_sorted[i] > 1:
                if not (periods_sorted[i] == 3 and periods_sorted[i + 1] == 5):
                    num_clusters += 1
        
        if num_clusters == 1:
            penalty -= 10  # Bonus for single cluster
        elif num_clusters == 2:
            penalty -= 5   # Slight bonus for two clusters (morning + afternoon)
        
        return penalty

    @staticmethod
    def identify_break_violations(
        entries: List[models.TimetableEntry],
        faculties: List[models.Faculty],
        timeslots: List[models.TimeSlot],
    ) -> List[Dict[str, Any]]:
        """
        Identify schedule violations related to breaks.
        
        Returns:
            List of violation records
        """
        violations = []
        
        slot_by_id = {s.id: s for s in timeslots}
        faculty_by_id = {f.id: f for f in faculties}
        
        # Check each faculty's schedule
        for faculty in faculties:
            faculty_entries = [e for e in entries if e.faculty_id == faculty.id]
            
            # Group by day
            by_day: Dict[models.DayEnum, List[int]] = defaultdict(list)
            for entry in faculty_entries:
                slot = slot_by_id.get(entry.slot_id)
                if slot:
                    by_day[slot.day].append(slot.period_index)
            
            # Check each day
            for day, periods in by_day.items():
                periods_sorted = sorted(set(periods))
                
                # Check: no faculty should have P4 (lunch)
                if 4 in periods_sorted:
                    violations.append({
                        'type': 'lunch_period_scheduled',
                        'severity': 'CRITICAL',
                        'faculty_id': faculty.id,
                        'faculty_name': faculty.name,
                        'day': day.value,
                        'description': f"{faculty.name} has class scheduled during lunch (P4) on {day.value}",
                    })
                
                # Check: if crosses lunch, should have gap
                morning_periods = [p for p in periods_sorted if p <= 3]
                afternoon_periods = [p for p in periods_sorted if p >= 5]
                
                if morning_periods and afternoon_periods:
                    # Has both morning and afternoon classes
                    # This is OK - lunch is natural break
                    pass
        
        return violations

    @staticmethod
    def suggest_break_optimization_moves(
        entries: List[models.TimetableEntry],
        faculties: List[models.Faculty],
        timeslots: List[models.TimeSlot],
        max_suggestions: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Suggest specific moves to optimize break usage.
        
        Returns:
            List of optimization suggestions
        """
        suggestions = []
        
        # Check for violations first
        violations = BreakAwareScheduler.identify_break_violations(
            entries, faculties, timeslots
        )
        
        for violation in violations:
            if len(suggestions) >= max_suggestions:
                break
            
            if violation['type'] == 'lunch_period_scheduled':
                suggestion = {
                    'type': 'move_class_away_from_lunch',
                    'faculty_id': violation['faculty_id'],
                    'day': violation['day'],
                    'current_period': 4,
                    'suggested_periods': [3, 5, 6, 7],
                    'priority': 'HIGH',
                    'description': f"Move {violation['faculty_name']}'s class from P4 (lunch)",
                }
                suggestions.append(suggestion)
        
        # Additional optimization: suggest clustering to respect breaks
        for faculty in faculties:
            if len(suggestions) >= max_suggestions:
                break
            
            faculty_entries = [e for e in entries if e.faculty_id == faculty.id]
            slot_by_id = {s.id: s for s in timeslots}
            
            # Analyze fragmentation across lunch
            by_day: Dict[models.DayEnum, List[int]] = defaultdict(list)
            for entry in faculty_entries:
                slot = slot_by_id.get(entry.slot_id)
                if slot:
                    by_day[slot.day].append(slot.period_index)
            
            for day, periods in by_day.items():
                periods_sorted = sorted(set(periods))
                
                # Check if faculty teaches across lunch with gaps
                morning = [p for p in periods_sorted if p <= 3]
                afternoon = [p for p in periods_sorted if p >= 5]
                
                if morning and afternoon:
                    # Consider consolidating to one block
                    suggestion = {
                        'type': 'consolidate_teaching_block',
                        'faculty_id': faculty.id,
                        'day': day.value,
                        'current_periods': periods_sorted,
                        'suggested_consolidation': 'morning' if len(morning) > len(afternoon) else 'afternoon',
                        'priority': 'MEDIUM',
                        'description': f"Consolidate {faculty.name}'s schedule on {day.value}",
                    }
                    suggestions.append(suggestion)
                    break
        
        return suggestions

    @staticmethod
    def calculate_break_respect_score(
        entries: List[models.TimetableEntry],
        timeslots: List[models.TimeSlot],
    ) -> float:
        """
        Calculate how well the schedule respects breaks (0-1).
        
        1.0 = Perfect break respect
        0.0 = Severe break violations
        
        Returns:
            Break respect score
        """
        violations = BreakAwareScheduler.identify_break_violations(
            entries, [], timeslots
        )
        
        # Each violation reduces score
        critical_violations = sum(1 for v in violations if v.get('severity') == 'CRITICAL')
        warning_violations = sum(1 for v in violations if v.get('severity') == 'WARNING')
        
        # Scoring: start at 1.0, deduct for violations
        score = 1.0
        score -= critical_violations * 0.3  # Critical = -0.3 each
        score -= warning_violations * 0.1   # Warning = -0.1 each
        
        return max(0.0, score)


class LunchBreakOptimizer:
    """Specialized optimizer for lunch break handling"""

    LUNCH_PERIOD = 4
    MORNING_PERIODS = [1, 2, 3]
    AFTERNOON_PERIODS = [5, 6, 7]

    @staticmethod
    def is_lunch_aligned(periods: List[int]) -> bool:
        """
        Check if period list respects lunch break.
        
        True if: all periods are morning OR all are afternoon OR crosses lunch properly
        """
        if not periods:
            return True
        
        has_morning = any(p in LunchBreakOptimizer.MORNING_PERIODS for p in periods)
        has_afternoon = any(p in LunchBreakOptimizer.AFTERNOON_PERIODS for p in periods)
        
        # If has both, must have lunch gap
        if has_morning and has_afternoon:
            # Check gap
            morning_max = max([p for p in periods if p in LunchBreakOptimizer.MORNING_PERIODS])
            afternoon_min = min([p for p in periods if p in LunchBreakOptimizer.AFTERNOON_PERIODS])
            
            return afternoon_min - morning_max >= 2  # P3 -> P5 has P4 between
        
        return True

    @staticmethod
    def suggest_lunch_aligned_redistribution(
        periods: List[int],
    ) -> Optional[List[int]]:
        """
        Suggest how to redistribute periods to align with lunch.
        
        Returns:
            Suggested periods, or None if already optimal
        """
        if not LunchBreakOptimizer.is_lunch_aligned(periods):
            # If mixed without lunch, consolidate
            morning = [p for p in periods if p in LunchBreakOptimizer.MORNING_PERIODS]
            afternoon = [p for p in periods if p in LunchBreakOptimizer.AFTERNOON_PERIODS]
            
            # Move afternoon periods to morning
            if len(morning) > len(afternoon):
                return sorted(morning)
            # Move morning periods to afternoon
            else:
                return sorted(afternoon)
        
        return None
