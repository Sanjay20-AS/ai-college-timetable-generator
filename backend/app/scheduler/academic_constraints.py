"""
Academic Scheduling Constraints
Implements realistic timetable generation rules for engineering colleges

Rules:
1. Theory dominance (65-75% theory, 20-30% labs)
2. Daily balance (consistent load across weekdays)
3. Compact timetable (minimize gaps)
4. Subject distribution (avoid consecutive identical subjects)
5. Lab placement preferences (P3-4, P4-5, P5-6)
6. Institutional session limits (max 1 per day, prefer P5-6)
7. Room utilization (distribute across available rooms)
"""

from collections import defaultdict
from typing import Dict, List, Tuple, Any
from uuid import UUID
from ortools.sat.python import cp_model

from app import models


class AcademicSchedulingConstraints:
    """Applies academic scheduling constraints to CP-SAT model"""

    @staticmethod
    def apply_theory_dominance(
        model: cp_model.CpModel,
        penalty_vars: List[cp_model.IntVar],
        penalty_weights: List[int],
        penalty_names: List[str],
        groups: List[models.StudentGroup],
        session_specs: List[Dict[str, Any]],
        assignment_vars: Dict[Tuple, cp_model.IntVar],
        subject_by_id: Dict[UUID, models.Subject],
    ) -> None:
        """
        Enforce theory dominance: 65-75% theory, 20-30% labs, 5-10% institutional
        """
        # Count sessions by type for each group
        group_session_counts = defaultdict(lambda: {"theory": 0, "lab": 0, "institutional": 0})
        
        for spec_index, spec in enumerate(session_specs):
            subject = subject_by_id[spec["subject_id"]]
            group_id = spec["group_id"]
            
            if subject.type == models.SubjectTypeEnum.THEORY:
                group_session_counts[group_id]["theory"] += 1
            elif subject.type == models.SubjectTypeEnum.LAB:
                group_session_counts[group_id]["lab"] += 1
            elif subject.category == "INSTITUTIONAL":
                group_session_counts[group_id]["institutional"] += 1
        
        # Add penalties for sessions that deviate from ideal distribution
        for spec_index, spec in enumerate(session_specs):
            subject = subject_by_id[spec["subject_id"]]
            group_id = spec["group_id"]
            total = (group_session_counts[group_id]["theory"] + 
                    group_session_counts[group_id]["lab"] + 
                    group_session_counts[group_id]["institutional"])
            
            if total == 0:
                continue
            
            # Penalize sessions that don't match ideal distribution
            if subject.type == models.SubjectTypeEnum.THEORY:
                current_theory_pct = group_session_counts[group_id]["theory"] / total if total > 0 else 0
                if current_theory_pct > 0.75:  # Over-allocated to theory
                    for (idx, _, _, _), var in assignment_vars.items():
                        if idx == spec_index:
                            penalty_vars.append(var)
                            penalty_weights.append(1)  # Light penalty
                            penalty_names.append("theory_overalloc")
            
            elif subject.type == models.SubjectTypeEnum.LAB:
                current_lab_pct = group_session_counts[group_id]["lab"] / total if total > 0 else 0
                if current_lab_pct > 0.30:  # Over-allocated to labs
                    for (idx, _, _, _), var in assignment_vars.items():
                        if idx == spec_index:
                            penalty_vars.append(var)
                            penalty_weights.append(1)
                            penalty_names.append("lab_overalloc")
            
            elif subject.category == "INSTITUTIONAL":
                current_inst_pct = group_session_counts[group_id]["institutional"] / total if total > 0 else 0
                if current_inst_pct > 0.10:  # Over-allocated to institutional
                    for (idx, _, _, _), var in assignment_vars.items():
                        if idx == spec_index:
                            penalty_vars.append(var)
                            penalty_weights.append(2)  # Stronger penalty
                            penalty_names.append("institutional_overalloc")

    @staticmethod
    def apply_daily_balance(
        model: cp_model.CpModel,
        penalty_vars: List[cp_model.IntVar],
        penalty_weights: List[int],
        penalty_names: List[str],
        groups: List[models.StudentGroup],
        timeslots: List[models.TimeSlot],
        group_day_session_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]],
        session_specs: List[Dict[str, Any]],
    ) -> None:
        """
        Enforce daily balance: distribute sessions evenly across 5-6 days
        Avoid days that are too heavy or too light
        """
        # Removed as engine.py handles this correctly in "SOFT CONSTRAINT 7"
        pass

    @staticmethod
    def apply_subject_distribution(
        model: cp_model.CpModel,
        penalty_vars: List[cp_model.IntVar],
        penalty_weights: List[int],
        penalty_names: List[str],
        groups: List[models.StudentGroup],
        timeslots: List[models.TimeSlot],
        assignment_vars: Dict[Tuple, cp_model.IntVar],
        session_specs: List[Dict[str, Any]],
        subject_by_id: Dict[UUID, models.Subject],
        slot_by_id: Dict[UUID, models.TimeSlot],
    ) -> None:
        """
        Avoid consecutive identical subjects
        Prefer spreading same subject across different days
        """
        for group in groups:
            group_subjects = set(spec["subject_id"] for spec in session_specs if spec["group_id"] == group.id)
            for subject_id in group_subjects:
                for day in models.DayEnum:
                    day_slots = sorted([s for s in timeslots if s.day == day], key=lambda s: s.period_index)
                    for i in range(len(day_slots) - 1):
                        slot1 = day_slots[i]
                        slot2 = day_slots[i + 1]
                        
                        vars1 = [var for (idx, fid, rid, sid), var in assignment_vars.items() 
                                 if session_specs[idx]["group_id"] == group.id 
                                 and session_specs[idx]["subject_id"] == subject_id 
                                 and sid == slot1.id]
                        vars2 = [var for (idx, fid, rid, sid), var in assignment_vars.items() 
                                 if session_specs[idx]["group_id"] == group.id 
                                 and session_specs[idx]["subject_id"] == subject_id 
                                 and sid == slot2.id]
                        
                        if vars1 and vars2:
                            consecutive = model.NewBoolVar(f"cons_subj_{group.id}_{subject_id}_{day.value}_{slot1.period_index}")
                            s1 = sum(vars1)
                            s2 = sum(vars2)
                            model.Add(consecutive <= s1)
                            model.Add(consecutive <= s2)
                            model.Add(consecutive >= s1 + s2 - 1)
                            penalty_vars.append(consecutive)
                            penalty_weights.append(3)
                            penalty_names.append("consecutive_subject")

    @staticmethod
    def apply_institutional_session_limits(
        model: cp_model.CpModel,
        penalty_vars: List[cp_model.IntVar],
        penalty_weights: List[int],
        penalty_names: List[str],
        groups: List[models.StudentGroup],
        timeslots: List[models.TimeSlot],
        assignment_vars: Dict[Tuple, cp_model.IntVar],
        session_specs: List[Dict[str, Any]],
        subject_by_id: Dict[UUID, models.Subject],
        slot_by_id: Dict[UUID, models.TimeSlot],
    ) -> None:
        """
        Max 1 institutional session per day per group
        Prefer institutional sessions in Period 5-6
        """
        institutional_categories = ["SEMINAR", "LIBRARY", "MENTORING", "PLACEMENT", 
                                   "SPORTS", "VALUE_ADDED_COURSE", "PROJECT"]
        
        for group in groups:
            for day in models.DayEnum:
                institutional_vars_this_day = []
                
                for spec_index, spec in enumerate(session_specs):
                    if spec["group_id"] != group.id:
                        continue
                    
                    subject = subject_by_id[spec["subject_id"]]
                    if subject.category not in institutional_categories:
                        continue
                    
                    for (idx, _, _, slot_id), var in assignment_vars.items():
                        if idx != spec_index:
                            continue
                        
                        slot = slot_by_id[slot_id]
                        if slot.day != day:
                            continue
                        
                        institutional_vars_this_day.append(var)
                        
                        # Reward if in period 5-6
                        if slot.period_index in (5, 6):
                            penalty_vars.append(var)
                            penalty_weights.append(-2)  # Negative = reward
                            penalty_names.append("institutional_preferred_period")
                        else:
                            # Penalize if not in period 5-6
                            penalty_vars.append(var)
                            penalty_weights.append(1)
                            penalty_names.append("institutional_avoid_early_period")
                
                if institutional_vars_this_day:
                    actual_count = model.NewIntVar(0, len(institutional_vars_this_day), f"inst_count_{group.id}_{day.value}")
                    model.Add(actual_count == sum(institutional_vars_this_day))
                    
                    excess = model.NewIntVar(0, len(institutional_vars_this_day), f"inst_excess_{group.id}_{day.value}")
                    model.Add(excess >= actual_count - 1)
                    
                    penalty_vars.append(excess)
                    penalty_weights.append(8)
                    penalty_names.append("institutional_exceeds_daily_limit")

    @staticmethod
    def apply_lab_placement_preferences(
        model: cp_model.CpModel,
        penalty_vars: List[cp_model.IntVar],
        penalty_weights: List[int],
        penalty_names: List[str],
        assignment_vars: Dict[Tuple, cp_model.IntVar],
        session_specs: List[Dict[str, Any]],
        subject_by_id: Dict[UUID, models.Subject],
        slot_by_id: Dict[UUID, models.TimeSlot],
    ) -> None:
        """
        Prefer labs in Period 3-4, 4-5, 5-6
        Avoid labs in Period 1-2
        """
        for spec_index, spec in enumerate(session_specs):
            subject = subject_by_id[spec["subject_id"]]
            
            if subject.type != models.SubjectTypeEnum.LAB:
                continue
            
            for (idx, _, _, slot_id), var in assignment_vars.items():
                if idx != spec_index:
                    continue
                
                slot = slot_by_id[slot_id]
                period = slot.period_index
                
                is_preferred = any(p in (period, period + 1) for p in range(3, 7))
                
                if is_preferred and period in (3, 4, 5):
                    penalty_vars.append(var)
                    penalty_weights.append(-1)
                    penalty_names.append("lab_preferred_period_reward")
                elif period <= 2:
                    penalty_vars.append(var)
                    penalty_weights.append(2)
                    penalty_names.append("lab_avoid_early_period")

    @staticmethod
    def apply_room_utilization_distribution(
        model: cp_model.CpModel,
        penalty_vars: List[cp_model.IntVar],
        penalty_weights: List[int],
        penalty_names: List[str],
        rooms: List[models.Room],
        timeslots: List[models.TimeSlot],
        assignment_vars: Dict[Tuple, cp_model.IntVar],
    ) -> None:
        """
        Distribute room usage across available rooms
        Avoid always using the same room (e.g., Seminar Hall)
        """
        seminar_vars = []
        for (_, _, room_id, _), var in assignment_vars.items():
            room = next((r for r in rooms if r.id == room_id), None)
            if room and "seminar hall" in room.name.lower():
                seminar_vars.append(var)
                
        if seminar_vars:
            # Prefer using seminar hall for <= 20% of sessions
            # But wait, we don't know total_sessions_assigned exactly ahead of time,
            # but it is exactly equal to the number of session_specs (since AddExactlyOne is used for each session).
            total_sessions = len(set(k[0] for k in assignment_vars.keys()))
            max_seminar = int(0.20 * max(1, total_sessions))
            actual_seminar = model.NewIntVar(0, len(seminar_vars), "actual_seminar")
            model.Add(actual_seminar == sum(seminar_vars))
            excess = model.NewIntVar(0, len(seminar_vars), "excess_seminar")
            model.Add(excess >= actual_seminar - max_seminar)
            penalty_vars.append(excess)
            penalty_weights.append(3)
            penalty_names.append("room_overconcentration")
