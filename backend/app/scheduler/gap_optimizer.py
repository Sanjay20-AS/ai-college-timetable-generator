"""
Gap Optimizer for Compact Timetable Generation

This module implements comprehensive gap detection and minimization strategies
to ensure compact, efficient student and faculty schedules with minimal free periods
between classes.

Gap Types:
1. Student Gaps: Free periods between classes for a student group on a day
2. Faculty Gaps: Free periods between classes for a faculty member on a day  
3. Day Gaps: Complete free days when courses could be scheduled
4. Period Gaps: Periods that could be clustered but are fragmented

Optimization Strategy:
- Penalize individual gaps proportionally to their impact on schedule efficiency
- Strongly encourage clustering of sessions within school hours
- Respect lunch break (P4) as a natural separator
- Account for faculty/student mobility between different locations
"""

from typing import Dict, List, Set, Tuple, Any, Optional
from uuid import UUID
from collections import defaultdict
from dataclasses import dataclass

from app import models


@dataclass
class GapInfo:
    """Information about a schedule gap"""
    entity_id: UUID                    # Faculty ID or Group ID
    entity_type: str                   # 'faculty' or 'group'
    day: models.DayEnum
    gap_start_period: int             # First free period after a class
    gap_end_period: int               # Last free period before next class
    gap_size: int                      # Number of consecutive free periods
    gap_penalty: int                   # Penalty score (higher = worse)
    impact: str                        # 'isolated_class', 'fragmented', 'minor'


