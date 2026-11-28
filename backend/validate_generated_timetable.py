#!/usr/bin/env python3
"""
Validate and score the generated timetable quality.
Measures: period allocation, faculty balance, gaps, compactness, distribution.
"""

from sqlalchemy import text
from app.database.database import SessionLocal
from app import models
from collections import defaultdict

def analyze_timetable():
    db = SessionLocal()
    try:
        # Get the latest timetable version
        latest_version = db.query(models.TimetableVersion).order_by(
            models.TimetableVersion.generated_at.desc()
        ).first()
        
        if not latest_version:
            print("❌ No timetable version found in database")
            return
        
        print(f"📋 Analyzing Timetable Version: {latest_version.id}")
        print(f"   Status: {latest_version.status}")
        print(f"   Generated: {latest_version.generated_at}")
        print(f"   Solver Status: {latest_version.solver_status}")
        print()
        
        # Load all data
        entries = db.query(models.TimetableEntry).filter(
            models.TimetableEntry.timetable_version_id == latest_version.id
        ).all()
        
        subjects = {s.id: s for s in db.query(models.Subject).all()}
        slots = {s.id: s for s in db.query(models.TimeSlot).all()}
        groups = {g.id: g for g in db.query(models.StudentGroup).all()}
        faculty = {f.id: f for f in db.query(models.Faculty).all()}
        
        print(f"📊 TIMETABLE STATISTICS")
        print(f"   Total entries: {len(entries)}")
        print(f"   Groups: {len(groups)}")
        print(f"   Faculty: {len(faculty)}")
        print(f"   Subjects: {len(subjects)}")
        print()
        
        # === QUALITY METRIC 1: Period Allocation ===
        print("🎯 PERIOD ALLOCATION ANALYSIS")
        theory_morning = 0  # P1-P3
        theory_afternoon = 0  # P5-P7
        lab_morning = 0
        lab_afternoon = 0
        p4_usage = 0  # P4 is now a valid teaching period
        
        for entry in entries:
            subject = subjects.get(entry.subject_id)
            slot = slots.get(entry.slot_id)
            if not subject or not slot:
                continue
            
            # Track P4 usage (now valid)
            if slot.period_index == 4:
                p4_usage += 1
            
            # Classify by subject type and period
            if subject.type == models.SubjectTypeEnum.THEORY:
                if slot.period_index <= 3:
                    theory_morning += 1
                elif slot.period_index >= 5:
                    theory_afternoon += 1
            elif subject.type == models.SubjectTypeEnum.LAB:
                if slot.period_index <= 3:
                    lab_morning += 1
                elif slot.period_index >= 5:
                    lab_afternoon += 1
        
        theory_total = theory_morning + theory_afternoon
        lab_total = lab_morning + lab_afternoon
        
        theory_morning_pct = (theory_morning / theory_total * 100) if theory_total > 0 else 0
        lab_afternoon_pct = (lab_afternoon / lab_total * 100) if lab_total > 0 else 0
        
        print(f"   Theory classes in morning (P1-P3): {theory_morning}/{theory_total} ({theory_morning_pct:.1f}%)")
        print(f"   Lab classes in afternoon (P5-P7): {lab_afternoon}/{lab_total} ({lab_afternoon_pct:.1f}%)")
        print(f"   ✅ Classes scheduled during P4 (valid teaching period): {p4_usage}")
        print()
        
        # === QUALITY METRIC 2: Faculty Workload Balance ===
        print("👥 FACULTY WORKLOAD BALANCE")
        faculty_workload = defaultdict(int)
        for entry in entries:
            faculty_workload[entry.faculty_id] += 1
        
        if faculty_workload:
            workloads = list(faculty_workload.values())
            avg_workload = sum(workloads) / len(workloads)
            max_workload = max(workloads)
            min_workload = min(workloads)
            spread = max_workload - min_workload
            
            print(f"   Average: {avg_workload:.1f} classes/faculty")
            print(f"   Range: {min_workload} - {max_workload} ({spread} spread)")
            balance_score = 1 - (spread / max(avg_workload * 2, 1))
            print(f"   Balance Score: {balance_score:.2f}/1.0 (0=imbalanced, 1=perfect)")
            
            for fac_id, load in sorted(faculty_workload.items(), key=lambda x: x[1], reverse=True):
                fac_name = faculty[fac_id].name if fac_id in faculty else "Unknown"
                print(f"     {fac_name}: {load} sessions")
        print()
        
        # === QUALITY METRIC 3: Student Schedule Gaps ===
        print("📅 STUDENT SCHEDULE COMPACTNESS (Gaps Analysis)")
        total_gaps = 0
        gap_details = defaultdict(int)
        
        for group_id in groups:
            for day in [d for d in models.DayEnum]:
                # Get all slots for this group on this day
                day_slots = sorted(
                    [s for s in slots.values() if s.day == day],
                    key=lambda x: x.period_index
                )
                
                day_schedule = [0] * 7  # One per period
                for entry in entries:
                    if entry.student_group_id == group_id:
                        slot = slots.get(entry.slot_id)
                        if slot and slot.day == day:
                            day_schedule[slot.period_index - 1] = 1
                
                # Count gaps (0 between 1s, excluding P4 and breaks)
                for i in range(1, len(day_schedule) - 1):
                    period_index = i + 1
                    # Skip breaks (after P2, P4, P6) and lunch (P4)
                    if period_index in [3, 4, 6]:  # Breaks
                        continue
                    if day_schedule[i - 1] and not day_schedule[i] and day_schedule[i + 1]:
                        total_gaps += 1
                        gap_details[f"{day.value}-P{period_index}"] += 1
        
        print(f"   Total gaps in all schedules: {total_gaps}")
        if total_gaps <= 10:
            print(f"   ✅ Excellent compactness (gaps ≤ 10)")
        elif total_gaps <= 20:
            print(f"   ⚠️  Good compactness (gaps ≤ 20)")
        else:
            print(f"   ⚠️  Fair compactness ({total_gaps} gaps)")
        
        if gap_details:
            print(f"   Most common gaps:")
            for slot, count in sorted(gap_details.items(), key=lambda x: x[1], reverse=True)[:5]:
                print(f"     {slot}: {count} occurrences")
        print()
        
        # === QUALITY METRIC 4: Subject Distribution ===
        print("📚 SUBJECT DISTRIBUTION ACROSS WEEK")
        subject_day_dist = defaultdict(lambda: defaultdict(int))
        
        for entry in entries:
            subject = subjects.get(entry.subject_id)
            slot = slots.get(entry.slot_id)
            if subject and slot:
                subject_day_dist[subject.code][slot.day.value] += 1
        
        same_day_repeats = 0
        for subject_code, day_counts in subject_day_dist.items():
            repeats = sum(1 for count in day_counts.values() if count > 1)
            same_day_repeats += repeats
        
        print(f"   Instances of same subject on same day: {same_day_repeats}")
        if same_day_repeats == 0:
            print(f"   ✅ Perfect distribution (no same-subject-same-day)")
        print()
        
        # === OVERALL QUALITY SCORE ===
        print("⭐ OVERALL QUALITY SCORE")
        
        scores = []
        
        # Score 1: Period allocation (target: theory 80% morning, labs 75% afternoon)
        theory_score = min(100, (theory_morning_pct / 80) * 100) if theory_morning_pct > 0 else 50
        lab_score = min(100, (lab_afternoon_pct / 75) * 100) if lab_afternoon_pct > 0 else 50
        period_score = (theory_score + lab_score) / 2
        scores.append(("Period Allocation", period_score))
        
        # Score 2: P4 usage (beneficial — should have some classes there)
        p4_score = min(100, (p4_usage / 5) * 100) if p4_usage > 0 else 0  # Target: at least 5 classes
        scores.append(("P4 Teaching Usage", p4_score))
        
        # Score 3: Faculty balance (target: spread < 20% of average)
        workload_balance_score = min(100, balance_score * 100) if 'balance_score' in locals() else 50
        scores.append(("Faculty Balance", workload_balance_score))
        
        # Score 4: Compactness (target: gaps < 10)
        gap_score = max(0, 100 - (total_gaps / 10) * 100)
        scores.append(("Compactness", gap_score))
        
        # Score 5: Subject distribution (no repeats is perfect)
        dist_score = 100 if same_day_repeats == 0 else max(0, 100 - (same_day_repeats * 5))
        scores.append(("Distribution", dist_score))
        
        print()
        overall = 0
        for name, score in scores:
            weight = 1.0  # Equal weights for now
            overall += score * weight
            status = "✅" if score >= 80 else "⚠️ " if score >= 60 else "❌"
            print(f"   {status} {name:20s}: {score:6.1f}/100")
        
        overall = overall / len(scores)
        print()
        print(f"   {'🎉' if overall >= 80 else '✅' if overall >= 70 else '⚠️ '} FINAL SCORE: {overall:.1f}/100")
        
        if overall >= 80:
            print(f"   Status: EXCELLENT - Ready for production")
        elif overall >= 70:
            print(f"   Status: GOOD - Minor improvements possible")
        else:
            print(f"   Status: FAIR - Optimization needed")
        
    finally:
        db.close()

if __name__ == "__main__":
    analyze_timetable()
