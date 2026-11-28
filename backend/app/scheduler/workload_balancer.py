"""
Faculty Workload Balancer for Realistic Timetable Generation

This module implements intelligent faculty workload distribution to ensure:
1. Fair load distribution across all faculty
2. No single faculty member is overloaded
3. Preferences and constraints are respected
4. Specialization requirements are met
5. Teaching load is spread across the week
"""

from typing import Dict, List, Tuple, Any, Optional
from uuid import UUID
from collections import defaultdict
from dataclasses import dataclass
from statistics import mean, stdev, variance

from app import models


@dataclass
class FacultyWorkloadStats:
    """Statistics for a faculty member's workload"""
    faculty_id: UUID
    faculty_name: str
    total_hours: int
    weekly_limit: int
    daily_limit: int
    days_teaching: int
    average_daily_load: float
    days_at_max: int  # Days with max load
    days_overloaded: int  # Days exceeding daily limit
    subject_variety: int  # Number of different subjects taught
    preferred_period_utilization: float  # % of preferred periods used
    load_distribution_score: float  # 0-1, how evenly spread (1 = perfect)
    feasibility_score: float  # 0-1, how feasible the load is
    quality_score: float  # 0-1, overall quality of workload assignment


class WorkloadBalancer:
    """Intelligent faculty workload balancing"""

    # Workload guidelines for engineering colleges
    STANDARD_WEEKLY_HOURS = 18  # Default max
    STANDARD_DAILY_HOURS = 4    # Default max per day
    MIN_SESSIONS_FOR_VARIETY = 3  # Different subjects to prevent monotony
    IDEAL_WORKLOAD_VARIANCE = 1.5  # Target variance in hours across faculty

    @staticmethod
    def analyze_faculty_workload(
        faculty: models.Faculty,
        entries: List[models.TimetableEntry],
        timeslots: List[models.TimeSlot],
        subjects: Dict[UUID, models.Subject],
    ) -> FacultyWorkloadStats:
        """
        Analyze workload for a single faculty member.
        
        Args:
            faculty: Faculty member to analyze
            entries: All timetable entries
            timeslots: All timeslots
            subjects: Subject lookup dict
            
        Returns:
            FacultyWorkloadStats with detailed breakdown
        """
        # Filter entries for this faculty
        faculty_entries = [e for e in entries if e.faculty_id == faculty.id]
        
        # Create slot lookup
        slot_by_id = {s.id: s for s in timeslots}
        
        # Calculate basic stats
        total_hours = len(faculty_entries)
        
        # Count teaching days
        teaching_days = set()
        days_by_load = defaultdict(int)
        
        for entry in faculty_entries:
            slot = slot_by_id.get(entry.slot_id)
            if slot:
                teaching_days.add(slot.day)
                days_by_load[slot.day] += 1
        
        # Daily load analysis
        days_at_max = sum(1 for load in days_by_load.values() if load >= faculty.max_hours_per_day)
        days_overloaded = sum(1 for load in days_by_load.values() if load > faculty.max_hours_per_day)
        
        # Subject variety
        subject_ids = set(e.subject_id for e in faculty_entries)
        subject_variety = len(subject_ids)
        
        # Preferred period utilization
        preferred_periods = set(faculty.preferred_periods or [])
        preferred_used = 0
        if preferred_periods:
            for entry in faculty_entries:
                slot = slot_by_id.get(entry.slot_id)
                if slot and slot.period_index in preferred_periods:
                    preferred_used += 1
        preferred_utilization = (preferred_used / len(faculty_entries)) if faculty_entries else 0.0
        
        # Load distribution score (variance across days)
        if len(days_by_load) > 1:
            daily_loads = list(days_by_load.values())
            avg_daily = mean(daily_loads)
            load_variance = variance(daily_loads) if len(daily_loads) > 1 else 0
            # Normalize: lower variance = higher score
            max_variance = (faculty.max_hours_per_day ** 2)
            load_distribution_score = 1.0 - min(1.0, load_variance / max_variance)
        else:
            load_distribution_score = 1.0 if len(days_by_load) > 0 else 0.0
        
        # Feasibility score
        feasibility_score = 1.0
        if total_hours > faculty.max_hours_per_week:
            feasibility_score = 0.0  # Hard violation
        elif days_overloaded > 0:
            feasibility_score = max(0.0, 1.0 - (days_overloaded * 0.2))
        
        # Average daily load
        average_daily = total_hours / len(teaching_days) if teaching_days else 0
        
        # Overall quality score
        quality_score = (
            (feasibility_score * 0.4) +  # 40% - must be feasible
            (load_distribution_score * 0.3) +  # 30% - even distribution
            (preferred_utilization * 0.2) +  # 20% - use preferences
            (min(1.0, subject_variety / WorkloadBalancer.MIN_SESSIONS_FOR_VARIETY) * 0.1)  # 10% - variety
        )
        
        return FacultyWorkloadStats(
            faculty_id=faculty.id,
            faculty_name=faculty.name,
            total_hours=total_hours,
            weekly_limit=faculty.max_hours_per_week,
            daily_limit=faculty.max_hours_per_day,
            days_teaching=len(teaching_days),
            average_daily_load=average_daily,
            days_at_max=days_at_max,
            days_overloaded=days_overloaded,
            subject_variety=subject_variety,
            preferred_period_utilization=preferred_utilization,
            load_distribution_score=load_distribution_score,
            feasibility_score=feasibility_score,
            quality_score=quality_score,
        )

    @staticmethod
    def calculate_workload_fairness(
        faculties: List[models.Faculty],
        entries: List[models.TimetableEntry],
        timeslots: List[models.TimeSlot],
        subjects: Dict[UUID, models.Subject],
    ) -> Dict[str, Any]:
        """
        Calculate overall workload fairness metrics for all faculty.
        
        Returns:
            Dictionary with fairness metrics
        """
        # Calculate workload for each faculty
        faculty_stats = []
        for faculty in faculties:
            stats = WorkloadBalancer.analyze_faculty_workload(
                faculty, entries, timeslots, subjects
            )
            faculty_stats.append(stats)
        
        if not faculty_stats:
            return {
                'fairness_score': 0.0,
                'workload_variance': 0.0,
                'max_deviation': 0.0,
                'overloaded_faculty': 0,
                'underutilized_faculty': 0,
            }
        
        # Calculate fairness metrics
        workloads = [s.total_hours for s in faculty_stats]
        avg_workload = mean(workloads)
        
        if len(workloads) > 1:
            workload_var = variance(workloads)
            workload_std = workload_var ** 0.5
        else:
            workload_var = 0.0
            workload_std = 0.0
        
        # Calculate deviations
        max_deviation = max(abs(w - avg_workload) for w in workloads)
        
        # Count problems
        overloaded = sum(1 for s in faculty_stats if s.feasibility_score < 0.5)
        underutilized = sum(1 for s in faculty_stats if s.total_hours < (avg_workload * 0.5))
        
        # Fairness score: how evenly distributed workload is
        # 1.0 = perfect fairness, 0.0 = highly unfair
        fairness_score = max(0.0, 1.0 - (workload_std / avg_workload) if avg_workload > 0 else 1.0)
        
        return {
            'fairness_score': fairness_score,
            'average_workload': avg_workload,
            'workload_variance': workload_var,
            'workload_stddev': workload_std,
            'max_deviation': max_deviation,
            'overloaded_faculty': overloaded,
            'underutilized_faculty': underutilized,
            'faculty_stats': faculty_stats,
        }

    @staticmethod
    def identify_workload_problems(
        faculties: List[models.Faculty],
        entries: List[models.TimetableEntry],
        timeslots: List[models.TimeSlot],
        subjects: Dict[UUID, models.Subject],
    ) -> Dict[str, List[Tuple[UUID, str]]]:
        """
        Identify specific workload problems for each faculty.
        
        Returns:
            Dictionary with problem categories and affected faculty
        """
        problems = {
            'overloaded_weekly': [],      # Exceeds weekly limit
            'overloaded_daily': [],        # Multiple days over daily limit
            'underutilized': [],           # Teaching < 50% of average
            'unbalanced_distribution': [], # Load not spread evenly
            'limited_subject_variety': [], # Teaching only 1-2 subjects
        }
        
        fairness = WorkloadBalancer.calculate_workload_fairness(
            faculties, entries, timeslots, subjects
        )
        
        avg_workload = fairness.get('average_workload', 0)
        
        for stats in fairness.get('faculty_stats', []):
            faculty_id = stats.faculty_id
            
            # Check weekly overload
            if stats.total_hours > stats.weekly_limit:
                problems['overloaded_weekly'].append(
                    (faculty_id, f"Teaching {stats.total_hours} hours (limit: {stats.weekly_limit})")
                )
            
            # Check daily overload
            if stats.days_overloaded > 1:
                problems['overloaded_daily'].append(
                    (faculty_id, f"{stats.days_overloaded} days exceeding daily limit")
                )
            
            # Check underutilization
            if stats.total_hours < (avg_workload * 0.5):
                problems['underutilized'].append(
                    (faculty_id, f"Teaching {stats.total_hours} hours (avg: {avg_workload:.1f})")
                )
            
            # Check distribution
            if stats.load_distribution_score < 0.5:
                problems['unbalanced_distribution'].append(
                    (faculty_id, f"Uneven daily distribution (score: {stats.load_distribution_score:.2f})")
                )
            
            # Check subject variety
            if stats.subject_variety <= 1:
                problems['limited_subject_variety'].append(
                    (faculty_id, f"Teaching only {stats.subject_variety} subject(s)")
                )
        
        return problems

    @staticmethod
    def suggest_workload_redistribution(
        faculties: List[models.Faculty],
        entries: List[models.TimetableEntry],
        timeslots: List[models.TimeSlot],
        subjects: Dict[UUID, models.Subject],
        max_suggestions: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Suggest specific workload redistribution moves to improve fairness.
        
        Returns:
            List of suggested moves with potential impact
        """
        suggestions = []
        
        problems = WorkloadBalancer.identify_workload_problems(
            faculties, entries, timeslots, subjects
        )
        
        # Prioritize: fix overloaded faculty first
        for faculty_id, reason in problems['overloaded_weekly']:
            suggestion = {
                'type': 'redistribute_to_other_faculty',
                'from_faculty_id': faculty_id,
                'reason': f"Faculty overloaded: {reason}",
                'priority': 'HIGH',
                'potential_impact': 'Reduces workload for overloaded faculty',
            }
            suggestions.append(suggestion)
            if len(suggestions) >= max_suggestions:
                break
        
        # Then: balance heavily loaded vs underutilized
        if len(suggestions) < max_suggestions:
            overloaded = [f for f in faculties if any(
                e.faculty_id == f.id for e in entries
            )]
            overloaded.sort(
                key=lambda f: sum(1 for e in entries if e.faculty_id == f.id),
                reverse=True
            )
            
            underutilized = [f for f in faculties if sum(1 for e in entries if e.faculty_id == f.id) == 0]
            
            for heavy_faculty in overloaded[:3]:
                for light_faculty in underutilized:
                    if len(suggestions) >= max_suggestions:
                        break
                    
                    heavy_load = sum(1 for e in entries if e.faculty_id == heavy_faculty.id)
                    if heavy_load >= heavy_faculty.max_hours_per_week:
                        suggestion = {
                            'type': 'move_sessions_to_other_faculty',
                            'from_faculty_id': heavy_faculty.id,
                            'to_faculty_id': light_faculty.id,
                            'reason': f"{heavy_faculty.name} ({heavy_load}h) → {light_faculty.name} ({0}h)",
                            'priority': 'MEDIUM',
                            'potential_impact': 'Better load balance',
                        }
                        suggestions.append(suggestion)
        
        return suggestions

    @staticmethod
    def calculate_workload_penalty_score(
        faculty_stats: FacultyWorkloadStats,
    ) -> int:
        """
        Calculate penalty score for a faculty's workload (used in solver).
        
        Lower score = better.
        """
        penalty = 0
        
        # Penalty for overload
        if faculty_stats.total_hours > faculty_stats.weekly_limit:
            excess = faculty_stats.total_hours - faculty_stats.weekly_limit
            penalty += excess * 100  # Heavy penalty for overload
        
        # Penalty for daily overload
        penalty += faculty_stats.days_overloaded * 50
        
        # Penalty for uneven distribution
        penalty += int((1.0 - faculty_stats.load_distribution_score) * 20)
        
        # Penalty for underutilization (if significantly below average)
        # This is lighter - we'd rather have someone underutilized than overloaded
        
        return penalty
