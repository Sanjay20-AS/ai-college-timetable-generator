"""
OPTIMIZED SLOT-BASED CP-SAT MODEL WITH ATOMIC LAB BLOCKS AND DISTRIBUTION BALANCING

Architecture:
- Each slot is independently assigned a (subject, faculty, room) tuple
- Lab blocks are atomic: single variable represents both P5 and P6 together
- AddExactlyOne constraint per (group, day, period) ensures 100% packing
- Subject quotas enforced via weekly sum constraints
- Day-wise distribution penalties encourage balanced schedule

Key optimization: Atomic lab blocks guarantee continuity structurally.
Distribution penalties prevent clustering of subjects on specific days.
"""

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
    """Optimized slot-based CP-SAT model with atomic lab blocks and distribution balancing."""

    def __init__(self, db: Session):
        self.db = db

    def generate_timetable(
        self,
        timeout_seconds: int = 180,
        fixed_version_id: Optional[UUID] = None,
        locked_entry_ids: Optional[Sequence[UUID]] = None,
        affected_faculty_ids: Optional[Sequence[UUID]] = None,
        ui_constraints: Optional[List[Dict[str, Any]]] = None,
    ) -> SolverResult:
        """Generate optimized 100% packed timetable with balanced distribution."""
        
        # Load data
        faculties = self.db.query(models.Faculty).all()
        subjects = self.db.query(models.Subject).all()
        rooms = self.db.query(models.Room).all()
        groups = self.db.query(models.StudentGroup).all()
        timeslots = self.db.query(models.TimeSlot).all()
        faculty_subjects = self.db.query(models.FacultySubject).all()
        group_subjects = self.db.query(models.StudentGroupSubject).all()

        # Build lookup dicts
        subject_by_id = {s.id: s for s in subjects}
        faculty_by_id = {f.id: f for f in faculties}
        room_by_id = {r.id: r for r in rooms}
        group_by_id = {g.id: g for g in groups}
        slot_by_id = {s.id: s for s in timeslots}
        
        # Build eligibility maps
        eligible_faculty_by_subject = defaultdict(list)
        for relation in faculty_subjects:
            eligible_faculty_by_subject[relation.subject_id].append(relation.faculty_id)
        
        subjects_by_group = defaultdict(list)
        for relation in group_subjects:
            subjects_by_group[relation.student_group_id].append(relation.subject_id)

        # Group timeslots by (day, period)
        slots_by_day_period: Dict[Tuple[models.DayEnum, int], models.TimeSlot] = {
            (s.day, s.period_index): s for s in timeslots
        }

        # CP-SAT MODEL SETUP
        model = cp_model.CpModel()
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = timeout_seconds
        solver.parameters.num_search_workers = 8
        solver.parameters.log_search_progress = False
        
        # Performance optimization: Enable aggressive search pruning
        solver.parameters.linearization_level = 2  # More aggressive linearization
        solver.parameters.cp_model_presolve = True
        solver.parameters.symmetry_level = 2  # Detect and break symmetries

        diagnostics = SolverDiagnostics(blockers=[], warnings=[], passed=[])
        assignment_vars: Dict[Tuple, cp_model.IntVar] = {}
        
        # Pre-filter feasible (subject, faculty, room) combos with optimization
        print("Filtering feasible subject-faculty-room combinations...")
        
        feasible_combos = defaultdict(list)
        
        for group in groups:
            for subject_id in subjects_by_group.get(group.id, []):
                subject = subject_by_id[subject_id]
                
                eligible_faculty = eligible_faculty_by_subject.get(subject_id, [])
                if not eligible_faculty and not subject.allow_any_faculty:
                    diagnostics.blockers.append(
                        f"Subject {subject.code} has no eligible faculty for {group.name}"
                    )
                    continue
                
                # OPTIMIZATION: Limit faculty choices when allow_any_faculty is true
                if subject.allow_any_faculty:
                    # If no specific faculty assigned, use all faculty but prioritize those with expertise
                    # This balances feasibility with performance
                    eligible_faculty = [f.id for f in faculties]
                
                # OPTIMIZATION: Limit room choices to reduce combinations
                eligible_rooms = [r for r in rooms if r.capacity >= group.size and r.type == subject.requires_room_type]
                if not eligible_rooms:
                    diagnostics.blockers.append(
                        f"No room with type {subject.requires_room_type} large enough for {group.name} ({group.size} students)"
                    )
                    continue
                
                # Limit to top 4 rooms to reduce variable count while maintaining feasibility
                eligible_rooms = eligible_rooms[:4]
                
                for fac_id in eligible_faculty:
                    for room in eligible_rooms:
                        feasible_combos[(subject_id, group.id)].append((fac_id, room.id))

        if diagnostics.blockers:
            return SolverResult(
                status=models.SolverStatusEnum.INFEASIBLE,
                version=None,
                conflict_report=self._diagnostics_payload(diagnostics),
                summary={"generated": 0, "solver_status": "INFEASIBLE"},
                trace_by_entry={},
            )

        print(f"Feasible combos: {len(feasible_combos)}")

        # CREATE SLOT ASSIGNMENT VARIABLES (with atomic lab and project blocks)
        print("Creating slot assignment variables...")
        slot_assignment_count = 0
        atomic_block_vars = {}  # Track atomic block variables separately
        
        for group in groups:
            for day in models.DayEnum:
                # First, create atomic LAB BLOCK variables (P5-P6 together)
                for subject_id in subjects_by_group.get(group.id, []):
                    if (subject_id, group.id) not in feasible_combos:
                        continue
                    
                    subject = subject_by_id[subject_id]
                    
                    if subject.type == models.SubjectTypeEnum.LAB:
                        # Create ONE variable that represents BOTH P5 and P6
                        for fac_id, room_id in feasible_combos[(subject_id, group.id)]:
                            faculty = faculty_by_id[fac_id]
                            
                            slot_p5 = slots_by_day_period.get((day, 5))
                            slot_p6 = slots_by_day_period.get((day, 6))
                            
                            if slot_p5 and slot_p6:
                                # Check faculty availability for BOTH periods
                                if (slot_p5.id in (faculty.unavailable_slots or []) or 
                                    slot_p6.id in (faculty.unavailable_slots or [])):
                                    continue
                                
                                # Create single variable for the P5-P6 block
                                var = model.NewBoolVar(
                                    f"LAB_s{str(subject_id)[:6]}_f{str(fac_id)[:6]}_r{str(room_id)[:6]}_"
                                    f"g{str(group.id)[:6]}_d{day.value}_P5P6"
                                )
                                
                                # Store BOTH P5 and P6 keys pointing to the SAME variable
                                key_p5 = (subject_id, fac_id, room_id, group.id, day, 5)
                                key_p6 = (subject_id, fac_id, room_id, group.id, day, 6)
                                assignment_vars[key_p5] = var
                                assignment_vars[key_p6] = var
                                atomic_block_vars[key_p5] = True
                                atomic_block_vars[key_p6] = True
                                
                                slot_assignment_count += 1  # Count as 1 block, not 2 periods
                
                # Second, create atomic PROJ/CAPSTONE BLOCK variables (P6-P7 together)
                for subject_id in subjects_by_group.get(group.id, []):
                    if (subject_id, group.id) not in feasible_combos:
                        continue
                    
                    subject = subject_by_id[subject_id]
                    
                    # Mini Project and Capstone subjects have PROJ or CAPSTONE in their code
                    if "PROJ" in subject.code or "CAPSTONE" in subject.code:
                        # Create ONE variable that represents BOTH P6 and P7
                        for fac_id, room_id in feasible_combos[(subject_id, group.id)]:
                            faculty = faculty_by_id[fac_id]
                            
                            slot_p6 = slots_by_day_period.get((day, 6))
                            slot_p7 = slots_by_day_period.get((day, 7))
                            
                            if slot_p6 and slot_p7:
                                # Check faculty availability for BOTH periods
                                if (slot_p6.id in (faculty.unavailable_slots or []) or 
                                    slot_p7.id in (faculty.unavailable_slots or [])):
                                    continue
                                
                                # Create single variable for the P6-P7 block
                                var = model.NewBoolVar(
                                    f"PROJ_s{str(subject_id)[:6]}_f{str(fac_id)[:6]}_r{str(room_id)[:6]}_"
                                    f"g{str(group.id)[:6]}_d{day.value}_P6P7"
                                )
                                
                                # Store BOTH P6 and P7 keys pointing to the SAME variable
                                key_p6 = (subject_id, fac_id, room_id, group.id, day, 6)
                                key_p7 = (subject_id, fac_id, room_id, group.id, day, 7)
                                assignment_vars[key_p6] = var
                                assignment_vars[key_p7] = var
                                atomic_block_vars[key_p6] = True
                                atomic_block_vars[key_p7] = True
                                
                                slot_assignment_count += 1  # Count as 1 block, not 2 periods
                
                # Then, create regular variables for non-atomic-block periods
                for period in range(1, 8):
                    slot = slots_by_day_period.get((day, period))
                    if slot is None:
                        continue
                    
                    slot_vars = []
                    
                    for subject_id in subjects_by_group.get(group.id, []):
                        if (subject_id, group.id) not in feasible_combos:
                            continue
                        
                        subject = subject_by_id[subject_id]
                        
                        # Skip lab subjects at P5-P6 (already created as atomic blocks)
                        if subject.type == models.SubjectTypeEnum.LAB:
                            if period in (5, 6):
                                # Add the pre-created lab block variable to this slot's choices
                                for fac_id, room_id in feasible_combos[(subject_id, group.id)]:
                                    key = (subject_id, fac_id, room_id, group.id, day, period)
                                    if key in assignment_vars:
                                        slot_vars.append(assignment_vars[key])
                                continue
                            else:
                                continue  # Labs can't be at other periods
                        
                        # Skip PROJ/CAPSTONE subjects at P6-P7 (already created as atomic blocks)
                        if "PROJ" in subject.code or "CAPSTONE" in subject.code:
                            if period in (6, 7):
                                # Add the pre-created project block variable to this slot's choices
                                for fac_id, room_id in feasible_combos[(subject_id, group.id)]:
                                    key = (subject_id, fac_id, room_id, group.id, day, period)
                                    if key in assignment_vars:
                                        slot_vars.append(assignment_vars[key])
                                continue
                            else:
                                continue  # Projects/Capstone can only be at P6-P7
                        
                        # REMOVED: APT timing constraint - now flexible across all periods
                        # APT can now be scheduled at any period
                        
                        for fac_id, room_id in feasible_combos[(subject_id, group.id)]:
                            faculty = faculty_by_id[fac_id]
                            
                            if slot.id in (faculty.unavailable_slots or []):
                                continue
                            
                            var = model.NewBoolVar(
                                f"s{str(subject_id)[:6]}_f{str(fac_id)[:6]}_r{str(room_id)[:6]}_"
                                f"g{str(group.id)[:6]}_d{day.value}_p{period}"
                            )
                            assignment_vars[(subject_id, fac_id, room_id, group.id, day, period)] = var
                            slot_vars.append(var)
                            slot_assignment_count += 1
                    
                    if not slot_vars:
                        diagnostics.blockers.append(
                            f"No assignments possible for {group.name} {day.value} period {period}"
                        )
                        continue
                    
                    model.AddExactlyOne(slot_vars)

        if diagnostics.blockers:
            return SolverResult(
                status=models.SolverStatusEnum.INFEASIBLE,
                version=None,
                conflict_report=self._diagnostics_payload(diagnostics),
                summary={"generated": 0, "solver_status": "INFEASIBLE"},
                trace_by_entry={},
            )

        print(f"Created {slot_assignment_count} slot assignment variables")

        # CONSTRAINT: Subject quotas (handle atomic blocks correctly)
        print("Adding subject quota constraints...")
        
        for group in groups:
            for subject_id in subjects_by_group.get(group.id, []):
                subject = subject_by_id[subject_id]
                
                subject_vars = [v for (s, f, r, g, d, p), v in assignment_vars.items()
                               if s == subject_id and g == group.id]
                
                if subject_vars:
                    # For lab subjects, each variable represents 2 periods (P5+P6)
                    # For PROJ/CAPSTONE subjects, each variable represents 2 periods (P6+P7)
                    # So we need to count unique variables only
                    if subject.type == models.SubjectTypeEnum.LAB or "PROJ" in subject.code or "CAPSTONE" in subject.code:
                        unique_vars = list(set(subject_vars))  # Remove duplicates (atomic blocks share same var)
                        model.Add(sum(unique_vars) == subject.sessions_per_week // 2)  # Each block = 2 sessions
                    else:
                        model.Add(sum(subject_vars) == subject.sessions_per_week)

        # HARD CONSTRAINTS: Faculty and room no double-booking
        print("Adding no-double-booking constraints...")
        
        for faculty in faculties:
            for day in models.DayEnum:
                for period in range(1, 8):
                    faculty_vars = [v for (s, f, r, g, d, p), v in assignment_vars.items()
                                   if f == faculty.id and d == day and p == period]
                    if faculty_vars:
                        model.AddAtMostOne(faculty_vars)
        
        for room in rooms:
            for day in models.DayEnum:
                for period in range(1, 8):
                    room_vars = [v for (s, f, r, g, d, p), v in assignment_vars.items()
                                if r == room.id and d == day and p == period]
                    if room_vars:
                        model.AddAtMostOne(room_vars)
        
        # HARD CONSTRAINT: Maximum ONE session per subject per day (dispersion)
        print("Adding subject dispersion constraints (max 1 session per subject per day)...")
        dispersion_constraints = 0
        
        for group in groups:
            for subject_id in subjects_by_group.get(group.id, []):
                subject = subject_by_id[subject_id]
                
                for day in models.DayEnum:
                    # Get all variables for this subject on this day
                    day_subject_vars = [v for (s, f, r, g, d, p), v in assignment_vars.items()
                                       if s == subject_id and g == group.id and d == day]
                    
                    if day_subject_vars:
                        # For atomic blocks (LAB/PROJ/CAPSTONE), remove duplicates as they share variables
                        if subject.type == models.SubjectTypeEnum.LAB or "PROJ" in subject.code or "CAPSTONE" in subject.code:
                            # For atomic blocks, the same variable appears twice (e.g., P5 and P6)
                            # We want to allow the block (1 unique variable) but not multiple blocks
                            unique_day_vars = list(set(day_subject_vars))
                            # Allow at most 1 block per day (which represents 2 periods)
                            model.Add(sum(unique_day_vars) <= 1)
                            dispersion_constraints += 1
                        else:
                            # For regular subjects, allow at most 1 session per day
                            model.Add(sum(day_subject_vars) <= 1)
                            dispersion_constraints += 1
        
        print(f"Added {dispersion_constraints} subject dispersion constraints")

        # Block continuity is INHERENTLY ENFORCED via atomic block variables
        # (LAB: P5 and P6 share same variable, PROJ/CAPSTONE: P6 and P7 share same variable)
        print("Atomic block continuity: INHERENT (LAB P5-P6, PROJ/CAPSTONE P6-P7)")

        # SOFT OPTIMIZATION: Simplified for performance
        # Calculate realistic faculty load based on total slots needed across all groups
        total_needed_slots = sum(
            sum(subject_by_id[sid].sessions_per_week for sid in subjects_by_group.get(g.id, []))
            for g in groups
        )
        target_faculty_load = (total_needed_slots // len(faculties)) if faculties else 7
        max_per_faculty = target_faculty_load + 6  # Allow buffer for uneven distribution
        
        print(f"Faculty load limits: Total={total_needed_slots}, Target~{target_faculty_load}, Max per faculty={max_per_faculty}")
        
        # HARD constraint: Faculty workload limits (simplified - no soft penalties)
        for faculty in faculties:
            faculty_vars = [v for (s, f, r, g, d, p), v in assignment_vars.items() if f == faculty.id]
            if faculty_vars:
                model.Add(sum(faculty_vars) <= max_per_faculty)
        
        # Minimum faculty involvement (hard constraint)
        faculty_teaching = {}
        for faculty in faculties:
            faculty_vars = [v for (s, f, r, g, d, p), v in assignment_vars.items() if f == faculty.id]
            if faculty_vars:
                faculty_teaches = model.NewBoolVar(f"teaches_{str(faculty.id)[:4]}")
                faculty_teaching[faculty.id] = faculty_teaches
                model.AddMaxEquality(faculty_teaches, faculty_vars)
        
        if len(faculty_teaching) >= 6:
            model.Add(sum(faculty_teaching.values()) >= 6)
            print("Added constraint: at least 6 faculty must teach")
        
        # OPTIMIZATION: Simplified soft penalties - only basic balance
        penalty_expr_terms = []
        
        # Simplified day-wise distribution penalty (lightweight)
        print("Adding simplified distribution penalties...")
        target_per_day = 7  # 42 slots / 6 days = 7 slots per day ideally
        
        for group in groups:
            for day in models.DayEnum:
                day_vars = [v for (s, f, r, g, d, p), v in assignment_vars.items() 
                           if g == group.id and d == day]
                
                if day_vars:
                    # Remove atomic block duplicates
                    day_unique_vars = list(set(day_vars))
                    day_load = sum(day_unique_vars)
                    
                    # Simple penalty for large deviation (>2 from target)
                    day_deviation = model.NewIntVar(0, 42, f"day_dev_{group.name[:2]}_{day.value[:3]}")
                    model.AddAbsEquality(day_deviation, day_load - target_per_day)
                    penalty_expr_terms.append(10 * day_deviation)  # Reduced weight for speed
        
        # Minimize soft penalties if any exist
        if penalty_expr_terms:
            model.Minimize(sum(penalty_expr_terms))
            print(f"Added simplified soft penalties for balanced distribution")

        # SOLVE
        print(f"Solving with {len(assignment_vars)} variables...")
        status = solver.Solve(model)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            diagnostics.blockers.append(f"CP-SAT solver status: {status}")
            return SolverResult(
                status=models.SolverStatusEnum.INFEASIBLE,
                version=None,
                conflict_report=self._diagnostics_payload(diagnostics),
                summary={"generated": 0, "solver_status": str(status)},
                trace_by_entry={},
            )

        # EXTRACT AND SAVE SOLUTION
        print("Extracting solution...")
        
        timetable_version = models.TimetableVersion(
            status=models.TimetableStatusEnum.DRAFT,
            solver_status=models.SolverStatusEnum.FEASIBLE if status == cp_model.FEASIBLE else models.SolverStatusEnum.OPTIMAL,
        )
        self.db.add(timetable_version)
        self.db.flush()

        entries = []
        for (subj_id, fac_id, room_id, group_id, day, period), var in assignment_vars.items():
            if solver.Value(var):
                slot = slots_by_day_period.get((day, period))
                if slot:
                    entry = models.TimetableEntry(
                        timetable_version_id=timetable_version.id,
                        faculty_id=fac_id,
                        room_id=room_id,
                        student_group_id=group_id,
                        subject_id=subj_id,
                        slot_id=slot.id,
                    )
                    entries.append(entry)

        self.db.add_all(entries)
        self.db.commit()

        diagnostics.passed.append(f"Generated optimized timetable with {len(entries)} entries")
        
        return SolverResult(
            status=models.SolverStatusEnum.FEASIBLE if status == cp_model.FEASIBLE else models.SolverStatusEnum.OPTIMAL,
            version=timetable_version,
            conflict_report=self._diagnostics_payload(diagnostics),
            summary={
                "generated": len(entries),
                "solver_status": "FEASIBLE" if status == cp_model.FEASIBLE else "OPTIMAL",
                "variables": len(assignment_vars),
            },
            trace_by_entry={},
        )

    def _diagnostics_payload(self, diagnostics: SolverDiagnostics) -> Dict[str, Any]:
        return {
            "passed": diagnostics.passed,
            "warnings": diagnostics.warnings,
            "blockers": diagnostics.blockers,
            "ready_to_generate": len(diagnostics.blockers) == 0,
        }
