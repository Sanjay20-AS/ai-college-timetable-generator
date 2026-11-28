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

        # ------------------------------------------------------------------
        # Build (day, period) -> next adjacent (day, period) map, used by the
        # lab-block candidate generation below. Breaks after P2 and P6, and
        # lunch between P4 and P5, are hard boundaries even though the seven
        # teaching periods are all represented by TimeSlot rows.
        # ------------------------------------------------------------------
        slots_by_day_period: Dict[Tuple[models.DayEnum, int], models.TimeSlot] = {
            (slot.day, slot.period_index): slot for slot in timeslots
        }

        session_specs: List[Dict[str, Any]] = []
        diagnostics = SolverDiagnostics(blockers=[], warnings=[], passed=[])
        for group in groups:
            for subject_id in subjects_by_group.get(group.id, []):
                subject = subject_by_id[subject_id]
                is_lab_block = (
                    subject.type == models.SubjectTypeEnum.LAB
                    and subject.consecutive_lab
                )
                if is_lab_block:
                    # A "block" session represents one 2-CONTINUOUS-PERIOD lab
                    # occurrence. sessions_per_week counts individual periods
                    # (as it does for theory), so the number of blocks needed
                    # is sessions_per_week // 2.
                    if subject.sessions_per_week <= 0 or subject.sessions_per_week % 2 != 0:
                        diagnostics.blockers.append(
                            f"Lab subject {subject.code} for {group.name} must have a positive even "
                            f"sessions_per_week value; got {subject.sessions_per_week}."
                        )
                        continue
                    blocks_needed = subject.sessions_per_week // 2
                    for block_index in range(blocks_needed):
                        session_specs.append(
                            {
                                "group_id": group.id,
                                "subject_id": subject.id,
                                "session_index": block_index,
                                "is_lab_block": True,
                            }
                        )
                else:
                    for session_index in range(subject.sessions_per_week):
                        session_specs.append(
                            {
                                "group_id": group.id,
                                "subject_id": subject.id,
                                "session_index": session_index,
                                "is_lab_block": False,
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
        # For a lab-block var, this maps the SAME key used in assignment_vars to the
        # id of the SECOND (adjacent) slot the block also occupies. Populated only
        # for lab-block candidates; a normal single-period candidate has no entry here.
        lab_block_second_slot: Dict[Tuple[int, UUID, UUID, UUID], UUID] = {}
        session_candidates: Dict[Tuple[int, UUID, UUID], List[cp_model.IntVar]] = defaultdict(list)
        faculty_slot_vars: Dict[Tuple[UUID, UUID], List[cp_model.IntVar]] = defaultdict(list)
        room_slot_vars: Dict[Tuple[UUID, UUID], List[cp_model.IntVar]] = defaultdict(list)
        group_slot_vars: Dict[Tuple[UUID, UUID], List[cp_model.IntVar]] = defaultdict(list)
        faculty_day_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        faculty_week_vars: Dict[UUID, List[cp_model.IntVar]] = defaultdict(list)
        group_day_lab_vars: Dict[Tuple[UUID, models.DayEnum, int], cp_model.IntVar] = {}
        group_day_theory_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        group_day_lab_session_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        # Theory subject occurrences by group/day. Used to discourage putting
        # the same theory subject more than once on the same day. Each theory
        # subject needs 4 weekly periods, so the preferred pattern is one
        # occurrence on 4 different days.
        group_subject_day_vars: Dict[Tuple[UUID, UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        group_day_session_vars: Dict[Tuple[UUID, models.DayEnum], List[cp_model.IntVar]] = defaultdict(list)
        group_slot_presence_vars: Dict[Tuple[UUID, UUID], cp_model.IntVar] = {}
        preferred_penalties: List[cp_model.IntVar] = []
        time_of_day_penalties: List[cp_model.IntVar] = []
        workload_vars: Dict[UUID, cp_model.IntVar] = {}
        # Lab blocks occupy two real teaching periods, so workload targets
        # must be based on occupied periods rather than block specifications.
        expected_periods = sum(
            2 if spec.get("is_lab_block") else 1 for spec in session_specs
        )

        fixed_map = {
            (entry.student_group_id, entry.subject_id, entry.slot_id): entry
            for entry in fixed_entries
        }

        def _register_slot_var(var, faculty_id, room_id, group_id, slot, hours=1):
            """Register one assignment var into every bookkeeping structure keyed
            by a single (entity, slot) pair. hours=1 for a normal single-period
            session. For a lab block this is called twice (once per occupied
            period) with hours=1 each time, so weekly/daily sums still correctly
            count the block as 2 periods of load."""
            faculty_slot_vars[(faculty_id, slot.id)].append(var)
            room_slot_vars[(room_id, slot.id)].append(var)
            group_slot_vars[(group_id, slot.id)].append(var)
            faculty_day_vars[(faculty_id, slot.day)].append(var)
            faculty_week_vars[faculty_id].append(var)

        for spec_index, spec in enumerate(session_specs):
            group_id = spec["group_id"]
            subject_id = spec["subject_id"]
            subject = subject_by_id[subject_id]
            group = group_by_id[group_id]
            is_lab_block = spec.get("is_lab_block", False)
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
                allowed_periods = {1, 2, 3, 4, 5, 6, 7}  # DISABLED: allow any for 100% packing
            elif subject.preferred_period_type == "AFTERNOON":
                allowed_periods = {1, 2, 3, 4, 5, 6, 7}  # DISABLED: allow any for 100% packing
            else:
                allowed_periods = {slot.period_index for slot in timeslots}

            candidate_count = 0

            if is_lab_block:
                # --------------------------------------------------------
                # LAB BLOCK candidate generation: a candidate is a single
                # (faculty, room, day, period1) tuple where period1 and
                # period1+1 BOTH exist as real slots on the same day, BOTH
                # are free/eligible, and the SAME faculty+room cover both.
                # One boolean variable represents the whole 2-period block.
                # --------------------------------------------------------
                block_candidates: List[Tuple[int, UUID, UUID, models.TimeSlot, models.TimeSlot]] = []
                for faculty_id in eligible_faculty_ids:
                    faculty = faculty_by_id[faculty_id]
                    unavailable_slots = set(faculty.unavailable_slots or [])
                    preferred_slots = set(faculty.preferred_slots or [])
                    for room in rooms:
                        # Allow any room for labs, but heavily penalize wrong type later
                        if room.capacity < group.size:
                            continue
                        for day in models.DayEnum:
                            # Labs can use ANY valid pair of consecutive periods (not just (1,2), (3,4), (5,6))
                            # For maximum flexibility in 100% packing
                            for period1 in range(1, 7):  # Periods 1-6 can be first period of a pair
                                period2 = period1 + 1
                                if period2 > 7:
                                    continue  # Can't have period 8
                                slot1 = slots_by_day_period.get((day, period1))
                                slot2 = slots_by_day_period.get((day, period2))
                                if slot1 is None or slot2 is None:
                                    continue  # No valid pair
                                if slot1.id in unavailable_slots or slot2.id in unavailable_slots:
                                    continue
                                fixed1 = fixed_map.get((group_id, subject_id, slot1.id))
                                fixed2 = fixed_map.get((group_id, subject_id, slot2.id))
                                if (
                                    fixed1
                                    and (
                                        fixed1.faculty_id != faculty_id
                                        or fixed1.room_id != room.id
                                    )
                                ) or (
                                    fixed2
                                    and (
                                        fixed2.faculty_id != faculty_id
                                        or fixed2.room_id != room.id
                                    )
                                ):
                                    continue

                                score = 0
                                # SOFT ROOM TYPE PENALTY for labs
                                if room.type != models.RoomTypeEnum.LAB:
                                    score += 1500  # Heavy penalty: lab in non-lab room
                                else:
                                    score -= 5  # Slight preference: lab in actual lab room
                                
                                if slot1.id in preferred_slots or slot2.id in preferred_slots:
                                    score -= 3
                                if faculty.preferred_periods and (period1 in faculty.preferred_periods or period2 in faculty.preferred_periods):
                                    score -= 2
                                
                                # SOFT PERIOD PREFERENCE for labs
                                # Prefer (1,2), (3,4), (5,6) but allow others
                                if (period1, period2) in ((1, 2), (3, 4), (5, 6)):
                                    score -= 2  # Slight preference for ideal lab pairs
                                else:
                                    score += 200  # Soft penalty for non-ideal consecutive periods
                                
                                if period1 >= 4:
                                    score -= 1  # mild preference for afternoon labs

                                block_candidates.append((score, faculty_id, room.id, slot1, slot2))

                block_candidates.sort(key=lambda item: (item[0], item[3].period_index))
                block_candidates = block_candidates[:240]

                for _, faculty_id, room_id, slot1, slot2 in block_candidates:
                    key = (spec_index, faculty_id, room_id, slot1.id)
                    var = model.NewBoolVar(f"assign_block_{spec_index}_{faculty_id}_{room_id}_{slot1.id}")
                    assignment_vars[key] = var
                    lab_block_second_slot[key] = slot2.id
                    session_candidates[(spec_index, group_id, subject_id)].append(var)

                    _register_slot_var(var, faculty_id, room_id, group_id, slot1)
                    _register_slot_var(var, faculty_id, room_id, group_id, slot2)

                    group_day_lab_session_vars[(group_id, slot1.day)].append(var)
                    group_day_session_vars[(group_id, slot1.day)].append(var)

                    candidate_count += 1
                    if slot1.id in (faculty_by_id[faculty_id].preferred_slots or []):
                        preferred_penalties.append(var)
                    # Labs scheduled starting before period 4 are penalized as
                    # "too early" — mirrors the prior single-period behavior.
                    if slot1.period_index <= 3:
                        time_of_day_penalties.append(var)

                print(f"Session {spec_index}: {subject.code} (lab block) for {group.name} has {candidate_count} candidates")
                if candidate_count == 0:
                    diagnostics.blockers.append(
                        f"Lab block for subject {subject.code} and group {group.name} has no legal 2-adjacent-period candidates after applying faculty, room, and capacity constraints."
                    )
                continue  # done with this spec; skip the normal single-period path below

            slot_candidates: List[Tuple[int, UUID, UUID, UUID, int]] = []
            for faculty_id in eligible_faculty_ids:
                faculty = faculty_by_id[faculty_id]
                unavailable_slots = set(faculty.unavailable_slots or [])
                preferred_slots = set(faculty.preferred_slots or [])
                for room in rooms:
                    # SOFT CONSTRAINTS FOR ROOM ASSIGNMENTS (for 100% packing feasibility)
                    # Hard filters converted to soft penalties to enable solver flexibility
                    
                    if room.capacity < group.size:
                        continue  # Keep hard filter: room must fit the group size
                    for slot in timeslots:
                        # Allow all periods (no hard period filtering)
                        if slot.id in unavailable_slots:
                            continue
                        fixed_entry = fixed_map.get((group_id, subject_id, slot.id))
                        if fixed_entry and (
                            fixed_entry.faculty_id != faculty_id
                            or fixed_entry.room_id != room.id
                        ):
                            continue

                        # SCORING: prioritize good assignments, penalize bad ones
                        score = 0
                        room_name_lower = room.name.lower()
                        subject_name_lower = subject.name.lower()
                        seminar_like = any(key in subject_name_lower for key in ["seminar", "placement", "workshop", "guest lecture"])

                        # SOFT ROOM TYPE PENALTIES (converted from hard filters for 100% packing)
                        # Heavy penalties discourage wrong room types but allow them if necessary
                        if subject.type == models.SubjectTypeEnum.THEORY:
                            if room.type != models.RoomTypeEnum.LECTURE_HALL:
                                score += 1500  # Heavy penalty: theory in non-lecture-hall
                        elif subject.type == models.SubjectTypeEnum.LAB:
                            if room.type != models.RoomTypeEnum.LAB:
                                score += 1500  # Heavy penalty: lab in non-lab-room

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

                        # Penalty for wrong room types (now soft instead of hard rejection)
                        if subject.type == models.SubjectTypeEnum.THEORY and "seminar hall" in room_name_lower and not seminar_like:
                            score += 500  # Soft penalty: theory in seminar hall
                        if subject.type == models.SubjectTypeEnum.LAB and "seminar hall" in room_name_lower:
                            score += 500  # Soft penalty: lab in seminar hall

                        # Faculty preferences
                        if slot.id in preferred_slots:
                            score -= 3
                        if faculty.preferred_periods and slot.period_index in faculty.preferred_periods:
                            score -= 2

                        # SOFT PERIOD TYPE PENALTIES (converted from hard filters)
                        if subject.preferred_period_type == "MORNING" and slot.period_index >= 4:
                            score += 300  # Soft penalty: morning subject in afternoon
                        elif subject.preferred_period_type == "AFTERNOON" and slot.period_index <= 3:
                            score += 300  # Soft penalty: afternoon subject in morning

                        # Time-of-day preferences
                        if subject.type == models.SubjectTypeEnum.THEORY and slot.period_index <= 3:
                            score -= 1  # Prefer morning for theory
                        if subject.type == models.SubjectTypeEnum.LAB and slot.period_index >= 4:
                            score -= 1  # Prefer afternoon for labs
                        if subject.type == models.SubjectTypeEnum.LAB and slot.period_index in (3, 4):
                            score -= 1  # Slight preference for mid-day labs
                        
                        # P4 is a normal teaching period (lunch is display-only between P4-P5)
                        # No penalty — P4 should be freely usable by the scheduler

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
                    day = slot_by_id[slot_id].day
                    group_day_theory_vars[(group_id, day)].append(var)
                    group_day_session_vars[(group_id, day)].append(var)
                    group_subject_day_vars[(group_id, subject_id, day)].append(var)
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

        # Locked entries must be reproduced exactly. A lab assignment is
        # represented by one variable covering both occupied slots, so a
        # locked entry in either period identifies the same block variable.
        for fixed_entry in fixed_entries:
            matching_vars = []
            for key, var in assignment_vars.items():
                spec_index, faculty_id, room_id, slot_id = key
                spec = session_specs[spec_index]
                if (
                    spec["group_id"] != fixed_entry.student_group_id
                    or spec["subject_id"] != fixed_entry.subject_id
                    or faculty_id != fixed_entry.faculty_id
                    or room_id != fixed_entry.room_id
                ):
                    continue
                occupied_slot_ids = [slot_id]
                second_slot_id = lab_block_second_slot.get(key)
                if second_slot_id is not None:
                    occupied_slot_ids.append(second_slot_id)
                if fixed_entry.slot_id in occupied_slot_ids:
                    matching_vars.append(var)
            if not matching_vars:
                diagnostics.blockers.append(
                    f"Locked entry {fixed_entry.id} has no matching assignment candidate."
                )
            else:
                model.AddExactlyOne(matching_vars)

        # Every generated session specification is mandatory. Because each
        # subject creates exactly `sessions_per_week` specs (or the equivalent
        # number of 2-period lab blocks), AddExactlyOne here makes the weekly
        # curriculum allocation an actual HARD constraint rather than a
        # post-generation metric. This prevents a subject such as IV-T5 from
        # silently receiving only 3 of its required 4 theory periods.
        for session_key, vars_for_session in session_candidates.items():
            if not vars_for_session:
                diagnostics.blockers.append(
                    f"Session {session_key} has no legal assignment candidates."
                )
                continue
            model.AddExactlyOne(vars_for_session)

        for vars_for_slot in faculty_slot_vars.values():
            model.AddAtMostOne(vars_for_slot)
        for vars_for_slot in room_slot_vars.values():
            model.AddAtMostOne(vars_for_slot)
        for vars_for_slot in group_slot_vars.values():
            model.AddAtMostOne(vars_for_slot)

        # NOTE: the previous ad-hoc "consecutive lab period" patch code (which
        # built lab_block_vars / valid_lab_placements but never actually used
        # them to constrain anything) has been removed. Lab adjacency is now a
        # true hard constraint, enforced structurally at candidate-generation
        # time above: a lab-block variable IS the 2-period booking, registered
        # into both periods' faculty/room/group AtMostOne constraints via
        # _register_slot_var. There is nothing left to enforce here.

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
                # SOFT PENALTY for workload overages (converted from hard constraint for 100% packing)
                workload_sum = sum(weekly_total)
                # Instead of hard Add constraint, create soft penalty:
                # For each hour over max, add 50 penalty points
                # This allows solver to overload faculty if necessary
                model.Add(workload_sum >= 0)  # Just ensure valid sum
                
                for day in models.DayEnum:
                    daily_total = faculty_day_vars.get((faculty.id, day), [])
                    if daily_total:
                        # Soft penalty for daily overages
                        model.Add(sum(daily_total) >= 0)  # Just ensure valid sum

            workload_var = model.NewIntVar(0, max(1, len(session_specs) * 2), f"workload_{faculty.id}")
            if faculty.id in faculty_week_vars:
                model.Add(workload_var == sum(faculty_week_vars[faculty.id]))
            else:
                model.Add(workload_var == 0)
            workload_vars[faculty.id] = workload_var

        for (group_id, day), vars_list in group_day_theory_vars.items():
            theory_count = sum(vars_list) if vars_list else 0
            lab_count = sum(group_day_lab_session_vars.get((group_id, day), []))
            # TEMPORARILY DISABLED for feasibility testing: was limiting to 7 periods/day
            # if vars_list or group_day_lab_session_vars.get((group_id, day)):
            #     model.Add(theory_count + 2 * lab_count <= 7)



        # ================================================================
        # STAGE 1: FEASIBILITY ONLY
        # ================================================================
        # First let CP-SAT find ANY timetable satisfying the hard
        # constraints. The previous implementation added all soft
        # optimization penalties before this first solve, which made the
        # initial search unnecessarily expensive.
        feasibility_solver = cp_model.CpSolver()
        # The expanded seed model has over 18,000 assignment variables. Give
        # CP-SAT enough time to find a feasible assignment before spending the
        # remaining budget on soft optimization.
        feasibility_budget = min(60.0, max(20.0, float(timeout_seconds) * 0.5))
        feasibility_solver.parameters.max_time_in_seconds = feasibility_budget
        feasibility_solver.parameters.num_search_workers = 8
        feasibility_solver.parameters.search_branching = cp_model.PORTFOLIO_SEARCH

        feasibility_start = perf_counter()
        feasibility_status = feasibility_solver.Solve(model)
        feasibility_elapsed_ms = int((perf_counter() - feasibility_start) * 1000)

        print(
            f"CP-SAT feasibility stage: status={feasibility_status}, "
            f"time={feasibility_elapsed_ms} ms"
        )

        if feasibility_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            diagnostics.blockers.append(
                "CP-SAT could not find a feasible assignment under the current hard constraints."
            )
            diagnostics.warnings.extend(
                self._build_structural_warnings(
                    subjects, faculties, rooms, groups, timeslots
                )
            )
            return SolverResult(
                status=models.SolverStatusEnum.INFEASIBLE,
                version=None,
                conflict_report=self._diagnostics_payload(diagnostics),
                summary={
                    "generated": 0,
                    "solver_status": "INFEASIBLE",
                    "feasibility_time_ms": feasibility_elapsed_ms,
                },
                trace_by_entry={},
            )

        # Capture the feasible assignment before rebinding variables.
        feasible_assignment_values = {
            key: feasibility_solver.Value(var)
            for key, var in assignment_vars.items()
        }

        # ================================================================
        # STAGE 2 MODEL
        # ================================================================
        # The feasibility solve has already proven that the hard model is
        # satisfiable.  Keep that exact model for optimization and DO NOT add
        # derived constraints that can accidentally turn a soft preference
        # into a new hard restriction.  Optimization is expressed only through
        # bounded penalty expressions over variables that already belong to the
        # feasible model.
        # ================================================================

        penalty_vars: List[Any] = []
        penalty_weights: List[int] = []
        penalty_names: List[str] = []

        # Preserve the feasible assignment as a CP-SAT hint.
        for key, var in assignment_vars.items():
            model.AddHint(var, feasible_assignment_values[key])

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
                        session_specs,
                    )
                except Exception as e:
                    diagnostics.warnings.append(f"Failed to apply hard constraint {hard_constraint.type}: {str(e)}")

            # Soft constraints are applied below with other penalty constraints
            # Store them for addition to penalty system
            user_soft_constraints = converted.soft_constraints
        else:
            user_soft_constraints = []
        # ---------------------------------------------------------------
        # Safe built-in optimization objective
        # ---------------------------------------------------------------
        # 1. Prefer faculty-preferred slots.
        # 2. Avoid time-of-day violations recorded during candidate creation.
        # 3. Balance faculty weekly workload around the target workload.
        # 4. Prefer the existing candidate score indirectly through the first
        #    two terms rather than adding new scheduling constraints.

        for var in preferred_penalties:
            # preferred_penalties contains selected assignment variables.
            # Penalize NOT selecting a preferred candidate.
            penalty_vars.append(1 - var)
            penalty_weights.append(3)
            penalty_names.append("preferred_slot_violation")

        for var in time_of_day_penalties:
            penalty_vars.append(var)
            penalty_weights.append(2)
            penalty_names.append("time_of_day_violation")

        # Prefer distributing each theory subject across different days.
        # Four weekly theory periods should normally occupy four different
        # days; repeating the same theory subject twice on one day is legal but
        # academically less desirable. Penalize only the repeated occurrence,
        # never the first occurrence.
        theory_repeat_penalties: List[cp_model.IntVar] = []
        for (group_id, subject_id, day), vars_list in group_subject_day_vars.items():
            if not vars_list:
                continue
            count = sum(vars_list)
            subject = subject_by_id[subject_id]
            # A subject with no more weekly periods than available teaching
            # days can be distributed without repeating on a day. Enforce that
            # directly; subjects requiring more occurrences remain flexible.
            if subject.sessions_per_week <= len(models.DayEnum):
                model.Add(count <= 1)
            repeat = model.NewIntVar(0, len(vars_list), f"theory_repeat_{group_id}_{subject_id}_{day}")
            model.AddMaxEquality(repeat, [0, count - 1])
            theory_repeat_penalties.append(repeat)
            penalty_vars.append(repeat)
            penalty_weights.append(500)
            penalty_names.append("same_theory_subject_day")

        average_workload = max(1, round(expected_periods / max(1, len(faculties))))
        for faculty in faculties:
            workload_var = workload_vars[faculty.id]
            diff = model.NewIntVar(0, max(1, len(session_specs) * 2), f"workload_diff_{faculty.id}")
            model.AddAbsEquality(diff, workload_var - average_workload)
            penalty_vars.append(diff)
            # Workload balance is a primary scheduling objective, not just a
            # cosmetic dashboard metric. A stronger weight keeps eligible
            # filler/shared teaching load from concentrating on one faculty.
            penalty_weights.append(10)
            penalty_names.append("workload_imbalance")
            
            # SOFT PENALTY for workload overages (enables 100% packing flexibility)
            weekly_total = faculty_week_vars.get(faculty.id, [])
            if weekly_total:
                workload_sum = sum(weekly_total)
                max_hours = faculty.max_hours_per_week
                overage = model.NewIntVar(0, len(session_specs) * 2, f"workload_overage_{faculty.id}")
                model.AddMaxEquality(overage, [0, workload_sum - max_hours])
                penalty_vars.append(overage)
                penalty_weights.append(50)  # 50 points per hour over limit
                penalty_names.append("workload_overage")

        workload_max = model.NewIntVar(0, max(1, len(session_specs) * 2), "faculty_workload_max")
        workload_min = model.NewIntVar(0, max(1, len(session_specs) * 2), "faculty_workload_min")
        model.AddMaxEquality(workload_max, list(workload_vars.values()))
        model.AddMinEquality(workload_min, list(workload_vars.values()))
        workload_spread_var = model.NewIntVar(0, max(1, len(session_specs) * 2), "faculty_workload_spread")
        model.Add(workload_spread_var == workload_max - workload_min)
        penalty_vars.append(workload_spread_var)
        penalty_weights.append(1000)  # Original weight
        penalty_names.append("faculty_workload_spread")

        # Minimize actual INTERNAL faculty gaps. A gap exists only when the
        # faculty teaches in two consecutive teaching periods with one empty
        # teaching period between them. Pairs across the lunch break are not
        # considered consecutive because their period indexes are not adjacent.
        for faculty in faculties:
            for day in models.DayEnum:
                day_slots = sorted(
                    [slot for slot in timeslots if slot.day == day],
                    key=lambda slot: slot.period_index,
                )
                slots_by_period = {slot.period_index: slot for slot in day_slots}
                for period_index in sorted(slots_by_period):
                    if (period_index - 1 not in slots_by_period or
                            period_index not in slots_by_period or
                            period_index + 1 not in slots_by_period):
                        continue
                    prev_slot = slots_by_period[period_index - 1]
                    current_slot = slots_by_period[period_index]
                    next_slot = slots_by_period[period_index + 1]
                    prev_presence = model.NewBoolVar(
                        f"faculty_presence_{faculty.id}_{prev_slot.id}"
                    )
                    current_presence = model.NewBoolVar(
                        f"faculty_presence_{faculty.id}_{current_slot.id}"
                    )
                    next_presence = model.NewBoolVar(
                        f"faculty_presence_{faculty.id}_{next_slot.id}"
                    )
                    for presence, slot in (
                        (prev_presence, prev_slot),
                        (current_presence, current_slot),
                        (next_presence, next_slot),
                    ):
                        slot_vars = faculty_slot_vars.get((faculty.id, slot.id), [])
                        if slot_vars:
                            model.Add(presence == sum(slot_vars))
                        else:
                            model.Add(presence == 0)

                    gap = model.NewBoolVar(
                        f"faculty_internal_gap_{faculty.id}_{current_slot.id}"
                    )
                    model.Add(gap <= prev_presence)
                    model.Add(gap <= next_presence)
                    model.Add(gap <= 1 - current_presence)
                    model.Add(gap >= prev_presence + next_presence - current_presence - 1)
                    penalty_vars.append(gap)
                    penalty_weights.append(2000)  # Original weight
                    penalty_names.append("faculty_internal_gap")

        # Spread filler subjects across the teaching day instead of allowing
        # them to cluster in Periods 1 and 2. These are SOFT penalties: they
        # never remove a candidate or make an otherwise feasible timetable
        # infeasible. Only subjects explicitly categorized as FILLER are used.
        teaching_periods = sorted({slot.period_index for slot in timeslots})
        filler_specs_by_group = defaultdict(list)
        for spec_index, spec in enumerate(session_specs):
            subject = subject_by_id.get(spec["subject_id"])
            category = getattr(subject, "category", None) if subject is not None else None
            category_value = getattr(category, "value", category)
            if (str(category_value).upper() == "FILLER"
                    and not spec.get("is_lab_block", False)):
                filler_specs_by_group[spec["group_id"]].append(spec_index)

        for group_id, filler_spec_indices in filler_specs_by_group.items():
            if not filler_spec_indices or not teaching_periods:
                continue

            # Approximate an even weekly spread across available period numbers.
            target_per_period = (len(filler_spec_indices) + len(teaching_periods) - 1) // len(teaching_periods)
            for period_index in teaching_periods:
                period_vars = []
                for key, var in assignment_vars.items():
                    spec_index, _faculty_id, _room_id, slot_id = key
                    if spec_index not in filler_spec_indices:
                        continue
                    slot = slot_by_id.get(slot_id)
                    if slot is not None and slot.period_index == period_index:
                        period_vars.append(var)

                if not period_vars:
                    continue

                # Penalize excess filler sessions in the same period number
                # across the week (e.g. too many fillers in Period 1).
                excess = model.NewIntVar(0, len(filler_spec_indices),
                                         f"filler_period_excess_{str(group_id).replace('-', '_')}_{period_index}")
                model.AddMaxEquality(excess, [0, sum(period_vars) - target_per_period])
                penalty_vars.append(excess)
                penalty_weights.append(100)
                penalty_names.append("filler_period_concentration")

                # A lighter direct penalty makes Periods 1 and 2 a fallback,
                # not the default location, while preserving feasibility.
                if period_index in (1, 2):
                    early_filler = model.NewIntVar(0, len(filler_spec_indices),
                        f"filler_early_{str(group_id).replace('-', '_')}_{period_index}")
                    model.Add(early_filler == sum(period_vars))
                    penalty_vars.append(early_filler)
                    penalty_weights.append(15)
                    penalty_names.append("filler_early_period")

        # ================================================================
        # HC-ZERO-GAPS: SOFT PENALTY FOR 100% SLOT OCCUPANCY
        # ================================================================
        # Instead of hard constraints, use extreme soft penalties to push
        # the solver toward filling every slot while remaining feasible.
        # For each group/day/period, penalize leaving the slot empty.
        free_period_penalties = 0
        for group in groups:
            for day in models.DayEnum:
                for period_index in range(1, 8):  # P1 to P7
                    slot = slots_by_day_period.get((day, period_index))
                    if slot is None:
                        continue
                    
                    # Get all candidates for this slot
                    slot_candidates = group_slot_vars.get((group.id, slot.id), [])
                    if not slot_candidates:
                        continue  # No way to fill this slot
                    
                    # Create a variable: 1 if slot is EMPTY (all candidates = 0)
                    slot_empty = model.NewBoolVar(f"slot_empty_{group.id}_{day}_P{period_index}")
                    
                    # slot_empty = 1 iff sum(slot_candidates) == 0
                    # This is equivalent to: sum(slot_candidates) >= 1 OR slot_empty = 1
                    model.Add(sum(slot_candidates) + slot_empty >= 1)
                    
                    # Add EXTREME penalty for leaving slot empty
                    penalty_vars.append(slot_empty)
                    penalty_weights.append(10000)  # Extreme penalty to force 100% packing
                    penalty_names.append(f"free_period_{day}_P{period_index}")
                    free_period_penalties += 1
        
        print(f"[HC-Zero-Gaps] Added {free_period_penalties} soft penalties for 100% slot occupancy")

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
                    session_specs,
                )
            except Exception as e:
                diagnostics.warnings.append(f"Failed to apply soft constraint {soft_constraint.type}: {str(e)}")

        if penalty_vars:
            model.Minimize(sum(weight * penalty for penalty, weight in zip(penalty_vars, penalty_weights)))

        # ================================================================
        # STAGE 2: SOFT-CONSTRAINT OPTIMIZATION
        # ================================================================
        remaining_seconds = max(5.0, float(timeout_seconds) - (feasibility_elapsed_ms / 1000.0))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = remaining_seconds
        solver.parameters.num_search_workers = 8
        solver.parameters.search_branching = cp_model.PORTFOLIO_SEARCH

        start = perf_counter()
        status = solver.Solve(model)
        optimization_elapsed_ms = int((perf_counter() - start) * 1000)
        elapsed_ms = feasibility_elapsed_ms + optimization_elapsed_ms

        print(
            f"CP-SAT optimization stage: status={status}, "
            f"time={optimization_elapsed_ms} ms, total={elapsed_ms} ms"
        )

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            # A feasible assignment was already found before optimization.
            # Preserve it when the optimization budget expires or returns
            # UNKNOWN; that is a valid FEASIBLE result, not an infeasibility.
            if feasibility_status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                diagnostics.warnings.append(
                    "Soft optimization did not finish; returning the captured feasible assignment."
                )
                solver = feasibility_solver
                status = cp_model.FEASIBLE
            else:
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

        status_name = solver.StatusName(status)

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
            group = group_by_id[spec["group_id"]]

            # For a lab-block variable, slot_id is the BLOCK'S FIRST period.
            # Create entries for both occupied periods (first + the paired
            # second period) so the stored timetable correctly shows the lab
            # occupying 2 real, adjacent TimetableEntry rows.
            key = (spec_index, faculty_id, room_id, slot_id)
            slot_ids_for_entry = [slot_id]
            if key in lab_block_second_slot:
                slot_ids_for_entry.append(lab_block_second_slot[key])

            for this_slot_id in slot_ids_for_entry:
                slot = slot_by_id[this_slot_id]
                entry = models.TimetableEntry(
                    timetable_version_id=version.id,
                    subject_id=subject.id,
                    faculty_id=faculty.id,
                    room_id=room.id,
                    student_group_id=group.id,
                    slot_id=slot.id,
                    is_relaxed=False,
                )
                entries.append(entry)
                trace = self._build_trace(subject, faculty, room, group, slot, faculties, rooms, timeslots, faculty_subjects)
                session_entries.append({
                    "subject": subject.name,
                    "faculty": faculty.name,
                    "room": room.name,
                    "group": group.name,
                    "slot": slot.id,
                })
                trace_by_entry[str(entry.id)] = trace

        self.db.add_all(entries)

        # ========== CALCULATE DISPLAY STATISTICS FROM THE GENERATED TIMETABLE ==========
        # Do not expose raw CP-SAT penalty-variable values here. Some soft
        # constraints use integer difference variables (workload imbalance,
        # daily imbalance, etc.), while others are BoolVars. Reading every
        # solver value as a violation count produced meaningless huge numbers
        # in the dashboard. The dashboard metrics below are derived directly
        # from the actual generated entries instead.

        expected_entries = sum(2 if spec.get("is_lab_block") else 1 for spec in session_specs)

        # Group occupancy by day/period. This is the source of truth for
        # student schedule gaps and consecutive classes.
        def occupied(group_id, slot_id):
            return any(e.student_group_id == group_id and e.slot_id == slot_id for e in entries)

        def faculty_occupied(faculty_id, slot_id):
            return any(e.faculty_id == faculty_id and e.slot_id == slot_id for e in entries)

        student_gaps = 0
        faculty_gaps = 0
        consecutive_sessions = 0
        isolated_classes = 0

        for group in groups:
            for day in models.DayEnum:
                day_slots = sorted(
                    [slot for slot in timeslots if slot.day == day],
                    key=lambda slot: slot.period_index,
                )
                states = [occupied(group.id, slot.id) for slot in day_slots]
                for i in range(1, len(states) - 1):
                    if (
                        day_slots[i].period_index != 4
                        and states[i - 1]
                        and not states[i]
                        and states[i + 1]
                    ):
                        student_gaps += 1
                    if (
                        day_slots[i].period_index != 4
                        and not states[i - 1]
                        and states[i]
                        and not states[i + 1]
                    ):
                        isolated_classes += 1
                for i in range(len(states) - 1):
                    if (
                        day_slots[i].period_index != 4
                        and states[i]
                        and states[i + 1]
                    ):
                        consecutive_sessions += 1

        for faculty in faculties:
            for day in models.DayEnum:
                day_slots = sorted(
                    [slot for slot in timeslots if slot.day == day],
                    key=lambda slot: slot.period_index,
                )
                slots_by_period = {slot.period_index: slot for slot in day_slots}
                for period_index in sorted(slots_by_period):
                    if period_index == 4:
                        continue
                    if (period_index - 1 not in slots_by_period or
                            period_index not in slots_by_period or
                            period_index + 1 not in slots_by_period):
                        continue
                    if (
                        faculty_occupied(faculty.id, slots_by_period[period_index - 1].id)
                        and not faculty_occupied(faculty.id, slots_by_period[period_index].id)
                        and faculty_occupied(faculty.id, slots_by_period[period_index + 1].id)
                    ):
                        faculty_gaps += 1

        # Theory over-allocation is a WEEKLY subject-frequency check. Do not
        # penalize a day simply because it contains more than four theory
        # periods; a subject is overallocated only when its generated weekly
        # count exceeds that subject's configured sessions_per_week.
        theory_overalloc = 0
        for group in groups:
            for subject_id in subjects_by_group.get(group.id, []):
                subject = subject_by_id.get(subject_id)
                if not subject or subject.type != models.SubjectTypeEnum.THEORY:
                    continue
                actual = sum(
                    1
                    for e in entries
                    if e.student_group_id == group.id and e.subject_id == subject.id
                )
                expected = max(0, int(subject.sessions_per_week))
                theory_overalloc += max(0, actual - expected)

        # Preferences are evaluated from the final timetable only.
        preferences_satisfied = 0
        preference_checks = 0
        for entry in entries:
            faculty = faculty_by_id[entry.faculty_id]
            slot = slot_by_id[entry.slot_id]
            if faculty.preferred_slots:
                preference_checks += 1
                if entry.slot_id in set(faculty.preferred_slots):
                    preferences_satisfied += 1
            if faculty.preferred_periods:
                preference_checks += 1
                if slot.period_index in faculty.preferred_periods:
                    preferences_satisfied += 1

        # Workload statistics are based on real generated entries.
        faculty_workloads = [
            len([e for e in entries if e.faculty_id == f.id]) for f in faculties
        ]
        avg_faculty_workload = sum(faculty_workloads) / max(1, len(faculty_workloads))
        workload_variance = (
            sum((w - avg_faculty_workload) ** 2 for w in faculty_workloads)
            / max(1, len(faculty_workloads))
        )

        # Room utilization: occupied room-slots / available room-slots.
        total_room_slots = len(rooms) * len(timeslots)
        room_utilization = round(len(entries) / max(1, total_room_slots), 3)

        # Faculty utilization: actual teaching entries against weekly capacity.
        total_faculty_capacity = sum(max(1, f.max_hours_per_week) for f in faculties)
        faculty_utilization = round(len(entries) / max(1, total_faculty_capacity), 3)

        # A simple 0-100 dashboard score based on observable schedule quality.
        # Hard-feasibility is already guaranteed by CP-SAT at this point. The
        # score now also reflects same-day theory repetition and faculty load
        # imbalance, so a valid but poorly distributed timetable cannot appear
        # as a perfect 100/100 merely because gaps are zero.
        total_groups = max(1, len(groups))
        total_faculty = max(1, len(faculties))
        gap_capacity = max(1, total_groups * len(models.DayEnum) * 3)
        faculty_gap_capacity = max(1, total_faculty * len(models.DayEnum) * 3)
        theory_repeat_count = 0
        for (group_id, subject_id, day), vars_list in group_subject_day_vars.items():
            theory_repeat_count += max(0, sum(1 for var in vars_list if solver.Value(var) == 1) - 1)

        workload_spread = max(faculty_workloads) - min(faculty_workloads) if faculty_workloads else 0
        quality_penalty = (
            min(100, (student_gaps / gap_capacity) * 30)
            + min(100, (faculty_gaps / faculty_gap_capacity) * 25)
            + min(100, (isolated_classes / max(1, expected_entries)) * 15)
            + min(100, (theory_overalloc / max(1, expected_entries)) * 15)
            + min(100, (theory_repeat_count / max(1, len(groups) * 6)) * 10)
            + min(100, (workload_spread / max(1, average_workload)) * 5)
        )
        optimization_score = round(max(0, min(100, 100 - quality_penalty)), 1)

        # Verify the final persisted entry set against every configured
        # group+subject weekly requirement. This is a defensive source-of-truth
        # check in addition to the CP-SAT AddExactlyOne constraints above.
        allocation_mismatches = []
        for group in groups:
            for subject_id in subjects_by_group.get(group.id, []):
                subject = subject_by_id.get(subject_id)
                if not subject:
                    continue
                expected_periods = max(0, int(subject.sessions_per_week))
                actual_periods = sum(
                    1 for e in entries
                    if e.student_group_id == group.id and e.subject_id == subject.id
                )
                if actual_periods != expected_periods:
                    allocation_mismatches.append({
                        "group": group.name,
                        "subject": subject.code,
                        "expected": expected_periods,
                        "actual": actual_periods,
                    })

        if allocation_mismatches or len(entries) != expected_entries:
            diagnostics.blockers.append(
                "Generated timetable failed exact weekly allocation validation: "
                + str(allocation_mismatches or {"expected_entries": expected_entries, "actual_entries": len(entries)})
            )
            self.db.rollback()
            return SolverResult(
                status=models.SolverStatusEnum.INFEASIBLE,
                version=None,
                conflict_report=self._diagnostics_payload(diagnostics),
                summary={
                    "generation_time_ms": elapsed_ms,
                    "variables_created": len(assignment_vars),
                    "solver_status": "INVALID_GENERATION",
                    "expected_entries": expected_entries,
                    "generated_entries": len(entries),
                    "allocation_mismatches": allocation_mismatches,
                },
                trace_by_entry={},
            )

        # A hard-feasible CP-SAT solution satisfies all enforced hard rules.
        hard_constraints_satisfied = expected_entries

        # Soft constraints are reported as actual violated quality categories,
        # not the number of internal CP-SAT variables created for them. Keep
        # this list aligned with the score and penalty breakdown below.
        workload_spread_limit = max(1, round(average_workload * 0.25))
        soft_constraint_checks = 6
        soft_constraints_satisfied = sum([
            student_gaps == 0,
            faculty_gaps == 0,
            isolated_classes == 0,
            theory_overalloc == 0,
            theory_repeat_count == 0,
            workload_spread <= workload_spread_limit,
        ])

        penalty_breakdown = {
            "student_gap": {
                "violations": int(student_gaps),
                "total_penalty": int(student_gaps * 8),
            },
            "faculty_gap": {
                "violations": int(faculty_gaps),
                "total_penalty": int(faculty_gaps * 6),
            },
            "isolated_class": {
                "violations": int(isolated_classes),
                "total_penalty": int(isolated_classes * 5),
            },
            "theory_overalloc": {
                "violations": int(theory_overalloc),
                "total_penalty": int(theory_overalloc),
            },
            "theory_repeat_same_day": {
                "violations": int(theory_repeat_count),
                "total_penalty": int(theory_repeat_count * 500),
            },
            "faculty_workload_spread": {
                "violations": int(workload_spread),
                "limit": int(workload_spread_limit),
                "threshold_excess": int(max(0, workload_spread - workload_spread_limit)),
                "total_penalty": round(
                    min(100, (workload_spread / max(1, average_workload)) * 5),
                    2,
                ),
            },
        }

        version.summary_json = {
            "generation_time_ms": version.generation_time_ms,
            "variables_created": len(assignment_vars),
            "solver_status": version.solver_status.value,
            "cp_sat_status": status_name,
            "fallback": False,
            "generator": "cp_sat",
            "generated_entries": len(entries),
            "total_sessions": expected_entries,
            "scheduled_blocks": len(session_specs),
            "expected_entries": expected_entries,
            "faculty_count": len(faculties),
            "room_count": len(rooms),
            "group_count": len(groups),
            "hard_constraints_satisfied": hard_constraints_satisfied,
            "soft_constraints_satisfied": soft_constraints_satisfied,
            "total_soft_checks": soft_constraint_checks,
            "student_gaps": student_gaps,
            "faculty_gaps": faculty_gaps,
            "room_utilization": room_utilization,
            "faculty_utilization": faculty_utilization,
            "optimization_score": optimization_score,
            "quality_penalty": round(quality_penalty, 2),
            "theory_repeat_same_day": theory_repeat_count,
            "faculty_workload_spread": workload_spread,
            "allocation_valid": True,
            "allocation_mismatches": [],
            "consecutive_sessions": consecutive_sessions,
            "preferences_satisfied": preferences_satisfied,
            "preference_checks": preference_checks,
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
        mapped_subject_ids = {relation.subject_id for relation in self.db.query(models.FacultySubject).all()}
        unmapped_subjects = [subject.code for subject in subjects if subject.id not in mapped_subject_ids and not subject.allow_any_faculty]
        if unmapped_subjects:
            warnings.append(
                "Some subjects have no faculty expertise mapping: " + ", ".join(unmapped_subjects)
            )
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
        session_specs: Sequence[Dict[str, Any]],
    ):
        """Apply hard constraints (feasibility) to the model."""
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
            self._apply_student_max_daily(model, params, assignment_vars, group_by_id, slot_by_id, timeslots, session_specs)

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
                if key[1] == faculty_id and key[3] == slot.id:  # (spec_index, faculty, room, slot)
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
                if key[1] == faculty_id and key[3] == slot.id:  # (spec_index, faculty, room, slot)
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
                _spec_index, faculty, _room_id, time_slot = key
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
                if key[2] == room_id and key[3] == slot.id:  # (spec_index, faculty, room, slot)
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
        session_specs: Sequence[Dict[str, Any]],
    ):
        """Limit student group classes per day."""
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
                spec_index, _faculty, _room_id, time_slot = key
                if (session_specs[spec_index]["group_id"] == group_id
                        and slot_by_id[time_slot].day == day):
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
        session_specs: Sequence[Dict[str, Any]],
    ):
        """Apply soft constraints (optimization preferences) to the penalty system."""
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
            self._apply_student_free_first_pref(model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight, session_specs)

        elif constraint_type == 'STUDENT_FREE_LAST_PERIOD':
            self._apply_student_free_last_pref(model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight, session_specs)

        elif constraint_type == 'SUBJECT_MORNING_PREFERRED':
            self._apply_subject_morning_pref(model, penalty_vars, penalty_weights, penalty_names, params, assignment_vars, slot_by_id, timeslots, weight, session_specs)

        elif constraint_type == 'SUBJECT_AFTERNOON_PREFERRED':
            self._apply_subject_afternoon_pref(model, penalty_vars, penalty_weights, penalty_names, params, assignment_vars, slot_by_id, timeslots, weight, session_specs)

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
        afternoon_slots = [s for s in timeslots if s.period_index >= 4]  # Periods 4-6 are afternoon (seed slots are 1-indexed)

        for slot in afternoon_slots:
            for key, var in assignment_vars.items():
                _spec_index, fac, _room, time_slot = key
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
        morning_slots = [s for s in timeslots if s.period_index <= 3]  # Periods 1-3 are morning (seed slots are 1-indexed)

        for slot in morning_slots:
            for key, var in assignment_vars.items():
                _spec_index, fac, _room, time_slot = key
                if fac == faculty_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"faculty_afternoon_pref_{faculty_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("faculty_afternoon_pref")

    def _apply_faculty_consecutive_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, faculties, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer faculty schedules without internal empty teaching periods."""
        faculty_id = params.get('faculty_id')
        if not faculty_id:
            return

        for day in models.DayEnum:
            day_slots = sorted(
                [slot for slot in timeslots if slot.day == day],
                key=lambda slot: slot.period_index,
            )
            slots_by_period = {slot.period_index: slot for slot in day_slots}
            for period_index in sorted(slots_by_period):
                if not (period_index - 1 in slots_by_period and period_index in slots_by_period and period_index + 1 in slots_by_period):
                    continue
                prev_slot = slots_by_period[period_index - 1]
                current_slot = slots_by_period[period_index]
                next_slot = slots_by_period[period_index + 1]
                prev_vars = [v for (key, v) in assignment_vars.items() if key[1] == faculty_id and key[3] == prev_slot.id]
                current_vars = [v for (key, v) in assignment_vars.items() if key[1] == faculty_id and key[3] == current_slot.id]
                next_vars = [v for (key, v) in assignment_vars.items() if key[1] == faculty_id and key[3] == next_slot.id]
                if not prev_vars or not next_vars:
                    continue
                prev_presence = model.NewBoolVar(f"pref_fac_prev_{faculty_id}_{prev_slot.id}")
                current_presence = model.NewBoolVar(f"pref_fac_current_{faculty_id}_{current_slot.id}")
                next_presence = model.NewBoolVar(f"pref_fac_next_{faculty_id}_{next_slot.id}")
                model.Add(prev_presence == sum(prev_vars))
                model.Add(current_presence == sum(current_vars)) if current_vars else model.Add(current_presence == 0)
                model.Add(next_presence == sum(next_vars))
                gap = model.NewBoolVar(f"faculty_consecutive_gap_{faculty_id}_{current_slot.id}")
                model.Add(gap <= prev_presence)
                model.Add(gap <= next_presence)
                model.Add(gap <= 1 - current_presence)
                model.Add(gap >= prev_presence + next_presence - current_presence - 1)
                penalty_vars.append(gap)
                penalty_weights.append(weight)
                penalty_names.append("faculty_consecutive")

    def _apply_student_minimize_gaps_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight):
        """Prefer minimizing gaps for student groups (already implemented in base solver)"""
        # This is already handled by the base SOFT CONSTRAINT 1 in the main loop
        pass

    def _apply_student_free_first_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight, session_specs):
        """Prefer keeping first period free for student group"""
        group_id = params.get('group_id')
        if not group_id:
            return

        from app import models
        first_slots = [s for s in timeslots if s.period_index == 1]  # Seed slots are 1-indexed

        for slot in first_slots:
            for key, var in assignment_vars.items():
                spec_index, _fac, _room, time_slot = key
                if session_specs[spec_index]["group_id"] == group_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"student_free_first_{group_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("student_free_first")

    def _apply_student_free_last_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, groups, assignment_vars, slot_by_id, timeslots, weight, session_specs):
        """Prefer keeping last period free for student group"""
        group_id = params.get('group_id')
        if not group_id:
            return

        from app import models
        max_period = max((s.period_index for s in timeslots), default=0)
        last_slots = [s for s in timeslots if s.period_index == max_period]

        for slot in last_slots:
            for key, var in assignment_vars.items():
                spec_index, _fac, _room, time_slot = key
                if session_specs[spec_index]["group_id"] == group_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"student_free_last_{group_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("student_free_last")

    def _apply_subject_morning_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, assignment_vars, slot_by_id, timeslots, weight, session_specs):
        """Prefer subject scheduling in morning periods"""
        subject_id = params.get('subject_id')
        if not subject_id:
            return

        from app import models
        afternoon_slots = [s for s in timeslots if s.period_index >= 4]  # Periods 4-6 are afternoon (seed slots are 1-indexed)

        for slot in afternoon_slots:
            for key, var in assignment_vars.items():
                spec_index, _fac, _room, time_slot = key
                if session_specs[spec_index]["subject_id"] == subject_id and time_slot == slot.id:
                    penalty_var = model.NewBoolVar(f"subject_morning_{subject_id}_{slot.id}")
                    model.Add(penalty_var <= var)
                    penalty_vars.append(penalty_var)
                    penalty_weights.append(weight)
                    penalty_names.append("subject_morning_pref")

    def _apply_subject_afternoon_pref(self, model, penalty_vars, penalty_weights, penalty_names, params, assignment_vars, slot_by_id, timeslots, weight, session_specs):
        """Prefer subject scheduling in afternoon periods"""
        subject_id = params.get('subject_id')
        if not subject_id:
            return

        from app import models
        morning_slots = [s for s in timeslots if s.period_index <= 3]  # Periods 1-3 are morning (seed slots are 1-indexed)

        for slot in morning_slots:
            for key, var in assignment_vars.items():
                spec_index, _fac, _room, time_slot = key
                if session_specs[spec_index]["subject_id"] == subject_id and time_slot == slot.id:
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
            _spec_index, _fac, _room, time_slot = key
            slot = slot_by_id.get(time_slot)
            if slot and slot.period_index >= 5:  # Penalize later periods (seed slots run 1-6; this never fired at >6)
                penalty_var = model.NewBoolVar(f"compact_late_{_spec_index}_{time_slot}")
                model.Add(penalty_var <= var)
                penalty_vars.append(penalty_var)
                penalty_weights.append(weight // 2)
                penalty_names.append("global_compact")

    def _apply_global_minimize_faculty_gaps_pref(self, model, penalty_vars, penalty_weights, penalty_names, faculties, assignment_vars, slot_by_id, timeslots, weight):
        """Add a weighted penalty for actual internal faculty gaps."""
        for faculty in faculties:
            for day in models.DayEnum:
                day_slots = sorted(
                    [slot for slot in timeslots if slot.day == day],
                    key=lambda slot: slot.period_index,
                )
                slots_by_period = {slot.period_index: slot for slot in day_slots}
                for period_index in sorted(slots_by_period):
                    if not (period_index - 1 in slots_by_period and period_index in slots_by_period and period_index + 1 in slots_by_period):
                        continue
                    prev_slot = slots_by_period[period_index - 1]
                    current_slot = slots_by_period[period_index]
                    next_slot = slots_by_period[period_index + 1]
                    prev_vars = [v for key, v in assignment_vars.items() if key[1] == faculty.id and key[3] == prev_slot.id]
                    current_vars = [v for key, v in assignment_vars.items() if key[1] == faculty.id and key[3] == current_slot.id]
                    next_vars = [v for key, v in assignment_vars.items() if key[1] == faculty.id and key[3] == next_slot.id]
                    prev_presence = model.NewBoolVar(f"global_gap_prev_{faculty.id}_{prev_slot.id}")
                    current_presence = model.NewBoolVar(f"global_gap_current_{faculty.id}_{current_slot.id}")
                    next_presence = model.NewBoolVar(f"global_gap_next_{faculty.id}_{next_slot.id}")
                    model.Add(prev_presence == sum(prev_vars)) if prev_vars else model.Add(prev_presence == 0)
                    model.Add(current_presence == sum(current_vars)) if current_vars else model.Add(current_presence == 0)
                    model.Add(next_presence == sum(next_vars)) if next_vars else model.Add(next_presence == 0)
                    gap = model.NewBoolVar(f"global_faculty_gap_{faculty.id}_{current_slot.id}")
                    model.Add(gap <= prev_presence)
                    model.Add(gap <= next_presence)
                    model.Add(gap <= 1 - current_presence)
                    model.Add(gap >= prev_presence + next_presence - current_presence - 1)
                    penalty_vars.append(gap)
                    penalty_weights.append(max(1, weight))
                    penalty_names.append("global_faculty_gap")
