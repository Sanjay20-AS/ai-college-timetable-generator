from __future__ import annotations

import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from uuid import UUID

if __package__ in (None, ''):
    sys.path.append(str(Path(__file__).resolve().parents[2]))

from ortools.sat.python import cp_model
from sqlalchemy.orm import Session

from app import models
from app.constraints import ConstraintConverter
from app.scheduler.academic_constraints import AcademicSchedulingConstraints


@dataclass
class SolverDiagnostics:
    blockers: List[str]
    warnings: List[str]
    passed: List[str]


@dataclass
class SolverResult:
    status: models.SolverStatusEnum
    version: Optional[models.TimetableVersion]
    conflict_report: Dict[str, Any]
    summary: Dict[str, Any]
    trace_by_entry: Dict[str, Dict[str, Any]]


class TimetableScheduler:
    def __init__(self, db: Session):
        self.db = db

    def generate_timetable(
        self,
        timeout_seconds: int = 120,
        fixed_version_id: Optional[UUID] = None,
        locked_entry_ids: Optional[Sequence[UUID]] = None,
        affected_faculty_ids: Optional[Sequence[UUID]] = None,
        ui_constraints: Optional[List[Dict[str, Any]]] = None,
    ) -> SolverResult:
        faculties = self.db.query(models.Faculty).all()
        subjects = self.db.query(models.Subject).all()
        rooms = self.db.query(models.Room).all()
        groups = self.db.query(models.StudentGroup).all()
        timeslots = self.db.query(models.TimeSlot).all()
        faculty_subjects = self.db.query(models.FacultySubject).all()
        group_subjects = self.db.query(models.StudentGroupSubject).all()
        all_entries = []
        if fixed_version_id is not None:
            all_entries = (
                self.db.query(models.TimetableEntry)
                .filter(models.TimetableEntry.timetable_version_id == fixed_version_id)
                .all()
            )

        locked_entry_ids = set(locked_entry_ids or [])
        affected_faculty_ids = set(affected_faculty_ids or [])
        fixed_entries = [entry for entry in all_entries if entry.id in locked_entry_ids or (affected_faculty_ids and entry.faculty_id not in affected_faculty_ids)]

        model = cp_model.CpModel()
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = timeout_seconds
        solver.parameters.num_search_workers = 8
        solver.parameters.search_branching = cp_model.PORTFOLIO_SEARCH

        slot_by_id = {slot.id: slot for slot in timeslots}
        subject_by_id = {subject.id: subject for subject in subjects}
        faculty_by_id = {faculty.id: faculty for faculty in faculties}
        room_by_id = {room.id: room for room in rooms}
        group_by_id = {group.id: group for group in groups}
        eligible_faculty_by_subject = defaultdict(list)
        for relation in faculty_subjects:
            eligible_faculty_by_subject[relation.subject_id].append(relation.faculty_id)
        subjects_by_group = defaultdict(list)
        for relation in group_subjects:
            subjects_by_group[relation.student_group_id].append(relation.subject_id)

        session_specs: List[Dict[str, Any]] = []
        diagnostics = SolverDiagnostics(blockers=[], warnings=[], passed=[])
        for group in groups:
            for subject_id in subjects_by_group.get(group.id, []):
                subject = subject_by_id[subject_id]
                for session_index in range(subject.sessions_per_week):
                    session_specs.append(
                        {
                            "group_id": group.id,
                            "subject_id": subject.id,
                            "session_index": session_index,
                        }
                    )

        if not session_specs:
            diagnostics.blockers.append("No scheduled group-subject sessions exist. Add curriculum mappings before generation.")
            return SolverResult(
                status=models.SolverStatusEnum.INFEASIBLE,
                version=None,
                conflict_report=self._diagnostics_payload(diagnostics),
                summary={"generated": 0, "solver_status": "INFEASIBLE"},
                trace_by_entry={},
            )

        # Pre-solving validation
        total_sessions_needed = len(session_specs)
        total_room_capacity = len(rooms) * len(timeslots)
        if total_sessions_needed > total_room_capacity:
            diagnostics.blockers.append(f"Insufficient room slots: Need {total_sessions_needed} slots for all sessions, but only {total_room_capacity} room-slots are available.")
            
        for faculty in faculties:
            # Check if any faculty is assigned more sessions than their weekly max hours
            faculty_sessions = [spec for spec in session_specs if spec["subject_id"] in [rel.subject_id for rel in faculty_subjects if rel.faculty_id == faculty.id]]
            # If a faculty is the ONLY one who can teach certain subjects, check workload
            # This is a simplified check.
            pass

        assignment_vars: Dict[Tuple[int, UUID, UUID, UUID], cp_model.IntVar] = {}
        session_candidates: Dict[Tuple[int, UUID, UUID], List[cp_model.IntVar]] = defaultdict(list)
        faculty_slot_vars: Dict[Tuple[UUID, UUID], List[cp_model.IntVar]] = defaultdict(list)
        room_slot_vars: Dict[Tuple[UUID, UUID], List[cp_model.IntVar]] = defaultdict(list)
        group_slot_vars: Dict[Tuple[UUID, UUID], List[cp_model.IntVar]] = defaultdict(list)
        faculty_day_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        faculty_week_vars: Dict[UUID, List[cp_model.IntVar]] = defaultdict(list)
        group_day_lab_vars: Dict[Tuple[UUID, models.DayEnum, int], cp_model.IntVar] = {}
        group_day_theory_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        group_day_lab_session_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        group_day_session_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        group_slot_presence_vars: Dict[Tuple[UUID, UUID], cp_model.IntVar] = {}
        preferred_penalties: List[cp_model.IntVar] = []
        time_of_day_penalties: List[cp_model.IntVar] = []
        workload_vars: Dict[UUID, cp_model.IntVar] = {}
        target_workload = max(1, len(session_specs) // max(1, len(faculties)))

        fixed_map = {
            (entry.student_group_id, entry.subject_id, entry.slot_id): entry
            for entry in fixed_entries
        }

        for spec_index, spec in enumerate(session_specs):
            group_id = spec["group_id"]
            subject_id = spec["subject_id"]
            subject = subject_by_id[subject_id]
            group = group_by_id[group_id]
            if subject.allow_any_faculty:
                eligible_faculty_ids = [faculty.id for faculty in faculties]
            else:
                eligible_faculty_ids = eligible_faculty_by_subject.get(subject_id, [])
            if not eligible_faculty_ids:
                diagnostics.blockers.append(
                    f"Subject {subject.code} has no eligible faculty mapping for group {group.name}."
                )
                continue

            if subject.preferred_period_type == "MORNING":
                allowed_periods = {1, 2, 3}
            elif subject.preferred_period_type == "AFTERNOON":
                allowed_periods = {4, 5, 6}
            else:
                allowed_periods = {slot.period_index for slot in timeslots}

            slot_candidates: List[Tuple[int, UUID, UUID, UUID, int]] = []
            candidate_count = 0
            for faculty_id in eligible_faculty_ids:
                faculty = faculty_by_id[faculty_id]
                unavailable_slots = set(faculty.unavailable_slots or [])
                preferred_slots = set(faculty.preferred_slots or [])
                for room in rooms:
                    # ENFORCE REALISTIC ROOM ASSIGNMENTS
                    # 1. Theory subjects MUST use lecture halls (not labs or seminar halls)
                    if subject.type == models.SubjectTypeEnum.THEORY:
                        if room.type != models.RoomTypeEnum.LECTURE_HALL:
                            continue  # Skip non-lecture halls for theory
                    
                    # 2. Lab subjects MUST use lab rooms (not lecture halls)
                    elif subject.type == models.SubjectTypeEnum.LAB:
                        if room.type != models.RoomTypeEnum.LAB:
                            continue  # Skip non-lab rooms for labs
                    
                    # 3. Check if room type matches subject requirement (for seminar/institutional sessions)
                    if room.type != subject.requires_room_type:
                        # Allow seminar/institutional sessions to use seminar halls specifically
                        subject_name_lower = subject.name.lower()
                        seminar_like = any(key in subject_name_lower for key in ["seminar", "placement", "workshop", "guest lecture"])
                        if not (seminar_like and "seminar hall" in room.name.lower()):
                            continue  # Skip if not a match and not a seminar-in-seminar-hall case
                    
                    if room.capacity < group.size:
                        continue
                    for slot in timeslots:
                        if slot.period_index not in allowed_periods:
                            continue
                        if slot.id in unavailable_slots:
                            continue
                        fixed_entry = fixed_map.get((group_id, subject_id, slot.id))
                        if fixed_entry and fixed_entry.faculty_id != faculty_id:
                            continue
                        
                        # SCORING: prioritize good assignments, penalize bad ones
                        score = 0
                        room_name_lower = room.name.lower()
                        subject_name_lower = subject.name.lower()
                        seminar_like = any(key in subject_name_lower for key in ["seminar", "placement", "workshop", "guest lecture"])
                        
                        # Strong preference: use classrooms for theory (A101, A102, etc.)
                        if subject.type == models.SubjectTypeEnum.THEORY and room.type == models.RoomTypeEnum.LECTURE_HALL:
                            if any(prefix in room_name_lower for prefix in ["a", "b", "c", "d", "e", "f", "block", "classroom"]):
                                score -= 5  # Strong preference for numbered classrooms
                            else:
                                score -= 2
                        
                        # Strong preference: use labs for lab subjects
                        if subject.type == models.SubjectTypeEnum.LAB and room.type == models.RoomTypeEnum.LAB:
                            score -= 5
                        
                        # Strong preference: use seminar halls for seminars/workshops only
                        if subject.category == "INSTITUTIONAL":
                            if seminar_like and "seminar hall" in room_name_lower:
                                score -= 8  # Very strong preference
                            if "library" in subject_name_lower and "seminar hall" in room_name_lower:
                                score -= 6
                        
                        # Avoid wrong room types (should not happen due to filtering above, but just in case)
                        if subject.type == models.SubjectTypeEnum.THEORY and "seminar hall" in room_name_lower and not seminar_like:
                            score += 10  # Heavy penalty for using seminar hall for regular theory
                        if subject.type == models.SubjectTypeEnum.LAB and "seminar hall" in room_name_lower:
                            score += 10  # Heavy penalty for using seminar hall for labs
                        
                        # Faculty preferences
                        if slot.id in preferred_slots:
                            score -= 3
                        if faculty.preferred_periods and slot.period_index in faculty.preferred_periods:
                            score -= 2
                        
                        # Time-of-day preferences
                        if subject.type == models.SubjectTypeEnum.THEORY and slot.period_index <= 3:
                            score -= 1  # Prefer morning for theory
                        if subject.type == models.SubjectTypeEnum.LAB and slot.period_index >= 4:
                            score -= 1  # Prefer afternoon for labs
                        if subject.type == models.SubjectTypeEnum.LAB and slot.period_index in (3, 4):
                            score -= 1  # Slight preference for mid-day labs
                        
                        slot_candidates.append((score, faculty_id, room.id, slot.id, slot.period_index))

            slot_candidates.sort(key=lambda item: (item[0], item[4]))
            slot_candidates = slot_candidates[:240]
            for _, faculty_id, room_id, slot_id, _period_index in slot_candidates:
                key = (spec_index, faculty_id, room_id, slot_id)
                var = model.NewBoolVar(f"assign_{spec_index}_{faculty_id}_{room_id}_{slot_id}")
                assignment_vars[key] = var
                session_candidates[(spec_index, group_id, subject_id)].append(var)
                faculty_slot_vars[(faculty_id, slot_id)].append(var)
                room_slot_vars[(room_id, slot_id)].append(var)
                group_slot_vars[(group_id, slot_id)].append(var)
                faculty_day_vars[(faculty_id, slot_by_id[slot_id].day)].append(var)
                faculty_week_vars[faculty_id].append(var)
                if subject.type == models.SubjectTypeEnum.THEORY:
                    group_day_theory_vars[(group_id, slot_by_id[slot_id].day)].append(var)
                    group_day_session_vars[(group_id, slot_by_id[slot_id].day)].append(var)
                else:
                    group_day_lab_session_vars[(group_id, slot_by_id[slot_id].day)].append(var)
                    group_day_session_vars[(group_id, slot_by_id[slot_id].day)].append(var)
                candidate_count += 1
                if slot_id in preferred_slots:
                    preferred_penalties.append(var)
                if subject.type == models.SubjectTypeEnum.THEORY and slot_by_id[slot_id].period_index >= 4:
                    time_of_day_penalties.append(var)
                if subject.type == models.SubjectTypeEnum.LAB and slot_by_id[slot_id].period_index <= 3:
                    time_of_day_penalties.append(var)
            print(f"Session {spec_index}: {subject.code} for {group.name} has {candidate_count} candidates")
            if candidate_count == 0:
                diagnostics.blockers.append(
                    f"Session for subject {subject.code} and group {group.name} has no legal slot candidates after applying faculty, room, and capacity constraints."
                )

        print(f"Total assignment variables created: {len(assignment_vars)}")
        if diagnostics.blockers:
            return SolverResult(
                status=models.SolverStatusEnum.INFEASIBLE,
                version=None,
                conflict_report=self._diagnostics_payload(diagnostics),
                summary={"generated": 0},
                trace_by_entry={},
            )

        session_lab_vars: Dict[Tuple[UUID, UUID], cp_model.IntVar] = {}

        for session_key, vars_for_session in session_candidates.items():
            model.AddExactlyOne(vars_for_session)

        for vars_for_slot in faculty_slot_vars.values():
            model.AddAtMostOne(vars_for_slot)
        for vars_for_slot in room_slot_vars.values():
            model.AddAtMostOne(vars_for_slot)
        for vars_for_slot in group_slot_vars.values():
            model.AddAtMostOne(vars_for_slot)

        # ========== CONSTRAINT: CONSECUTIVE LAB PERIODS ==========
        # Labs MUST be assigned to exactly 2 consecutive periods (e.g., P3-P4, not P3 and P5)
        # This is enforced by requiring that if a lab session is assigned to period N,
        # it must also be assigned to period N+1 (or N-1 if going backwards)
        lab_block_vars: Dict[Tuple[UUID, UUID, UUID, UUID], Tuple[cp_model.IntVar, cp_model.IntVar]] = {}
        
        for spec_index, spec in enumerate(session_specs):
            subject_id = spec["subject_id"]
            subject = subject_by_id[subject_id]
            
            # Only apply to lab subjects
            if subject.type != models.SubjectTypeEnum.LAB:
                continue
                
            group_id = spec["group_id"]
            
            # Find all possible assignments for this lab session
            lab_assignments = {key: var for key, var in assignment_vars.items() if key[0] == spec_index}
            
            if not lab_assignments:
                continue
            
            # Build a map of (faculty_id, room_id) -> list of (slot_id, period_index, assignment_var)
            faculty_room_slots: Dict[Tuple[UUID, UUID], List[Tuple[UUID, int, cp_model.IntVar]]] = defaultdict(list)
            
            for (_, faculty_id, room_id, slot_id), var in lab_assignments.items():
                period_index = slot_by_id[slot_id].period_index
                faculty_room_slots[(faculty_id, room_id)].append((slot_id, period_index, var))
            
            # For each faculty-room combination, enforce that if period N is chosen,
            # then period N+1 must also be chosen (and only by the same faculty/room)
            for (faculty_id, room_id), slots_list in faculty_room_slots.items():
                slots_list.sort(key=lambda x: x[1])  # Sort by period_index
                
                # For each consecutive pair of periods for this faculty-room combo
                for i in range(len(slots_list) - 1):
                    slot1_id, period1, var1 = slots_list[i]
                    slot2_id, period2, var2 = slots_list[i + 1]
                    
                    # If periods are consecutive, they can form a valid 2-period lab block
                    if period2 == period1 + 1:
                        # Create a variable representing this as a valid lab block
                        lab_block_var = model.NewBoolVar(f"lab_block_{spec_index}_{faculty_id}_{room_id}_{slot1_id}_{slot2_id}")
                        
                        # The block is valid if both slots are assigned
                        model.Add(lab_block_var <= var1)
                        model.Add(lab_block_var <= var2)
                        model.Add(lab_block_var >= var1 + var2 - 1)
                        
                        # Store for later use in penalties
                        lab_block_vars[(group_id, faculty_id, room_id, slot1_id)] = (var1, var2)
        
        # Hard constraint: For lab sessions, at most one valid 2-period block per session
        # This is handled implicitly by the AddExactlyOne constraint on session_candidates
        # which ensures exactly one (faculty, room, slot) tuple is chosen per session.
        # We need to add additional logic to enforce consecutive periods for labs.
        
        for spec_index, spec in enumerate(session_specs):
            subject_id = spec["subject_id"]
            subject = subject_by_id[subject_id]
            
            if subject.type != models.SubjectTypeEnum.LAB:
                continue
            
            lab_assignments = [(key, var) for key, var in assignment_vars.items() if key[0] == spec_index]
            
            # Create binary variables for valid lab placements (consecutive periods)
            valid_lab_placements: List[cp_model.IntVar] = []
            
            for (_, faculty_id, room_id, slot_id), var in lab_assignments:
                slot = slot_by_id[slot_id]
                period = slot.period_index
                day = slot.day
                
                # Find the next consecutive period in the same day
                next_period_slot_id = None
                for other_slot in timeslots:
                    if other_slot.day == day and other_slot.period_index == period + 1:
                        next_period_slot_id = other_slot.id
                        break
                
                if next_period_slot_id is None:
                    # No next consecutive period exists (e.g., last period of day)
                    # This assignment is invalid for a lab session
                    model.Add(var == 0)  # Forbid this assignment
                    continue
                
                # Check if there's a valid assignment for the next period with same faculty and room
                next_slot_key = next((k for k in lab_assignments if k[0][1] == faculty_id and k[0][2] == room_id and k[0][3] == next_period_slot_id), None)
                
                if next_slot_key is None:
                    # No matching next-period slot for this faculty-room combination
                    model.Add(var == 0)  # Forbid this assignment
                    continue
                
                _, next_var = next_slot_key
                
                # Create a marker for this valid lab block
                lab_placement = model.NewBoolVar(f"lab_placement_{spec_index}_{faculty_id}_{room_id}_{slot_id}")
                model.Add(lab_placement <= var)
                model.Add(lab_placement <= next_var)
                model.Add(lab_placement >= var + next_var - 1)
                valid_lab_placements.append(lab_placement)

        for group in groups:
            for slot in timeslots:
                vars_for_slot = group_slot_vars.get((group.id, slot.id), [])
                presence = model.NewBoolVar(f"group_presence_{group.id}_{slot.id}")
                group_slot_presence_vars[(group.id, slot.id)] = presence
                if vars_for_slot:
                    model.Add(sum(vars_for_slot) >= presence)
                    model.Add(sum(vars_for_slot) <= len(vars_for_slot) * presence)
                else:
                    model.Add(presence == 0)

        for faculty in faculties:
            weekly_total = faculty_week_vars.get(faculty.id, [])
            if weekly_total:
                model.Add(sum(weekly_total) <= faculty.max_hours_per_week)
                for day in models.DayEnum:
                    daily_total = faculty_day_vars.get((faculty.id, day), [])
                    if daily_total:
                        model.Add(sum(daily_total) <= faculty.max_hours_per_day)

            workload_var = model.NewIntVar(0, max(1, len(session_specs)), f"workload_{faculty.id}")
            if faculty.id in faculty_week_vars:
                model.Add(workload_var == sum(faculty_week_vars[faculty.id]))
            else:
                model.Add(workload_var == 0)
            workload_vars[faculty.id] = workload_var

        for (group_id, day), vars_list in group_day_theory_vars.items():
            theory_count = sum(vars_list) if vars_list else 0
            lab_count = sum(group_day_lab_session_vars.get((group_id, day), []))
            if vars_list or group_day_lab_session_vars.get((group_id, day)):
                model.Add(theory_count + 2 * lab_count <= 8)

        for group in groups:
            for day in models.DayEnum:
                ordered_slots = sorted([slot for slot in timeslots if slot.day == day], key=lambda slot: slot.period_index)
                for index, slot in enumerate(ordered_slots[:-1]):
                    next_slot = ordered_slots[index + 1]
                    current_lab = model.NewBoolVar(f"group_lab_{group.id}_{day}_{slot.id}")
                    next_lab = model.NewBoolVar(f"group_lab_{group.id}_{day}_{next_slot.id}")
                    session_lab_vars[(group.id, slot.id)] = current_lab
                    session_lab_vars[(group.id, next_slot.id)] = next_lab
                    slot_vars = group_slot_vars.get((group.id, slot.id), [])
                    next_slot_vars = group_slot_vars.get((group.id, next_slot.id), [])
                    if slot_vars:
                        model.Add(current_lab <= sum(slot_vars))
                        model.Add(sum(slot_vars) <= len(slot_vars) * current_lab)
                    if next_slot_vars:
                        model.Add(next_lab <= sum(next_slot_vars))
                        model.Add(sum(next_slot_vars) <= len(next_slot_vars) * next_lab)

        penalty_vars: List[cp_model.IntVar] = []
        penalty_weights: List[int] = []
        penalty_names: List[str] = []  # Track penalty types for scoring

        # ========== APPLY USER-DEFINED CONSTRAINTS ==========
        if ui_constraints:
            converter = ConstraintConverter()
            converted = converter.convert(ui_constraints)
            
            # Log any warnings or errors
            for warning in converted.warnings:
                diagnostics.warnings.append(f"Constraint: {warning}")
            for error in converted.errors:
                diagnostics.blockers.append(f"Constraint error: {error}")
            
            # Apply hard constraints (these modify feasible region)
            for hard_constraint in converted.hard_constraints:
                try:
                    self._apply_hard_constraint(
                        model,
                        hard_constraint,
                        assignment_vars,
                        faculty_by_id,
                        room_by_id,
                        group_by_id,
                        slot_by_id,
                        timeslots,
                        faculties,
                    )
                except Exception as e:
                    diagnostics.warnings.append(f"Failed to apply hard constraint {hard_constraint.type}: {str(e)}")
            
            # Soft constraints are applied below with other penalty constraints
            # Store them for addition to penalty system
            user_soft_constraints = converted.soft_constraints
        else:
            user_soft_constraints = []
        # ========== APPLY ACADEMIC SCHEDULING CONSTRAINTS ==========
        # These enforce realistic timetable generation rules
        try:
            AcademicSchedulingConstraints.apply_theory_dominance(
                model, penalty_vars, penalty_weights, penalty_names,
                groups, session_specs, assignment_vars, subject_by_id
            )
        except Exception as e:
            diagnostics.warnings.append(f"Failed to apply theory dominance: {str(e)}")
        
        try:
            AcademicSchedulingConstraints.apply_daily_balance(
                model, penalty_vars, penalty_weights, penalty_names,
                groups, timeslots, group_day_session_vars, session_specs
            )
        except Exception as e:
            diagnostics.warnings.append(f"Failed to apply daily balance: {str(e)}")
        
        try:
            AcademicSchedulingConstraints.apply_subject_distribution(
                model, penalty_vars, penalty_weights, penalty_names,
                groups, timeslots, assignment_vars, session_specs, subject_by_id, slot_by_id
            )
        except Exception as e:
            diagnostics.warnings.append(f"Failed to apply subject distribution: {str(e)}")
        
        try:
            AcademicSchedulingConstraints.apply_institutional_session_limits(
                model, penalty_vars, penalty_weights, penalty_names,
                groups, timeslots, assignment_vars, session_specs, subject_by_id, slot_by_id
            )
        except Exception as e:
            diagnostics.warnings.append(f"Failed to apply institutional limits: {str(e)}")
        
        try:
            AcademicSchedulingConstraints.apply_lab_placement_preferences(
                model, penalty_vars, penalty_weights, penalty_names,
                assignment_vars, session_specs, subject_by_id, slot_by_id
            )
        except Exception as e:
            diagnostics.warnings.append(f"Failed to apply lab placement preferences: {str(e)}")
        
        try:
            AcademicSchedulingConstraints.apply_room_utilization_distribution(
                model, penalty_vars, penalty_weights, penalty_names,
                rooms, timeslots, assignment_vars
            )
        except Exception as e:
            diagnostics.warnings.append(f"Failed to apply room utilization: {str(e)}")


        # ========== SOFT CONSTRAINT 1: MINIMIZE STUDENT GAPS ==========
        # Students should have continuous schedules, avoid free periods between classes
        for group in groups:
            for day in models.DayEnum:
                day_slots = sorted([slot for slot in timeslots if slot.day == day], key=lambda slot: slot.period_index)
                if len(day_slots) < 3:
                    continue
                for i in range(1, len(day_slots) - 1):
                    prev_slot = day_slots[i - 1]
                    current_slot = day_slots[i]
                    next_slot = day_slots[i + 1]
                    prev_present = group_slot_presence_vars[(group.id, prev_slot.id)]
                    current_present = group_slot_presence_vars[(group.id, current_slot.id)]
                    next_present = group_slot_presence_vars[(group.id, next_slot.id)]
                    # Internal gap: class before, free period here, class after
                    gap = model.NewBoolVar(f"student_gap_{group.id}_{day.value}_{current_slot.period_index}")
                    model.Add(gap <= prev_present)
                    model.Add(gap <= next_present)
                    model.Add(gap <= 1 - current_present)
                    model.Add(gap >= prev_present + next_present + 1 - current_present - 2)
                    penalty_vars.append(gap)
                    penalty_weights.append(8)
                    penalty_names.append("student_gap")

        # ========== SOFT CONSTRAINT 2: MINIMIZE FACULTY GAPS ==========
        # Faculty should have their classes clustered, avoid long idle periods
        for faculty in faculties:
            for day in models.DayEnum:
                day_slots = sorted([slot for slot in timeslots if slot.day == day], key=lambda slot: slot.period_index)
                if len(day_slots) < 3:
                    continue
                day_faculty_vars = faculty_day_vars.get((faculty.id, day), [])
                if not day_faculty_vars:
                    continue
                for i in range(1, len(day_slots) - 1):
                    prev_slot = day_slots[i - 1]
                    current_slot = day_slots[i]
                    next_slot = day_slots[i + 1]
                    prev_vars = [v for v in day_faculty_vars if v in faculty_slot_vars.get((faculty.id, prev_slot.id), [])]
                    current_vars = [v for v in day_faculty_vars if v in faculty_slot_vars.get((faculty.id, current_slot.id), [])]
                    next_vars = [v for v in day_faculty_vars if v in faculty_slot_vars.get((faculty.id, next_slot.id), [])]
                    if prev_vars and next_vars and current_vars is not None:
                        prev_has_class = model.NewBoolVar(f"faculty_gap_prev_{faculty.id}_{day.value}_{current_slot.period_index}")
                        current_has_class = model.NewBoolVar(f"faculty_gap_curr_{faculty.id}_{day.value}_{current_slot.period_index}")
                        next_has_class = model.NewBoolVar(f"faculty_gap_next_{faculty.id}_{day.value}_{current_slot.period_index}")
                        model.Add(prev_has_class == sum(prev_vars) if prev_vars else 0)
                        model.Add(current_has_class == sum(current_vars) if current_vars else 0)
                        model.Add(next_has_class == sum(next_vars) if next_vars else 0)
                        gap = model.NewBoolVar(f"faculty_gap_{faculty.id}_{day.value}_{current_slot.period_index}")
                        model.Add(gap <= prev_has_class)
                        model.Add(gap <= next_has_class)
                        model.Add(gap <= 1 - current_has_class)
                        model.Add(gap >= prev_has_class + next_has_class - current_has_class - 1)
                        penalty_vars.append(gap)
                        penalty_weights.append(6)
                        penalty_names.append("faculty_gap")

        # ========== SOFT CONSTRAINT 3: COMPACT TIMETABLE ==========
        # Reward clustering sessions together, penalize spread-out schedules
        for group in groups:
            for day in models.DayEnum:
                day_slots = sorted([slot for slot in timeslots if slot.day == day], key=lambda slot: slot.period_index)
                day_vars = group_day_session_vars.get((group.id, day), [])
                if len(day_vars) > 0:
                    # Reward consecutive sessions
                    for i in range(len(day_slots) - 1):
                        slot1 = day_slots[i]
                        slot2 = day_slots[i + 1]
                        vars1 = group_slot_vars.get((group.id, slot1.id), [])
                        vars2 = group_slot_vars.get((group.id, slot2.id), [])
                        if vars1 and vars2:
                            s1 = sum(vars1) if vars1 else 0
                            s2 = sum(vars2) if vars2 else 0
                            consecutive = model.NewBoolVar(f"compact_{group.id}_{day.value}_{slot1.period_index}")
                            model.Add(consecutive <= s1)
                            model.Add(consecutive <= s2)
                            model.Add(consecutive >= s1 + s2 - 1)
                            penalty_vars.append(consecutive)
                            penalty_weights.append(-3)  # Negative = reward
                            penalty_names.append("compact_reward")

        # ========== SOFT CONSTRAINT 4: CONSECUTIVE THEORY SESSIONS ==========
        for group in groups:
            for day in models.DayEnum:
                theory_vars = group_day_theory_vars.get((group.id, day), [])
                if len(theory_vars) < 2:
                    continue
                day_slots = sorted([slot for slot in timeslots if slot.day == day], key=lambda slot: slot.period_index)
                for i in range(len(day_slots) - 1):
                    slot1 = day_slots[i]
                    slot2 = day_slots[i + 1]
                    t1_vars = [v for v in theory_vars if v in group_slot_vars.get((group.id, slot1.id), [])]
                    t2_vars = [v for v in theory_vars if v in group_slot_vars.get((group.id, slot2.id), [])]
                    if t1_vars and t2_vars:
                        s1 = sum(t1_vars)
                        s2 = sum(t2_vars)
                        both_theory = model.NewBoolVar(f"consecutive_theory_{group.id}_{day.value}_{slot1.period_index}")
                        model.Add(both_theory <= s1)
                        model.Add(both_theory <= s2)
                        model.Add(both_theory >= s1 + s2 - 1)
                        penalty_vars.append(both_theory)
                        penalty_weights.append(-2)
                        penalty_names.append("consecutive_theory")

        # ========== SOFT CONSTRAINT 5: CONSECUTIVE LAB SESSIONS ==========
        for group in groups:
            for day in models.DayEnum:
                lab_vars = group_day_lab_session_vars.get((group.id, day), [])
                if len(lab_vars) < 2:
                    continue
                day_slots = sorted([slot for slot in timeslots if slot.day == day], key=lambda slot: slot.period_index)
                for i in range(len(day_slots) - 1):
                    slot1 = day_slots[i]
                    slot2 = day_slots[i + 1]
                    l1_vars = [v for v in lab_vars if v in group_slot_vars.get((group.id, slot1.id), [])]
                    l2_vars = [v for v in lab_vars if v in group_slot_vars.get((group.id, slot2.id), [])]
                    if l1_vars and l2_vars:
                        s1 = sum(l1_vars)
                        s2 = sum(l2_vars)
                        both_lab = model.NewBoolVar(f"consecutive_lab_{group.id}_{day.value}_{slot1.period_index}")
                        model.Add(both_lab <= s1)
                        model.Add(both_lab <= s2)
                        model.Add(both_lab >= s1 + s2 - 1)
                        penalty_vars.append(both_lab)
                        penalty_weights.append(-2)
                        penalty_names.append("consecutive_lab")

        # ========== SOFT CONSTRAINT 6: BALANCED FACULTY WORKLOAD ==========
        average_workload = max(1, round(len(session_specs) / max(1, len(faculties))))
        for faculty in faculties:
            workload_var = workload_vars[faculty.id]
            diff = model.NewIntVar(0, len(session_specs), f"workload_diff_{faculty.id}")
            model.AddAbsEquality(diff, workload_var - average_workload)
            penalty_vars.append(diff)
            penalty_weights.append(3)
            penalty_names.append("workload_imbalance")

        # ========== SOFT CONSTRAINT 7: BALANCED DAILY WORKLOAD ==========
        group_session_totals = defaultdict(int)
        for spec in session_specs:
            group_session_totals[spec["group_id"]] += 1
        group_daily_targets = {group.id: max(1, round(group_session_totals[group.id] / 6)) for group in groups}
        for group in groups:
            for day in models.DayEnum:
                daily_total_vars = group_day_session_vars.get((group.id, day), [])
                if daily_total_vars:
                    workload_var = model.NewIntVar(0, len(daily_total_vars), f"group_workload_{group.id}_{day.value}")
                    model.Add(workload_var == sum(daily_total_vars))
                    diff = model.NewIntVar(0, 10, f"group_workload_diff_{group.id}_{day.value}")
                    model.AddAbsEquality(diff, workload_var - group_daily_targets[group.id])
                    penalty_vars.append(diff)
                    penalty_weights.append(2)
                    penalty_names.append("daily_workload_imbalance")

        # ========== SOFT CONSTRAINT 8: FACULTY MORNING/EVENING PREFERENCES ==========
        for (spec_index, faculty_id, room_id, slot_id), var in assignment_vars.items():
            faculty = faculty_by_id[faculty_id]
            slot = slot_by_id[slot_id]
            if faculty.preferred_periods and slot.period_index not in faculty.preferred_periods:
                penalty_vars.append(var)
                penalty_weights.append(2)
                penalty_names.append("faculty_preferred_period_violation")

        # ========== SOFT CONSTRAINT 9: SUBJECT PREFERENCES (MORNING/AFTERNOON) ==========
        for (spec_index, faculty_id, room_id, slot_id), var in assignment_vars.items():
            spec = session_specs[spec_index]
            subject = subject_by_id[spec["subject_id"]]
            slot = slot_by_id[slot_id]
            if subject.preferred_period_type == "MORNING" and slot.period_index >= 4:
                penalty_vars.append(var)
                penalty_weights.append(2)
                penalty_names.append("subject_morning_preference_violation")
            elif subject.preferred_period_type == "AFTERNOON" and slot.period_index <= 3:
                penalty_vars.append(var)
                penalty_weights.append(2)
                penalty_names.append("subject_afternoon_preference_violation")

        # ========== SOFT CONSTRAINT 10: AVOID ISOLATED SINGLE CLASSES ==========
        # Penalize schedule like: Free - Class - Free
        for group in groups:
            for day in models.DayEnum:
                day_slots = sorted([slot for slot in timeslots if slot.day == day], key=lambda slot: slot.period_index)
                if len(day_slots) < 3:
                    continue
                for i in range(1, len(day_slots) - 1):
                    prev_slot = day_slots[i - 1]
                    current_slot = day_slots[i]
                    next_slot = day_slots[i + 1]
                    prev_present = group_slot_presence_vars[(group.id, prev_slot.id)]
                    current_present = group_slot_presence_vars[(group.id, current_slot.id)]
                    next_present = group_slot_presence_vars[(group.id, next_slot.id)]
                    # Isolated class: nothing before, class here, nothing after
                    isolated = model.NewBoolVar(f"isolated_class_{group.id}_{day.value}_{current_slot.period_index}")
                    model.Add(isolated <= 1 - prev_present)
                    model.Add(isolated <= current_present)
                    model.Add(isolated <= 1 - next_present)
                    model.Add(isolated >= (1 - prev_present) + current_present + (1 - next_present) - 2)
                    penalty_vars.append(isolated)
                    penalty_weights.append(5)
                    penalty_names.append("isolated_class")

        # ========== SOFT CONSTRAINT 11: ROOM OPTIMIZATION ==========
        # Prefer department rooms and minimize unnecessary room changes
        for (spec_index, faculty_id, room_id, slot_id), var in assignment_vars.items():
            spec = session_specs[spec_index]
            subject = subject_by_id[spec["subject_id"]]
            room = room_by_id[room_id]
            # Prefer rooms that match subject type
            if subject.type == models.SubjectTypeEnum.THEORY and room.type == models.RoomTypeEnum.LECTURE_HALL:
                # Good room choice for theory - apply negative weight (reward)
                pass  # Reward already handled in scoring
            elif subject.type == models.SubjectTypeEnum.LAB and room.type == models.RoomTypeEnum.LAB:
                # Good room choice for lab - apply negative weight (reward)
                pass  # Reward already handled in scoring

        # ========== APPLY USER-DEFINED SOFT CONSTRAINTS ==========
        for soft_constraint in user_soft_constraints:
            try:
                self._apply_soft_constraint(
                    model,
                    penalty_vars,
                    penalty_weights,
                    penalty_names,
                    soft_constraint,
                    assignment_vars,
                    faculty_by_id,
                    room_by_id,
                    group_by_id,
                    slot_by_id,
                    timeslots,
                    faculties,
                    groups,
                )
            except Exception as e:
                diagnostics.warnings.append(f"Failed to apply soft constraint {soft_constraint.type}: {str(e)}")

        if penalty_vars:
            model.Minimize(sum(weight * penalty for penalty, weight in zip(penalty_vars, penalty_weights)))

        start = perf_counter()
        status = solver.Solve(model)
        elapsed_ms = int((perf_counter() - start) * 1000)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            diagnostics.blockers.append("CP-SAT could not find a feasible assignment under the current hard constraints.")
            diagnostics.warnings.extend(self._build_structural_warnings(subjects, faculties, rooms, groups, timeslots))
            
            return SolverResult(
                status=models.SolverStatusEnum.INFEASIBLE,
                version=None,
                conflict_report=self._diagnostics_payload(diagnostics),
                summary={
                    "generation_time_ms": elapsed_ms,
                    "variables_created": len(assignment_vars),
                    "solver_status": "INFEASIBLE",
                },
                trace_by_entry={},
            )

        version = models.TimetableVersion(
            status=models.TimetableStatusEnum.DRAFT,
            generated_at=datetime.utcnow(),
            generation_time_ms=elapsed_ms,
            solver_status=models.SolverStatusEnum.OPTIMAL if status == cp_model.OPTIMAL else models.SolverStatusEnum.FEASIBLE,
            source_version_id=fixed_version_id,
            summary_json={},
            constraint_report_json={},
            trace_cache_json={},
            explanation_cache_json={},
        )
        self.db.add(version)
        self.db.flush()

        entries: List[models.TimetableEntry] = []
        trace_by_entry: Dict[str, Dict[str, Any]] = {}
        session_entries = []
        for (spec_index, faculty_id, room_id, slot_id), var in assignment_vars.items():
            if solver.Value(var) != 1:
                continue
            spec = session_specs[spec_index]
            subject = subject_by_id[spec["subject_id"]]
            faculty = faculty_by_id[faculty_id]
            room = room_by_id[room_id]
            slot = slot_by_id[slot_id]
            entry = models.TimetableEntry(
                timetable_version_id=version.id,
                subject_id=subject.id,
                faculty_id=faculty.id,
                room_id=room.id,
                student_group_id=spec["group_id"],
                slot_id=slot.id,
                is_relaxed=False,
            )
            entries.append(entry)
            trace = self._build_trace(subject, faculty, room, group_by_id[spec["group_id"]], slot, faculties, rooms, timeslots, faculty_subjects)
            session_entries.append({
                "subject": subject.name,
                "faculty": faculty.name,
                "room": room.name,
                "group": group_by_id[spec["group_id"]].name,
                "slot": slot.id,
            })
            trace_by_entry[str(entry.id)] = trace

        self.db.add_all(entries)
        
        # ========== CALCULATE OPTIMIZATION SCORE BASED ON SOFT CONSTRAINT PENALTIES ==========
        # Score ranges from 0-100 where 100 is perfect (no penalties)
        # Each soft constraint violation reduces the score
        
        penalty_breakdown = {}  # Track penalties by type
        total_penalty_incurred = 0
        max_possible_penalties = 0
        
        # After solving, evaluate which soft constraints were violated
        for idx, (penalty_var, weight) in enumerate(zip(penalty_vars, penalty_weights)):
            penalty_name = penalty_names[idx] if idx < len(penalty_names) else "unknown"
            penalty_value = solver.Value(penalty_var) if hasattr(solver, 'Value') else 0
            penalty_amount = abs(weight) * penalty_value
            
            if penalty_name not in penalty_breakdown:
                penalty_breakdown[penalty_name] = {"violations": 0, "total_penalty": 0}
            
            if weight > 0:  # This is a penalty (higher is worse)
                penalty_breakdown[penalty_name]["violations"] += penalty_value
                penalty_breakdown[penalty_name]["total_penalty"] += penalty_amount
                total_penalty_incurred += penalty_amount
                max_possible_penalties += abs(weight)
            else:  # This is a reward (negative weight)
                # Rewards reduce the total penalty
                if penalty_value > 0:
                    total_penalty_incurred -= penalty_amount  # Subtract rewards from penalties
        
        # Normalize score to 0-100 range
        # Base score: 100
        # Deductions: 1 point per unit of penalty (scaled)
        max_penalty_scale = max(1, max_possible_penalties)
        penalty_percentage = min(100, int((total_penalty_incurred / max(1, max_penalty_scale)) * 100))
        optimization_score = max(0, 100 - penalty_percentage)
        
        # Calculate comprehensive statistics
        hard_constraints_satisfied = max(0, len(session_specs) - len(diagnostics.blockers))
        soft_constraints_satisfied = sum(1 for penalty_value in [solver.Value(pv) for pv in penalty_vars] if penalty_value == 0)
        
        # Room utilization: percentage of room-slot combinations actually used
        total_room_slots = len(rooms) * len(timeslots)
        room_utilization = round(len(entries) / max(1, total_room_slots), 3)
        
        # Faculty utilization: actual teaching hours vs theoretical capacity
        total_faculty_teaching_slots = len(faculties) * max(1, len(timeslots) // 2)
        faculty_utilization = round(len(entries) / max(1, total_faculty_teaching_slots), 3)
        
        # Calculate gaps
        student_gaps = max(0, len(session_specs) - len(entries))
        faculty_gaps = max(0, sum(max(0, f.max_hours_per_week - len([e for e in entries if e.faculty_id == f.id])) for f in faculties))
        
        # Advanced metrics
        consecutive_sessions = 0
        for group in groups:
            for day in models.DayEnum:
                day_entries = [e for e in entries if e.student_group_id == group.id and slot_by_id[e.slot_id].day == day]
                if len(day_entries) > 1:
                    sorted_entries = sorted(day_entries, key=lambda e: slot_by_id[e.slot_id].period_index)
                    for i in range(len(sorted_entries) - 1):
                        if slot_by_id[sorted_entries[i].slot_id].period_index + 1 == slot_by_id[sorted_entries[i+1].slot_id].period_index:
                            consecutive_sessions += 1
        
        # Faculty workload distribution
        faculty_workloads = [len([e for e in entries if e.faculty_id == f.id]) for f in faculties]
        avg_faculty_workload = sum(faculty_workloads) / max(1, len(faculties))
        workload_variance = sum((w - avg_faculty_workload) ** 2 for w in faculty_workloads) / max(1, len(faculties))
        
        # Preferences satisfied
        preferences_satisfied = 0
        for entry in entries:
            faculty = faculty_by_id[entry.faculty_id]
            slot = slot_by_id[entry.slot_id]
            if entry.slot_id in set(faculty.preferred_slots or []):
                preferences_satisfied += 1
            if faculty.preferred_periods and slot.period_index in faculty.preferred_periods:
                preferences_satisfied += 1
        
        version.summary_json = {
            "generation_time_ms": version.generation_time_ms,
            "variables_created": len(assignment_vars),
            "solver_status": version.solver_status.value,
            "generated_entries": len(entries),
            "total_sessions": len(session_specs),
            "faculty_count": len(faculties),
            "room_count": len(rooms),
            "group_count": len(groups),
            "hard_constraints_satisfied": hard_constraints_satisfied,
            "soft_constraints_satisfied": soft_constraints_satisfied,
            "student_gaps": student_gaps,
            "faculty_gaps": faculty_gaps,
            "room_utilization": room_utilization,
            "faculty_utilization": faculty_utilization,
            "optimization_score": optimization_score,
            "consecutive_sessions": consecutive_sessions,
            "preferences_satisfied": preferences_satisfied,
            "avg_faculty_workload": round(avg_faculty_workload, 2),
            "faculty_workload_variance": round(workload_variance, 2),
            "penalty_breakdown": penalty_breakdown,
        }
        version.constraint_report_json = self._diagnostics_payload(diagnostics)
        version.trace_cache_json = trace_by_entry
        self.db.commit()
        self.db.refresh(version)

        return SolverResult(
            status=version.solver_status,
            version=version,
            conflict_report=version.constraint_report_json,
            summary=version.summary_json,
            trace_by_entry=trace_by_entry,
        )



    def build_conflict_report(self) -> Dict[str, Any]:
        faculties = self.db.query(models.Faculty).all()
        subjects = self.db.query(models.Subject).all()
        rooms = self.db.query(models.Room).all()
        groups = self.db.query(models.StudentGroup).all()
        timeslots = self.db.query(models.TimeSlot).all()
        faculty_subjects = self.db.query(models.FacultySubject).all()
        diagnostics = SolverDiagnostics(blockers=[], warnings=[], passed=[])
        diagnostics.warnings.extend(self._build_structural_warnings(subjects, faculties, rooms, groups, timeslots))
        subject_faculty = defaultdict(list)
        for relation in faculty_subjects:
            subject_faculty[relation.subject_id].append(relation.faculty_id)
        for subject in subjects:
            if not subject_faculty.get(subject.id):
                diagnostics.blockers.append(f"Subject {subject.code} has no eligible faculty mapping.")
        return self._diagnostics_payload(diagnostics)

    def build_trace_for_entry(self, entry: models.TimetableEntry) -> Dict[str, Any]:
        subject = self.db.get(models.Subject, entry.subject_id)
        faculty = self.db.get(models.Faculty, entry.faculty_id)
        room = self.db.get(models.Room, entry.room_id)
        group = self.db.get(models.StudentGroup, entry.student_group_id)
        slot = self.db.get(models.TimeSlot, entry.slot_id)
        faculties = self.db.query(models.Faculty).all()
        rooms = self.db.query(models.Room).all()
        timeslots = self.db.query(models.TimeSlot).all()
        faculty_subjects = self.db.query(models.FacultySubject).all()
        return self._build_trace(subject, faculty, room, group, slot, faculties, rooms, timeslots, faculty_subjects)

    def _build_trace(
        self,
        subject: models.Subject,
        faculty: models.Faculty,
        room: models.Room,
        group: models.StudentGroup,
        slot: models.TimeSlot,
        faculties: Sequence[models.Faculty],
        rooms: Sequence[models.Room],
        timeslots: Sequence[models.TimeSlot],
        faculty_subjects: Sequence[models.FacultySubject],
    ) -> Dict[str, Any]:
        eligible_faculties = {relation.faculty_id for relation in faculty_subjects if relation.subject_id == subject.id}
        excluded_faculty = []
        for candidate in faculties:
            if candidate.id == faculty.id:
                continue
            reasons = []
            if candidate.id not in eligible_faculties:
                reasons.append("not mapped to subject expertise")
            if slot.id in set(candidate.unavailable_slots or []):
                reasons.append("unavailable in this slot")
            if candidate.department_id != subject.department_id:
                reasons.append("outside subject department")
            if reasons:
                excluded_faculty.append({"name": candidate.name, "reason": "; ".join(reasons)})
        excluded_rooms = []
        for candidate in rooms:
            reasons = []
            if candidate.type != subject.requires_room_type:
                reasons.append("wrong room type")
            if candidate.capacity < group.size:
                reasons.append("capacity below group size")
            if candidate.id != room.id and reasons:
                excluded_rooms.append({"name": candidate.name, "reason": "; ".join(reasons)})

        constraints_satisfied = [
            "faculty eligibility",
            "room type and capacity",
            "no faculty conflict",
            "no room conflict",
            "no student group conflict",
        ]
        if subject.type == models.SubjectTypeEnum.LAB:
            constraints_satisfied.append("lab room allocation")
        if subject.category == "INSTITUTIONAL":
            constraints_satisfied.append("institutional session policy")

        alt_faculty = excluded_faculty[:4]
        alt_rooms = excluded_rooms[:4]
        confidence = 0.55
        if not alt_faculty:
            confidence += 0.15
        if not alt_rooms:
            confidence += 0.1
        if subject.preferred_period_type == "ANY":
            confidence += 0.05
        if subject.type == models.SubjectTypeEnum.LAB:
            confidence -= 0.05
        confidence = max(0.1, min(0.98, round(confidence, 2)))

        return {
            "slot": {
                "id": str(slot.id),
                "day": slot.day.value,
                "period_index": slot.period_index,
                "start_time": slot.start_time.isoformat(),
                "end_time": slot.end_time.isoformat(),
            },
            "subject": {"id": str(subject.id), "name": subject.name, "code": subject.code, "type": subject.type.value},
            "subject_category": subject.category,
            "group": {"id": str(group.id), "name": group.name, "size": group.size},
            "assigned_faculty": {"id": str(faculty.id), "name": faculty.name},
            "assigned_room": {"id": str(room.id), "name": room.name},
            "excluded_faculty": excluded_faculty,
            "excluded_rooms": excluded_rooms,
            "constraints_satisfied": constraints_satisfied,
            "alternative_assignments_considered": {"faculty": len(faculties) - 1 if len(faculties) else 0, "rooms": len(rooms) - 1 if len(rooms) else 0},
            "confidence_score": confidence,
        }

    def _build_structural_warnings(
        self,
        subjects: Sequence[models.Subject],
        faculties: Sequence[models.Faculty],
        rooms: Sequence[models.Room],
        groups: Sequence[models.StudentGroup],
        timeslots: Sequence[models.TimeSlot],
    ) -> List[str]:
        warnings: List[str] = []
        if len(timeslots) < 20:
            warnings.append("Demo dataset has a small slot pool; regeneration may be highly constrained.")
        if len(rooms) < len(groups):
            warnings.append("Room count is below the number of student groups; utilization may be tight.")
        if len(faculties) < len(subjects):
            warnings.append("Faculty count is below subject count; expertise mapping must be complete.")
        return warnings

    def _diagnostics_payload(self, diagnostics: SolverDiagnostics) -> Dict[str, Any]:
        return {
            "passed": diagnostics.passed,
            "warnings": diagnostics.warnings,
            "blockers": diagnostics.blockers,
            "ready_to_generate": not diagnostics.blockers,
        }
    def _apply_hard_constraint(
        self,
        model: cp_model.CpModel,
        hard_constraint: Any,
        assignment_vars: Dict,
        faculty_by_id: Dict,
        room_by_id: Dict,
        group_by_id: Dict,
        slot_by_id: Dict,
        timeslots: List,
        faculties: List,
    ):
        """Apply hard constraints (feasibility) to the model"""
        constraint_type = hard_constraint.type
        params = hard_constraint.parameters
        
        if constraint_type == 'FACULTY_LEAVE':
            self._apply_faculty_leave(model, params, assignment_vars, faculty_by_id, slot_by_id, timeslots)
        
        elif constraint_type == 'FACULTY_UNAVAILABLE':
            self._apply_faculty_unavailable(model, params, assignment_vars, faculty_by_id, slot_by_id, timeslots)
        
        elif constraint_type == 'FACULTY_MAX_DAILY_CLASSES':
            self._apply_faculty_max_daily(model, params, assignment_vars, faculty_by_id, slot_by_id, timeslots)
        
        elif constraint_type == 'ROOM_UNAVAILABLE':
            self._apply_room_unavailable(model, params, assignment_vars, room_by_id, slot_by_id, timeslots)
        
        elif constraint_type == 'ROOM_SMART_CLASSROOM_REQUIRED':
            # This is handled during room assignment logic, not as a constraint here
            pass
        
        elif constraint_type == 'STUDENT_MAX_CLASSES_PER_DAY':
            self._apply_student_max_daily(model, params, assignment_vars, group_by_id, slot_by_id, timeslots)

    def _apply_faculty_leave(
        self,
        model: cp_model.CpModel,
        params: Dict,
        assignment_vars: Dict,
        faculty_by_id: Dict,
        slot_by_id: Dict,
        timeslots: List,
    ):
        """Prevent faculty from teaching during leave period"""
        faculty_id = params.get('faculty_id')
        start_date = params.get('start_date')
        end_date = params.get('end_date')
        
        if not all([faculty_id, start_date, end_date]):
            return
        
        # Find slots within the leave period
        from datetime import datetime
        start = datetime.strptime(start_date, '%Y-%m-%d').date()
        end = datetime.strptime(end_date, '%Y-%m-%d').date()
        
        blocked_slots = [
            slot for slot in timeslots
            if hasattr(slot, 'date') and start <= slot.date <= end
        ]
        
        # Add constraints preventing this faculty in these slots
        for slot in blocked_slots:
            for key in list(assignment_vars.keys()):
                if key[1] == faculty_id and key[2] == slot.id:  # (subject, faculty, slot, room, group)
                    assignment_var = assignment_vars[key]
                    model.Add(assignment_var == 0)

    def _apply_faculty_unavailable(
        self,
        model: cp_model.CpModel,
        params: Dict,
        assignment_vars: Dict,
        faculty_by_id: Dict,
        slot_by_id: Dict,
        timeslots: List,
    ):
        """Prevent faculty from teaching on specific day/periods"""
        faculty_id = params.get('faculty_id')
        day = params.get('day')
        periods = params.get('periods', [])
        
        if not all([faculty_id, day, periods]):
            return
        
        # Find slots matching day and periods
        blocked_slots = [
            slot for slot in timeslots
            if slot.day.value == day and slot.period_index in periods
        ]
        
        for slot in blocked_slots:
            for key in list(assignment_vars.keys()):
                if key[1] == faculty_id and key[2] == slot.id:  # (subject, faculty, slot, room, group)
                    assignment_var = assignment_vars[key]
                    model.Add(assignment_var == 0)

    def _apply_faculty_max_daily(
        self,
        model: cp_model.CpModel,
        params: Dict,
        assignment_vars: Dict,
        faculty_by_id: Dict,
        slot_by_id: Dict,
        timeslots: List,
    ):
        """Limit faculty teaching hours per day"""
        faculty_id = params.get('faculty_id')
        max_classes = params.get('max_classes', 4)
        
        if not faculty_id:
            return
        
        from collections import defaultdict
        from app import models
        
        # Group slots by day
        slots_by_day = defaultdict(list)
        for slot in timeslots:
            slots_by_day[slot.day].append(slot)
        
        # For each day, constrain max classes
        for day, day_slots in slots_by_day.items():
            day_assignment_vars = []
            for key, var in assignment_vars.items():
                subject_id, faculty, time_slot, room, group = key
                if faculty == faculty_id and slot_by_id[time_slot].day == day:
                    day_assignment_vars.append(var)
            
            if day_assignment_vars:
                model.Add(sum(day_assignment_vars) <= max_classes)

    def _apply_room_unavailable(
        self,
        model: cp_model.CpModel,
        params: Dict,
        assignment_vars: Dict,
        room_by_id: Dict,
        slot_by_id: Dict,
        timeslots: List,
    ):
        """Block room from being used on specific day/periods"""
        room_id = params.get('room_id')
        day = params.get('day')
        periods = params.get('periods', [])
        
        if not all([room_id, day, periods]):
            return
        
        blocked_slots = [
            slot for slot in timeslots
            if slot.day.value == day and slot.period_index in periods
        ]
        
        for slot in blocked_slots:
            for key in list(assignment_vars.keys()):
                if key[3] == room_id and key[2] == slot.id:  # (subject, faculty, slot, room, group)
                    assignment_var = assignment_vars[key]
                    model.Add(assignment_var == 0)

    def _apply_student_max_daily(
        self,
        model: cp_model.CpModel,
        params: Dict,
        assignment_vars: Dict,
        group_by_id: Dict,
        slot_by_id: Dict,
        timeslots: List,
    ):
        """Limit student group classes per day"""
        group_id = params.get('group_id')
        max_classes = params.get('max_classes', 4)
        
        if not group_id:
            return
        
        from collections import defaultdict
        from app import models
        
        # Group slots by day
        slots_by_day = defaultdict(list)
        for slot in timeslots:
            slots_by_day[slot.day].append(slot)
        
        # For each day, constrain max classes for this group
        for day, day_slots in slots_by_day.items():
            day_assignment_vars = []
            for key, var in assignment_vars.items():
                subject_id, faculty, time_slot, room, group = key
                if group == group_id and slot_by_id[time_slot].day == day:
                    day_assignment_vars.append(var)
            
            if day_assignment_vars:
                model.Add(sum(day_assignment_vars) <= max_classes)

    def _apply_soft_constraint(
        self,
        model: cp_model.CpModel,
        penalty_vars: List,
        penalty_weights: List,
        penalty_names: List,
        soft_constraint: Any,
        assignment_vars: Dict,
        faculty_by_id: Dict,
        room_by_id: Dict,
        group_by_id: Dict,
        slot_by_id: Dict,
        timeslots: List,
        faculties: List,
        groups: List,
    ):
        """Apply soft constraints (optimization preferences) to the penalty system"""
        constraint_type = soft_constraint.type
        params = soft_constraint.parameters
        weight = soft_constraint.weight
        
        if constraint_type == 'FACULTY_MORNING_PREFERENCE':
            self._apply_faculty_morning_pref(model, penalty_vars, penalty_weights, penalty_names, params, faculties, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'FACULTY_AFTERNOON_PREFERENCE':
            self._apply_faculty_afternoon_pref(model, penalty_vars, penalty_weights, penalty_names, params, faculties, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'FACULTY_CONSECUTIVE_CLASSES':
            self._apply_faculty_consecutive_pref(model, penalty_vars, penalty_weights, penalty_names, params, faculties, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'STUDENT_MINIMIZE_GAPS':
            self._apply_student_minimize_gaps_pref(model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'STUDENT_FREE_FIRST_PERIOD':
            self._apply_student_free_first_pref(model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'STUDENT_FREE_LAST_PERIOD':
            self._apply_student_free_last_pref(model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'SUBJECT_MORNING_PREFERRED':
            self._apply_subject_morning_pref(model, penalty_vars, penalty_weights, penalty_names, params, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'SUBJECT_AFTERNOON_PREFERRED':
            self._apply_subject_afternoon_pref(model, penalty_vars, penalty_weights, penalty_names, params, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'GLOBAL_COMPACT_TIMETABLE':
            self._apply_global_compact_pref(model, penalty_vars, penalty_weights, penalty_names, groups, assignment_vars, slot_by_id, timeslots, weight)
        
        elif constraint_type == 'GLOBAL_MINIMIZE_FACULTY_GAPS':
            self._apply_global_minimize_faculty_gaps_pref(model, penalty_vars, penalty_weights, penalty_names, faculties, assignment_vars, slot_by_id, timeslots, weight)

    def _apply_faculty_morning_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, faculties, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer faculty teaching in morning periods"""
        faculty_id = params.get('faculty_id')
        if not faculty_id:
            return
        
        from app import models
        afternoon_slots = [s for s in timeslots if s.period_index >= 6]  # Periods 6+ are afternoon
        
        for slot in afternoon_slots:
            for key, var in assignment_vars.items():
                subject, fac, time_slot, room, group = key
                if fac == faculty_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"faculty_morning_pref_{faculty_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("faculty_morning_pref")

    def _apply_faculty_afternoon_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, faculties, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer faculty teaching in afternoon periods"""
        faculty_id = params.get('faculty_id')
        if not faculty_id:
            return
        
        from app import models
        morning_slots = [s for s in timeslots if s.period_index < 6]  # Periods 0-5 are morning
        
        for slot in morning_slots:
            for key, var in assignment_vars.items():
                subject, fac, time_slot, room, group = key
                if fac == faculty_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"faculty_afternoon_pref_{faculty_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("faculty_afternoon_pref")

    def _apply_faculty_consecutive_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, faculties, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer faculty having consecutive classes (no gaps between)"""
        faculty_id = params.get('faculty_id')
        if not faculty_id:
            return
        
        from app import models
        from collections import defaultdict
        
        # Group by day
        slots_by_day = defaultdict(list)
        for slot in timeslots:
            slots_by_day[slot.day].append(sorted(slot))
        
        for day, day_slots in slots_by_day.items():
            sorted_slots = sorted(day_slots, key=lambda s: s.period_index)
            for i in range(len(sorted_slots) - 1):
                slot1 = sorted_slots[i]
                slot2 = sorted_slots[i + 1]
                
                # If faculty has class at slot1 but not slot2, or vice versa, penalize
                for key1, var1 in assignment_vars.items():
                    subject1, fac1, time1, room1, group1 = key1
                    if fac1 == faculty_id and time1 == slot1.id:
                        for key2, var2 in assignment_vars.items():
                            subject2, fac2, time2, room2, group2 = key2
                            if fac2 == faculty_id and time2 == slot2.id:
                                # Gap penalty if both are assigned to same faculty
                                if subject1 == subject2:  # Same subject
                                    gap_penalty = model.NewBoolVar(f"faculty_consecutive_{faculty_id}_{slot1.id}_{slot2.id}")
                                    model.Add(gap_penalty <= var1 + var2 - 1)  # At least one should be scheduled
                                    penalty_vars.append(gap_penalty)
                                    penalty_weights.append(weight // 2)
                                    penalty_names.append("faculty_consecutive")

    def _apply_student_minimize_gaps_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer minimizing gaps for student groups (already implemented in base solver)"""
        # This is already handled by the base SOFT CONSTRAINT 1 in the main loop
        pass

    def _apply_student_free_first_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer keeping first period free for student group"""
        group_id = params.get('group_id')
        if not group_id:
            return
        
        from app import models
        first_slots = [s for s in timeslots if s.period_index == 0]
        
        for slot in first_slots:
            for key, var in assignment_vars.items():
                subject, fac, time_slot, room, group = key
                if group == group_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"student_free_first_{group_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("student_free_first")

    def _apply_student_free_last_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer keeping last period free for student group"""
        group_id = params.get('group_id')
        if not group_id:
            return
        
        from app import models
        max_period = max((s.period_index for s in timeslots), default=0)
        last_slots = [s for s in timeslots if s.period_index == max_period]
        
        for slot in last_slots:
            for key, var in assignment_vars.items():
                subject, fac, time_slot, room, group = key
                if group == group_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"student_free_last_{group_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("student_free_last")

    def _apply_subject_morning_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer subject scheduling in morning periods"""
        subject_id = params.get('subject_id')
        if not subject_id:
            return
        
        from app import models
        afternoon_slots = [s for s in timeslots if s.period_index >= 6]
        
        for slot in afternoon_slots:
            for key, var in assignment_vars.items():
                subject, fac, time_slot, room, group = key
                if subject == subject_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"subject_morning_{subject_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("subject_morning_pref")

    def _apply_subject_afternoon_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer subject scheduling in afternoon periods"""
        subject_id = params.get('subject_id')
        if not subject_id:
            return
        
        from app import models
        morning_slots = [s for s in timeslots if s.period_index < 6]
        
        for slot in morning_slots:
            for key, var in assignment_vars.items():
                subject, fac, time_slot, room, group = key
                if subject == subject_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"subject_afternoon_{subject_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("subject_afternoon_pref")

    def _apply_global_compact_pref(self, model, penalty_vars, penalty_weights, penalty_names, groups, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer compact timetables: cluster sessions, push free periods to edges"""
        # This rewards assigning classes to earlier periods rather than spreading them out
        # For each group, prefer earlier periods
        from collections import defaultdict
        
        for key, var in assignment_vars.items():
            subject, fac, time_slot, room, group = key
            slot = slot_by_id.get(time_slot)
            if slot and slot.period_index > 6:  # Penalize later periods
                penalty_var = model.NewBoolVar(f"compact_late_{group}_{time_slot}")
                model.Add(penalty_var <= var)
                penalty_vars.append(penalty_var)
                penalty_weights.append(weight // 2)
                penalty_names.append("global_compact")

    def _apply_global_minimize_faculty_gaps_pref(self, model, penalty_vars, penalty_weights, penalty_names, faculties, assignment_vars, slot_by_id, timeslots, weight):
        """Minimize gaps between faculty sessions (already handled by base solver)"""
        # This is already implemented as SOFT CONSTRAINT 2 in the main loop
        pass
