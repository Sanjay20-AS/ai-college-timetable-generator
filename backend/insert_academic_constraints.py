#!/usr/bin/env python3
"""Script to insert academic constraints code into engine.py"""

insert_point = 483  # After blank line before SOFT CONSTRAINT 1

new_code = '''        # ========== APPLY ACADEMIC SCHEDULING CONSTRAINTS ==========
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

'''

# Read the file
with open('app/scheduler/engine.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Insert the new code
lines.insert(insert_point, new_code)

# Write back
with open('app/scheduler/engine.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print(f"Successfully inserted academic constraints code at line {insert_point}")
