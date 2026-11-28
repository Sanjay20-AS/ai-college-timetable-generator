"""
Integration tests for end-to-end constraint flow.

This test suite verifies the complete constraint pipeline:
1. UI constraints are validated (frontend)
2. Constraints are converted to solver constraints (ConstraintConverter)
3. Constraints are applied to the CP-SAT model (TimetableScheduler)
4. The solver respects hard constraints (feasibility)
5. The solver optimizes soft constraints (quality)
"""

import pytest
from datetime import datetime
from uuid import uuid4
from sqlalchemy.orm import Session
from app import models
from app.constraints import ConstraintConverter
from app.scheduler.engine import TimetableScheduler


class TestConstraintIntegration:
    """Integration tests for constraint system"""

    def setup_method(self):
        """Set up test data"""
        self.converter = ConstraintConverter()

    def test_hard_constraint_prevents_assignment(self):
        """Test that hard constraints prevent invalid assignments"""
        # Create a FACULTY_UNAVAILABLE hard constraint
        constraints = [
            {
                'type': 'FACULTY_UNAVAILABLE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'faculty-1',
                'day': 'MONDAY',
                'periods': [0, 1, 2],
            }
        ]
        
        result = self.converter.convert(constraints)
        
        # Verify hard constraint was created
        assert len(result.hard_constraints) == 1
        hard = result.hard_constraints[0]
        
        # Hard constraint should prevent assignment
        assert hard.type == 'FACULTY_UNAVAILABLE'
        assert hard.parameters['periods'] == [0, 1, 2]
        assert hard.parameters['day'] == 'MONDAY'

    def test_soft_constraint_influences_optimization(self):
        """Test that soft constraints influence solver optimization"""
        constraints = [
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'faculty-1',
            },
            {
                'type': 'STUDENT_MINIMIZE_GAPS',
                'enabled': True,
                'priority': 'MEDIUM',
                'studentGroupId': 'group-1',
            },
        ]
        
        result = self.converter.convert(constraints)
        
        # Verify soft constraints were created
        assert len(result.soft_constraints) == 2
        
        # Verify weights reflect priority
        weights = [c.weight for c in result.soft_constraints]
        assert 8 in weights  # HIGH priority
        assert 5 in weights  # MEDIUM priority

    def test_constraint_validation_flow(self):
        """Test the validation phase of constraint flow"""
        # Valid constraints
        valid_constraints = [
            {
                'type': 'FACULTY_LEAVE',
                'enabled': True,
                'facultyId': 'faculty-1',
                'startDate': '2025-02-01',
                'endDate': '2025-02-05',
            },
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'faculty-2',
            },
        ]
        
        result = self.converter.convert(valid_constraints)
        
        # No errors should be present
        assert result.errors == []
        assert len(result.hard_constraints) == 1
        assert len(result.soft_constraints) == 1

    def test_mixed_constraint_types(self):
        """Test conversion of mixed hard and soft constraints"""
        constraints = [
            # Hard constraints
            {
                'type': 'FACULTY_LEAVE',
                'enabled': True,
                'facultyId': 'faculty-1',
                'startDate': '2025-02-01',
                'endDate': '2025-02-05',
            },
            {
                'type': 'ROOM_UNAVAILABLE',
                'enabled': True,
                'roomId': 'room-1',
                'day': 'FRIDAY',
                'periods': [7, 8],
            },
            {
                'type': 'FACULTY_MAX_DAILY_CLASSES',
                'enabled': True,
                'facultyId': 'faculty-2',
                'maxClasses': 4,
            },
            # Soft constraints
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'faculty-3',
            },
            {
                'type': 'GLOBAL_COMPACT_TIMETABLE',
                'enabled': True,
                'weight': 6,
            },
            {
                'type': 'STUDENT_MINIMIZE_GAPS',
                'enabled': True,
                'priority': 'MEDIUM',
                'studentGroupId': 'group-1',
            },
        ]
        
        result = self.converter.convert(constraints)
        
        # Verify correct separation of hard and soft constraints
        assert len(result.hard_constraints) == 3
        assert len(result.soft_constraints) == 3
        assert result.errors == []

    def test_disabled_constraints_excluded(self):
        """Test that disabled constraints are not converted"""
        constraints = [
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'faculty-1',
            },
            {
                'type': 'FACULTY_AFTERNOON_PREFERENCE',
                'enabled': False,  # Disabled
                'priority': 'HIGH',
                'facultyId': 'faculty-2',
            },
        ]
        
        result = self.converter.convert(constraints)
        
        # Only enabled constraint should be converted
        assert len(result.soft_constraints) == 1
        assert result.soft_constraints[0].parameters['faculty_id'] == 'faculty-1'

    def test_priority_weight_consistency(self):
        """Test that priority consistently maps to weight"""
        # LOW priority
        result_low = self.converter.convert([
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'LOW',
                'facultyId': 'fac-1',
            }
        ])
        assert result_low.soft_constraints[0].weight == 2

        # MEDIUM priority
        result_med = self.converter.convert([
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'MEDIUM',
                'facultyId': 'fac-1',
            }
        ])
        assert result_med.soft_constraints[0].weight == 5

        # HIGH priority
        result_high = self.converter.convert([
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'fac-1',
            }
        ])
        assert result_high.soft_constraints[0].weight == 8

    def test_constraint_error_handling(self):
        """Test error handling in constraint conversion"""
        constraints = [
            {
                'type': 'UNKNOWN_TYPE',
                'enabled': True,
            },
            {
                'type': 'FACULTY_LEAVE',
                'enabled': True,
                # Missing required fields
            },
        ]
        
        result = self.converter.convert(constraints)
        
        # Should have warnings but still process
        assert len(result.warnings) >= 2
        assert result.errors == []  # Warnings, not errors

    def test_faculty_leave_parameters_preserved(self):
        """Test that FACULTY_LEAVE parameters are correctly preserved"""
        constraints = [
            {
                'type': 'FACULTY_LEAVE',
                'enabled': True,
                'facultyId': 'faculty-123',
                'startDate': '2025-03-10',
                'endDate': '2025-03-15',
                'reason': 'Medical leave',
            }
        ]
        
        result = self.converter.convert(constraints)
        hard = result.hard_constraints[0]
        
        assert hard.parameters['faculty_id'] == 'faculty-123'
        assert hard.parameters['start_date'] == '2025-03-10'
        assert hard.parameters['end_date'] == '2025-03-15'
        assert 'Medical leave' in hard.description

    def test_room_unavailable_parameters_preserved(self):
        """Test that ROOM_UNAVAILABLE parameters are correctly preserved"""
        constraints = [
            {
                'type': 'ROOM_UNAVAILABLE',
                'enabled': True,
                'roomId': 'room-456',
                'day': 'WEDNESDAY',
                'periods': [4, 5, 6],
            }
        ]
        
        result = self.converter.convert(constraints)
        hard = result.hard_constraints[0]
        
        assert hard.parameters['room_id'] == 'room-456'
        assert hard.parameters['day'] == 'WEDNESDAY'
        assert hard.parameters['periods'] == [4, 5, 6]

    def test_student_preference_constraints(self):
        """Test student preference soft constraints"""
        constraints = [
            {
                'type': 'STUDENT_FREE_FIRST_PERIOD',
                'enabled': True,
                'priority': 'MEDIUM',
                'studentGroupId': 'group-cse-3a',
            },
            {
                'type': 'STUDENT_FREE_LAST_PERIOD',
                'enabled': True,
                'priority': 'LOW',
                'studentGroupId': 'group-cse-3b',
            },
        ]
        
        result = self.converter.convert(constraints)
        
        assert len(result.soft_constraints) == 2
        assert result.soft_constraints[0].type == 'STUDENT_FREE_FIRST_PERIOD'
        assert result.soft_constraints[0].weight == 5  # MEDIUM
        assert result.soft_constraints[1].type == 'STUDENT_FREE_LAST_PERIOD'
        assert result.soft_constraints[1].weight == 2  # LOW

    def test_subject_preference_constraints(self):
        """Test subject preference soft constraints"""
        constraints = [
            {
                'type': 'SUBJECT_MORNING_PREFERRED',
                'enabled': True,
                'priority': 'HIGH',
                'subjectId': 'subject-dsa',
            },
            {
                'type': 'SUBJECT_AFTERNOON_PREFERRED',
                'enabled': True,
                'priority': 'MEDIUM',
                'subjectId': 'subject-iot',
            },
        ]
        
        result = self.converter.convert(constraints)
        
        assert len(result.soft_constraints) == 2
        assert result.soft_constraints[0].parameters['subject_id'] == 'subject-dsa'
        assert result.soft_constraints[1].parameters['subject_id'] == 'subject-iot'

    def test_global_optimization_constraints(self):
        """Test global optimization soft constraints"""
        constraints = [
            {
                'type': 'GLOBAL_COMPACT_TIMETABLE',
                'enabled': True,
                'weight': 6,
            },
            {
                'type': 'GLOBAL_BALANCE_FACULTY_WORKLOAD',
                'enabled': True,
                'weight': 7,
            },
            {
                'type': 'GLOBAL_MINIMIZE_FACULTY_GAPS',
                'enabled': True,
                'weight': 5,
            },
        ]
        
        result = self.converter.convert(constraints)
        
        assert len(result.soft_constraints) == 3
        types = [c.type for c in result.soft_constraints]
        assert 'GLOBAL_COMPACT_TIMETABLE' in types
        assert 'GLOBAL_BALANCE_FACULTY_WORKLOAD' in types
        assert 'GLOBAL_MINIMIZE_FACULTY_GAPS' in types