class GapOptimizer:
    """Optimize schedules to minimize gaps and improve compactness"""

    # Gap size penalties (applied per gap)
    GAP_PENALTY_BASE = 5               # Base penalty for any gap
    GAP_PENALTY_PER_PERIOD = 3         # Additional penalty per period in gap
    ISOLATED_CLASS_PENALTY = 15        # Penalty for single class surrounded by free time
    SEVERE_FRAGMENTATION_PENALTY = 20  # Penalty for > 2 gaps per day

    @staticmethod
    def detect_gaps_for_entity(
        entity_id: UUID,
        entity_type: str,  # 'faculty' or 'group'
        timeslots: List[models.TimeSlot],
        entries: List[models.TimetableEntry],
    ) -> List[GapInfo]:
        """
        Detect all gaps in schedule for a faculty or student group.
        
        Args:
            entity_id: Faculty ID or StudentGroup ID
            entity_type: 'faculty' or 'group'
            timeslots: All available timeslots
            entries: All timetable entries
            
        Returns:
            List of GapInfo objects describing each gap
        """
        gaps = []
        
        # Filter entries for this entity
        if entity_type == 'faculty':
            entity_entries = [e for e in entries if e.faculty_id == entity_id]
        else:  # group
            entity_entries = [e for e in entries if e.student_group_id == entity_id]
        
        if not entity_entries:
            return gaps
        
        # Group timeslots by day
        slots_by_day: Dict[models.DayEnum, List[models.TimeSlot]] = defaultdict(list)
        for slot in timeslots:
            slots_by_day[slot.day].append(slot)
        
        # Sort slots by period index for each day
        for day in slots_by_day:
            slots_by_day[day].sort(key=lambda s: s.period_index)
        
        # Analyze each day
        for day, day_slots in slots_by_day.items():
            # Get occupied slots for this entity on this day
            occupied_periods = set()
            for entry in entity_entries:
                for slot in day_slots:
                    if entry.slot_id == slot.id:
                        occupied_periods.add(slot.period_index)
            
            if not occupied_periods:
                continue  # No classes on this day
            
            # Find gaps between occupied periods
            occupied_sorted = sorted(occupied_periods)
            min_period = occupied_sorted[0]
            max_period = occupied_sorted[-1]
            
            for period_idx in range(min_period, max_period + 1):
                if period_idx not in occupied_periods and period_idx != 4:  # Skip lunch
                    # Found a free period, extend it
                    gap_start = period_idx
                    gap_end = period_idx
                    
                    # Extend gap to include consecutive free periods
                    while (gap_end + 1) <= max_period and (gap_end + 1) not in occupied_periods and (gap_end + 1) != 4:
                        gap_end += 1
                    
                    # Only count if not already counted
                    if gap_start == period_idx:
                        gap_size = gap_end - gap_start + 1
                        gap_penalty = GapOptimizer._calculate_gap_penalty(
                            gap_size, occupied_sorted, gap_start
                        )
                        
                        # Determine impact type
                        impact = GapOptimizer._classify_gap_impact(
                            occupied_periods, gap_start, gap_size
                        )
                        
                        if gap_penalty > 0:
                            gaps.append(GapInfo(
                                entity_id=entity_id,
                                entity_type=entity_type,
                                day=day,
                                gap_start_period=gap_start,
                                gap_end_period=gap_end,
                                gap_size=gap_size,
                                gap_penalty=gap_penalty,
                                impact=impact,
                            ))
        
        return gaps

    @staticmethod
    def _calculate_gap_penalty(
        gap_size: int,
        all_occupied_periods: List[int],
        gap_start: int,
    ) -> int:
        """Calculate penalty for a specific gap"""
        penalty = GapOptimizer.GAP_PENALTY_BASE + (gap_size * GapOptimizer.GAP_PENALTY_PER_PERIOD)
        
        # Extra penalty for isolated classes
        periods_before = sum(1 for p in all_occupied_periods if p < gap_start)
        periods_after = sum(1 for p in all_occupied_periods if p > gap_start + gap_size)
        
        if periods_before == 1 or periods_after == 1:
            penalty += GapOptimizer.ISOLATED_CLASS_PENALTY
        
        return penalty

    @staticmethod
    def _classify_gap_impact(
        occupied_periods: Set[int],
        gap_start: int,
        gap_size: int,
    ) -> str:
        """Classify the type of impact this gap has"""
        periods_before = sum(1 for p in occupied_periods if p < gap_start)
        periods_after = sum(1 for p in occupied_periods if p > gap_start + gap_size)
        
        if periods_before == 1 and periods_after == 0:
            return 'isolated_class'
        elif periods_before > 1 and periods_after > 1:
            return 'fragmented'
        else:
            return 'minor'

    @staticmethod
    def calculate_total_gap_penalty(
        gaps: List[GapInfo],
    ) -> int:
        """Calculate total penalty from all gaps"""
        return sum(gap.gap_penalty for gap in gaps)

    @staticmethod
    def identify_highly_fragmented_schedules(
        timeslots: List[models.TimeSlot],
        entries: List[models.TimetableEntry],
        groups: List[models.StudentGroup],
        faculties: List[models.Faculty],
        fragmentation_threshold: int = 3,  # Max gaps before flagged as fragmented
    ) -> Dict[str, List[Tuple[UUID, int]]]:
        """
        Identify entities (faculty/groups) with highly fragmented schedules.
        
        Returns:
            Dictionary with 'faculty_fragmented' and 'group_fragmented' keys,
            each containing list of (entity_id, gap_count)
        """
        fragmented = {
            'faculty_fragmented': [],
            'group_fragmented': [],
        }
        
        # Check faculty
        for faculty in faculties:
            gaps = GapOptimizer.detect_gaps_for_entity(
                faculty.id, 'faculty', timeslots, entries
            )
            gap_count = len([g for g in gaps if g.gap_size > 0])
            if gap_count >= fragmentation_threshold:
                fragmented['faculty_fragmented'].append((faculty.id, gap_count))
        
        # Check student groups
        for group in groups:
            gaps = GapOptimizer.detect_gaps_for_entity(
                group.id, 'group', timeslots, entries
            )
            gap_count = len([g for g in gaps if g.gap_size > 0])
            if gap_count >= fragmentation_threshold:
                fragmented['group_fragmented'].append((group.id, gap_count))
        
        return fragmented

    @staticmethod
    def suggest_gap_reduction_moves(
        entity_id: UUID,
        entity_type: str,
        gaps: List[GapInfo],
        timeslots: List[models.TimeSlot],
        entries: List[models.TimetableEntry],
    ) -> List[Dict[str, Any]]:
        """
        Suggest specific moves to reduce gaps for an entity.
        
        Returns list of suggested changes with potential impact.
        """
        suggestions = []
        
        for gap in gaps:
            if gap.impact != 'fragmented':
                continue  # Only suggest moves for fragmented schedules
            
            # Suggestion: move classes to fill gaps
            suggestion = {
                'type': 'move_class',
                'day': gap.day.value,
                'gap_start_period': gap.gap_start_period,
                'gap_end_period': gap.gap_end_period,
                'potential_gap_reduction': gap.gap_size,
                'description': f"Move a class into {gap.day.value} P{gap.gap_start_period}-{gap.gap_end_period}",
            }
            suggestions.append(suggestion)
        
        return suggestions

    @staticmethod
    def calculate_schedule_fragmentation_score(
        timeslots: List[models.TimeSlot],
        entries: List[models.TimetableEntry],
        groups: List[models.StudentGroup],
        faculties: List[models.Faculty],
    ) -> float:
        """
        Calculate overall schedule fragmentation score (0.0 to 1.0).
        
        1.0 = Perfectly compact (no avoidable gaps)
        0.0 = Severely fragmented (many gaps)
        
        Returns:
            Fragmentation score
        """
        total_penalty = 0
        max_penalty = 0
        
        # Analyze student groups
        for group in groups:
            gaps = GapOptimizer.detect_gaps_for_entity(
                group.id, 'group', timeslots, entries
            )
            for gap in gaps:
                total_penalty += gap.gap_penalty
                # Estimate max penalty (5 gaps of size 2)
                max_penalty += 20  # 5 * 4
        
        # Analyze faculty
        for faculty in faculties:
            gaps = GapOptimizer.detect_gaps_for_entity(
                faculty.id, 'faculty', timeslots, entries
            )
            for gap in gaps:
                total_penalty += gap.gap_penalty
                max_penalty += 20
        
        if max_penalty == 0:
            return 1.0
        
        compactness = 1.0 - (total_penalty / max_penalty)
        return max(0.0, min(1.0, compactness))


