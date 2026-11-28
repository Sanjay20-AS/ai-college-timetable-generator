"""Test suite for constraint converter"""

import pytest
from app.constraints import ConstraintConverter, HardConstraint, SoftConstraint


class TestConstraintConverter:
    """Test ConstraintConverter class"""

    def test_empty_constraints(self):
        """Test conversion of empty constraint list"""
        converter = ConstraintConverter()
        result = converter.convert([])
        
        assert result.hard_constraints == []
        assert result.soft_constraints == []
        assert result.warnings == []
        assert result.errors == []

    def test_disabled_constraints_skipped(self):
        """Test that disabled constraints are skipped"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'FACULTY_LEAVE',
                'enabled': False,
                'facultyId': 'faculty-1',
                'startDate': '2025-01-15',
                'endDate': '2025-01-20',
            }
        ]
        result = converter.convert(constraints)
        
        assert result.hard_constraints == []
        assert result.soft_constraints == []

    def test_faculty_leave_hard_constraint(self):
        """Test FACULTY_LEAVE constraint conversion to hard constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'FACULTY_LEAVE',
                'enabled': True,
                'facultyId': 'faculty-1',
                'startDate': '2025-01-15',
                'endDate': '2025-01-20',
                'reason': 'Conference',
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.hard_constraints) == 1
        hard = result.hard_constraints[0]
        assert hard.type == 'FACULTY_LEAVE'
        assert hard.parameters['faculty_id'] == 'faculty-1'
        assert hard.parameters['start_date'] == '2025-01-15'
        assert hard.parameters['end_date'] == '2025-01-20'

    def test_faculty_morning_preference_soft_constraint(self):
        """Test FACULTY_MORNING_PREFERENCE conversion to soft constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'faculty-1',
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.soft_constraints) == 1
        soft = result.soft_constraints[0]
        assert soft.type == 'FACULTY_MORNING_PREFERENCE'
        assert soft.parameters['faculty_id'] == 'faculty-1'
        assert soft.weight == 8  # HIGH priority

    def test_priority_to_weight_mapping(self):
        """Test priority to weight mapping"""
        converter = ConstraintConverter()
        
        # Test LOW priority
        constraints_low = [
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'LOW',
                'facultyId': 'faculty-1',
            }
        ]
        result = converter.convert(constraints_low)
        assert result.soft_constraints[0].weight == 2

        # Test MEDIUM priority
        constraints_med = [
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'MEDIUM',
                'facultyId': 'faculty-1',
            }
        ]
        result = converter.convert(constraints_med)
        assert result.soft_constraints[0].weight == 5

        # Test HIGH priority
        constraints_high = [
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'faculty-1',
            }
        ]
        result = converter.convert(constraints_high)
        assert result.soft_constraints[0].weight == 8

    def test_faculty_unavailable_hard_constraint(self):
        """Test FACULTY_UNAVAILABLE constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'FACULTY_UNAVAILABLE',
                'enabled': True,
                'facultyId': 'faculty-1',
                'day': 'MONDAY',
                'periods': [0, 1, 2],
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.hard_constraints) == 1
        hard = result.hard_constraints[0]
        assert hard.type == 'FACULTY_UNAVAILABLE'
        assert hard.parameters['faculty_id'] == 'faculty-1'
        assert hard.parameters['day'] == 'MONDAY'
        assert hard.parameters['periods'] == [0, 1, 2]

    def test_student_minimize_gaps_soft_constraint(self):
        """Test STUDENT_MINIMIZE_GAPS soft constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'STUDENT_MINIMIZE_GAPS',
                'enabled': True,
                'priority': 'MEDIUM',
                'studentGroupId': 'group-1',
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.soft_constraints) == 1
        soft = result.soft_constraints[0]
        assert soft.type == 'STUDENT_MINIMIZE_GAPS'
        assert soft.parameters['group_id'] == 'group-1'
        assert soft.weight == 5

    def test_room_unavailable_hard_constraint(self):
        """Test ROOM_UNAVAILABLE hard constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'ROOM_UNAVAILABLE',
                'enabled': True,
                'roomId': 'room-1',
                'day': 'FRIDAY',
                'periods': [7, 8],
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.hard_constraints) == 1
        hard = result.hard_constraints[0]
        assert hard.type == 'ROOM_UNAVAILABLE'
        assert hard.parameters['room_id'] == 'room-1'

    def test_smart_classroom_hard_constraint(self):
        """Test ROOM_SMART_CLASSROOM_REQUIRED hard constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'ROOM_SMART_CLASSROOM_REQUIRED',
                'enabled': True,
                'subjectId': 'subject-1',
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.hard_constraints) == 1
        hard = result.hard_constraints[0]
        assert hard.type == 'ROOM_SMART_CLASSROOM_REQUIRED'
        assert hard.parameters['subject_id'] == 'subject-1'

    def test_multiple_constraints(self):
        """Test converting multiple constraints at once"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'FACULTY_LEAVE',
                'enabled': True,
                'facultyId': 'faculty-1',
                'startDate': '2025-01-15',
                'endDate': '2025-01-20',
            },
            {
                'type': 'FACULTY_MORNING_PREFERENCE',
                'enabled': True,
                'priority': 'HIGH',
                'facultyId': 'faculty-2',
            },
            {
                'type': 'STUDENT_MINIMIZE_GAPS',
                'enabled': True,
                'priority': 'MEDIUM',
                'studentGroupId': 'group-1',
            },
            {
                'type': 'ROOM_UNAVAILABLE',
                'enabled': True,
                'roomId': 'room-1',
                'day': 'MONDAY',
                'periods': [0, 1],
            },
        ]
        result = converter.convert(constraints)
        
        assert len(result.hard_constraints) == 2  # FACULTY_LEAVE, ROOM_UNAVAILABLE
        assert len(result.soft_constraints) == 2  # FACULTY_MORNING_PREFERENCE, STUDENT_MINIMIZE_GAPS

    def test_invalid_constraint_type_warning(self):
        """Test that unknown constraint types generate warnings"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'UNKNOWN_CONSTRAINT_TYPE',
                'enabled': True,
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.warnings) == 1
        assert 'Unknown constraint type' in result.warnings[0]

    def test_missing_required_fields_warning(self):
        """Test that missing required fields generate warnings"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'FACULTY_LEAVE',
                'enabled': True,
                # Missing facultyId, startDate, endDate
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.warnings) == 1
        assert 'missing required fields' in result.warnings[0].lower()

    def test_global_compact_soft_constraint(self):
        """Test GLOBAL_COMPACT_TIMETABLE soft constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'GLOBAL_COMPACT_TIMETABLE',
                'enabled': True,
                'weight': 5,
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.soft_constraints) == 1
        soft = result.soft_constraints[0]
        assert soft.type == 'GLOBAL_COMPACT_TIMETABLE'
        assert soft.weight == 5

    def test_global_balance_faculty_workload(self):
        """Test GLOBAL_BALANCE_FACULTY_WORKLOAD soft constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'GLOBAL_BALANCE_FACULTY_WORKLOAD',
                'enabled': True,
                'weight': 6,
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.soft_constraints) == 1
        soft = result.soft_constraints[0]
        assert soft.type == 'GLOBAL_BALANCE_FACULTY_WORKLOAD'

    def test_consecutive_constraints(self):
        """Test FACULTY_CONSECUTIVE_CLASSES soft constraint"""
        converter = ConstraintConverter()
        constraints = [
            {
                'type': 'FACULTY_CONSECUTIVE_CLASSES',
                'enabled': True,
                'priority': 'MEDIUM',
                'facultyId': 'faculty-1',
            }
        ]
        result = converter.convert(constraints)
        
        assert len(result.soft_constraints) == 1
        soft = result.soft_constraints[0]
        assert soft.type == 'FACULTY_CONSECUTIVE_CLASSES'
