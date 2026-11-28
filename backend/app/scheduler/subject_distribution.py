"""
Subject Distribution Strategy for Realistic Timetable Generation

This module implements intelligent distribution of subjects across the week,
ensuring academic coherence and student learning optimization through:
1. Spreading same subjects across different days (avoid monotony)
2. Clustering related subjects (e.g., theory + corresponding lab)
3. Balancing daily subject variety
4. Respecting subject prerequisites and sequencing
5. Optimizing for spaced learning (cognitive science best practice)
"""

from typing import Dict, List, Set, Tuple, Any, Optional
from uuid import UUID
from collections import defaultdict
from dataclasses import dataclass

from app import models


@dataclass
class SubjectDistributionMetrics:
    """Metrics for how well a subject is distributed across the week"""
    subject_id: UUID
    subject_code: str
    subject_name: str
    group_id: UUID
    total_sessions: int  # Total sessions per week
    days_used: int  # Number of different days used
    max_sessions_per_day: int  # Worst-case clustering
    distribution_score: float  # 0-1, higher = better spread
    coherence_score: float  # 0-1, how well grouped theory+lab
    quality_score: float  # 0-1, overall quality


class SubjectDistributor:
    """Intelligent subject distribution across week"""

    # Ideal distribution patterns for different session counts
    IDEAL_PATTERNS = {
        # sessions_per_week: ideal_day_distribution
        1: [1],  # Single session, any day
        2: [1, 1],  # One per day (2 different days)
        3: [1, 1, 1],  # One per day (3 different days)
        4: [1, 1, 1, 1],  # One per day (4 different days)
        5: [1, 2, 1, 1],  # Spread across days, one day has 2
        6: [1, 1, 2, 1, 1],  # More even spread
        7: [1, 1, 1, 2, 1, 1],  # Good spread
    }

    DAYS_IN_WEEK = 6  # Monday to Saturday

    @staticmethod
    def calculate_distribution_quality(
        subject: models.Subject,
        entries: List[models.TimetableEntry],
        group_id: UUID,
        timeslots: List[models.TimeSlot],
    ) -> SubjectDistributionMetrics:
        """
        Calculate how well a subject is distributed for a group.
        
        Args:
            subject: Subject being analyzed
            entries: All timetable entries
            group_id: Student group ID
            timeslots: All timeslots
            
        Returns:
            SubjectDistributionMetrics with detailed breakdown
        """
        # Filter entries for this subject and group
        subject_entries = [
            e for e in entries
            if e.subject_id == subject.id and e.student_group_id == group_id
        ]
        
        # Create timeslot lookup
        slot_by_id = {s.id: s for s in timeslots}
        
        # Count sessions per day
        sessions_per_day = defaultdict(int)
        days_used = set()
        
        for entry in subject_entries:
            slot = slot_by_id.get(entry.slot_id)
            if slot:
                sessions_per_day[slot.day] += 1
                days_used.add(slot.day)
        
        total_sessions = len(subject_entries)
        max_sessions_per_day = max(sessions_per_day.values()) if sessions_per_day else 0
        num_days_used = len(days_used)
        
        # Calculate distribution score (how well spread across days)
        # Ideal: sessions spread evenly across different days
        if total_sessions == 0:
            distribution_score = 0.0
        else:
            # Penalize clustering on same day
            # Perfect spread: each session on different day
            # Worst spread: all sessions on same day
            ideal_days = min(total_sessions, SubjectDistributor.DAYS_IN_WEEK)
            distribution_score = num_days_used / ideal_days
        
        # Calculate coherence score (theory vs lab relationship)
        coherence_score = 1.0
        if subject.type == models.SubjectTypeEnum.LAB:
            # Labs should be clustered (consecutive periods preferred)
            # Check if lab sessions are on same day or consecutive days
            if len(days_used) > 2:
                # Lab spread across too many days = bad
                coherence_score = max(0.3, 1.0 - (len(days_used) / 5))
            elif len(days_used) == 1:
                # All on same day = good
                coherence_score = 1.0
            else:
                # Across 2 days = acceptable
                coherence_score = 0.9
        else:
            # Theory should be spread
            if num_days_used >= 3:
                coherence_score = 0.9 + (0.1 * min(1.0, (num_days_used / 4)))
            else:
                coherence_score = 0.5 + (0.4 * (num_days_used / 2))
        
        # Overall quality score
        quality_score = (
            (distribution_score * 0.5) +  # 50% - spread across days
            (coherence_score * 0.5)        # 50% - coherence
        )
        
        return SubjectDistributionMetrics(
            subject_id=subject.id,
            subject_code=subject.code,
            subject_name=subject.name,
            group_id=group_id,
            total_sessions=total_sessions,
            days_used=num_days_used,
            max_sessions_per_day=max_sessions_per_day,
            distribution_score=distribution_score,
            coherence_score=coherence_score,
            quality_score=quality_score,
        )

    @staticmethod
    def analyze_all_subjects(
        subjects: List[models.Subject],
        entries: List[models.TimetableEntry],
        groups: List[models.StudentGroup],
        timeslots: List[models.TimeSlot],
    ) -> List[SubjectDistributionMetrics]:
        """
        Analyze distribution quality for all subjects across all groups.
        
        Returns:
            List of SubjectDistributionMetrics, sorted by quality
        """
        metrics = []
        
        for subject in subjects:
            for group in groups:
                metric = SubjectDistributor.calculate_distribution_quality(
                    subject, entries, group.id, timeslots
                )
                if metric.total_sessions > 0:  # Only include subjects that are actually scheduled
                    metrics.append(metric)
        
        # Sort by quality (worst first)
        metrics.sort(key=lambda m: m.quality_score)
        
        return metrics

    @staticmethod
    def identify_poorly_distributed_subjects(
        subjects: List[models.Subject],
        entries: List[models.TimetableEntry],
        groups: List[models.StudentGroup],
        timeslots: List[models.TimeSlot],
        quality_threshold: float = 0.5,
    ) -> List[SubjectDistributionMetrics]:
        """
        Identify subjects with poor distribution (all on same day, etc).
        
        Args:
            quality_threshold: Minimum quality score to be acceptable (0-1)
            
        Returns:
            List of poorly distributed subjects
        """
        all_metrics = SubjectDistributor.analyze_all_subjects(
            subjects, entries, groups, timeslots
        )
        
        return [m for m in all_metrics if m.quality_score < quality_threshold]

    @staticmethod
    def suggest_distribution_improvements(
        subject: models.Subject,
        entries: List[models.TimetableEntry],
        group_id: UUID,
        timeslots: List[models.TimeSlot],
        max_suggestions: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        Suggest specific changes to improve subject distribution.
        
        Returns:
            List of suggested improvements
        """
        suggestions = []
        
        # Get current distribution
        subject_entries = [
            e for e in entries
            if e.subject_id == subject.id and e.student_group_id == group_id
        ]
        
        if not subject_entries:
            return suggestions
        
        slot_by_id = {s.id: s for s in timeslots}
        
        # Analyze current distribution
        sessions_per_day = defaultdict(list)
        for entry in subject_entries:
            slot = slot_by_id.get(entry.slot_id)
            if slot:
                sessions_per_day[slot.day].append(entry)
        
        # Find problematic days (multiple sessions)
        for day, day_entries in sessions_per_day.items():
            if len(day_entries) > 1:
                suggestion = {
                    'type': 'spread_sessions_to_different_days',
                    'subject_id': subject.id,
                    'group_id': group_id,
                    'current_day': day.value,
                    'sessions_on_day': len(day_entries),
                    'description': f"Spread {len(day_entries)} sessions of {subject.code} from {day.value}",
                    'priority': 'MEDIUM' if len(day_entries) == 2 else 'HIGH',
                }
                suggestions.append(suggestion)
                if len(suggestions) >= max_suggestions:
                    break
        
        return suggestions

    @staticmethod
    def calculate_daily_subject_variety(
        entries: List[models.TimetableEntry],
        groups: List[models.StudentGroup],
        timeslots: List[models.TimeSlot],
        subject_by_id: Dict[UUID, models.Subject],
    ) -> float:
        """
        Calculate how much variety students get each day (0-1).
        
        1.0 = Different subjects every day
        0.0 = Same subject repeated every day
        
        Returns:
            Variety score
        """
        daily_variety_scores = []
        
        for group in groups:
            group_entries = [e for e in entries if e.student_group_id == group.id]
            
            for day in models.DayEnum:
                day_entries = [
                    e for e in group_entries
                    if timeslots[0].__class__.__dict__.get('day') == day
                    or any(s.id == e.slot_id and s.day == day for s in timeslots)
                ]
                
                if not day_entries:
                    continue
                
                # Count unique subjects
                unique_subjects = len(set(e.subject_id for e in day_entries))
                max_possible = len(day_entries)
                
                # Variety score for this day
                if max_possible > 0:
                    variety = unique_subjects / max_possible
                    daily_variety_scores.append(variety)
        
        if not daily_variety_scores:
            return 1.0
        
        avg_variety = sum(daily_variety_scores) / len(daily_variety_scores)
        return avg_variety

    @staticmethod
    def calculate_overall_distribution_quality(
        subjects: List[models.Subject],
        entries: List[models.TimetableEntry],
        groups: List[models.StudentGroup],
        timeslots: List[models.TimeSlot],
    ) -> Dict[str, Any]:
        """
        Calculate overall subject distribution quality metrics.
        
        Returns:
            Dictionary with comprehensive quality metrics
        """
        metrics = SubjectDistributor.analyze_all_subjects(
            subjects, entries, groups, timeslots
        )
        
        if not metrics:
            return {
                'average_distribution_score': 0.0,
                'average_coherence_score': 0.0,
                'average_quality_score': 0.0,
                'poorly_distributed_count': 0,
                'well_distributed_count': 0,
            }
        
        distribution_scores = [m.distribution_score for m in metrics]
        coherence_scores = [m.coherence_score for m in metrics]
        quality_scores = [m.quality_score for m in metrics]
        
        avg_distribution = sum(distribution_scores) / len(distribution_scores)
        avg_coherence = sum(coherence_scores) / len(coherence_scores)
        avg_quality = sum(quality_scores) / len(quality_scores)
        
        poorly_distributed = sum(1 for m in metrics if m.quality_score < 0.5)
        well_distributed = sum(1 for m in metrics if m.quality_score >= 0.8)
        
        return {
            'average_distribution_score': avg_distribution,
            'average_coherence_score': avg_coherence,
            'average_quality_score': avg_quality,
            'poorly_distributed_count': poorly_distributed,
            'well_distributed_count': well_distributed,
            'total_subject_group_pairs': len(metrics),
            'all_metrics': metrics,
        }

    @staticmethod
    def recommend_optimal_distribution_pattern(
        total_sessions: int,
        subject_type: models.SubjectTypeEnum,
    ) -> List[int]:
        """
        Recommend optimal distribution pattern for a subject.
        
        Args:
            total_sessions: Sessions per week required
            subject_type: THEORY or LAB
            
        Returns:
            List indicating sessions per day (e.g., [1, 1, 1, 1] = one per day)
        """
        # Get ideal pattern for session count
        ideal = SubjectDistributor.IDEAL_PATTERNS.get(
            total_sessions,
            [1] * min(total_sessions, SubjectDistributor.DAYS_IN_WEEK)
        )
        
        if subject_type == models.SubjectTypeEnum.LAB:
            # Labs can be more clustered (e.g., two on same day)
            if total_sessions == 2:
                return [2]  # Both sessions same day (ideal for lab practicals)
            elif total_sessions >= 3:
                return [2, 1] * (total_sessions // 2) + ([1] if total_sessions % 2 else [])
        
        # Theory: spread across different days
        return ideal[:total_sessions]


class SubjectSequencingManager:
    """Manage prerequisite and sequencing relationships between subjects"""

    @staticmethod
    def get_optimal_subject_order_for_day(
        subjects_to_schedule: List[models.Subject],
        periods_available: List[int],
        subject_type_hint: Optional[models.SubjectTypeEnum] = None,
    ) -> List[Tuple[models.Subject, int]]:
        """
        Determine optimal order to schedule subjects within a day.
        
        Heuristic: Theory first (morning), Labs later (afternoon)
        
        Returns:
            List of (subject, preferred_period) tuples
        """
        # Separate by type
        theory = [s for s in subjects_to_schedule if s.type == models.SubjectTypeEnum.THEORY]
        labs = [s for s in subjects_to_schedule if s.type == models.SubjectTypeEnum.LAB]
        
        scheduled = []
        
        # Assign theory to earlier periods
        for i, subject in enumerate(theory):
            period_idx = min(i, len(periods_available) - 1)
            scheduled.append((subject, periods_available[period_idx]))
        
        # Assign labs to later periods
        for i, subject in enumerate(labs):
            period_idx = min(len(theory) + i, len(periods_available) - 1)
            if period_idx < len(periods_available):
                scheduled.append((subject, periods_available[period_idx]))
        
        return scheduled