class CompactSchedulePreferenceManager:
    """Manages preferences for compact, cluster-based scheduling"""

    # Preferred period clusters for efficient scheduling
    MORNING_CLUSTER = [1, 2, 3]           # P1-P3 (9-12)
    AFTERNOON_CLUSTER = [5, 6]            # P5-P6 (1-3 PM)
    EVENING_CLUSTER = [7]                 # P7 (3-4 PM)
    FULL_DAY_CLUSTERS = [
        [1, 2, 3],                        # Morning block
        [5, 6],                            # Afternoon block
    ]

    @staticmethod
    def cluster_score(
        periods: List[int],
        cluster_definition: List[int],
    ) -> int:
        """
        Score how well periods fit into a cluster.
        
        Returns:
            0 = perfect fit, higher = worse fit
        """
        if not periods:
            return 0
        
        periods_in_cluster = sum(1 for p in periods if p in cluster_definition)
        periods_outside_cluster = len(periods) - periods_in_cluster
        
        return periods_outside_cluster * 2  # Penalty per period outside cluster

    @staticmethod
    def prefer_clustered_scheduling(
        group_schedule: Dict[models.DayEnum, List[int]],  # day -> periods
    ) -> int:
        """
        Score schedule based on clustering preference.
        
        Lower score = better clustering.
        
        Args:
            group_schedule: Schedule with occupied periods per day
            
        Returns:
            Clustering penalty score
        """
        total_penalty = 0
        
        for day, periods in group_schedule.items():
            if not periods:
                continue
            
            periods_sorted = sorted(periods)
            
            # Check if periods form natural clusters
            gaps_in_periods = []
            for i in range(len(periods_sorted) - 1):
                gap = periods_sorted[i + 1] - periods_sorted[i]
                if gap > 1 and periods_sorted[i] != 4:  # Skip lunch gap
                    gaps_in_periods.append(gap)
            
            # Penalize if periods don't cluster
            num_clusters = len(gaps_in_periods) + 1
            if num_clusters > 2:
                # More than 2 clusters = fragmented
                total_penalty += (num_clusters - 2) * 5
            
            # Check if clusters align with ideal periods
            first_period = periods_sorted[0]
            last_period = periods_sorted[-1]
            
            if first_period <= 3 and last_period >= 5:
                # Spans morning and afternoon - may be fragmented
                if len(gaps_in_periods) > 0:
                    total_penalty += 3
        
        return total_penalty

    @staticmethod
    def suggest_cluster_improvement(
        current_periods: List[int],
        available_clusters: List[List[int]],
    ) -> Optional[List[int]]:
        """
        Suggest how to rearrange periods to better fit clusters.
        
        Returns:
            Suggested period list, or None if current is optimal
        """
        current_score = CompactSchedulePreferenceManager.cluster_score(
            current_periods, []
        )
        
        best_cluster = None
        best_score = current_score
        
        for cluster in available_clusters:
            score = CompactSchedulePreferenceManager.cluster_score(
                current_periods, cluster
            )
            if score < best_score:
                best_score = score
                best_cluster = cluster
        
        if best_cluster is None:
            return None
        
        # Return periods reorganized to fit in cluster
        periods_in_cluster = [p for p in current_periods if p in best_cluster]
        periods_outside = [p for p in current_periods if p not in best_cluster]
        
        return periods_in_cluster + periods_outside
