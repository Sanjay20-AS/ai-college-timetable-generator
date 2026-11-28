import { describe, it, expect } from 'vitest'
import { validateConstraint, checkDuplicates, checkConflicts } from '../constraintValidator'
import type { Constraint } from '../../types/constraints'

describe('constraintValidator', () => {
  describe('validateConstraint', () => {
    it('should validate FACULTY_LEAVE with all required fields', () => {
      const constraint = {
        id: '1',
        type: 'FACULTY_LEAVE',
        enabled: true,
        priority: 'HIGH' as const,
        facultyId: 'fac-1',
        startDate: '2025-02-01',
        endDate: '2025-02-05',
        reason: 'Conference',
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors).toEqual([])
    })

    it('should fail FACULTY_LEAVE validation when facultyId is missing', () => {
      const constraint = {
        id: '1',
        type: 'FACULTY_LEAVE',
        enabled: true,
        priority: 'HIGH' as const,
        facultyId: '',
        startDate: '2025-02-01',
        endDate: '2025-02-05',
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors.length).toBeGreaterThan(0)
    })

    it('should fail FACULTY_LEAVE validation when start date is after end date', () => {
      const constraint = {
        id: '1',
        type: 'FACULTY_LEAVE',
        enabled: true,
        priority: 'HIGH' as const,
        facultyId: 'fac-1',
        startDate: '2025-02-05',
        endDate: '2025-02-01',
        reason: 'Test',
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors.length).toBeGreaterThan(0)
    })

    it('should validate FACULTY_MORNING_PREFERENCE with required fields', () => {
      const constraint = {
        id: '1',
        type: 'FACULTY_MORNING_PREFERENCE',
        enabled: true,
        priority: 'MEDIUM' as const,
        facultyId: 'fac-1',
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors).toEqual([])
    })

    it('should fail FACULTY_MORNING_PREFERENCE validation when facultyId is missing', () => {
      const constraint = {
        id: '1',
        type: 'FACULTY_MORNING_PREFERENCE',
        enabled: true,
        priority: 'MEDIUM' as const,
        facultyId: '',
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors.length).toBeGreaterThan(0)
    })

    it('should validate STUDENT_MINIMIZE_GAPS with required fields', () => {
      const constraint = {
        id: '1',
        type: 'STUDENT_MINIMIZE_GAPS',
        enabled: true,
        priority: 'HIGH' as const,
        studentGroupId: 'group-1',
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors).toEqual([])
    })

    it('should validate ROOM_UNAVAILABLE with required fields', () => {
      const constraint = {
        id: '1',
        type: 'ROOM_UNAVAILABLE',
        enabled: true,
        priority: 'HIGH' as const,
        roomId: 'room-1',
        day: 'MONDAY',
        periods: [0, 1, 2],
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors).toEqual([])
    })

    it('should validate FACULTY_UNAVAILABLE with required fields', () => {
      const constraint = {
        id: '1',
        type: 'FACULTY_UNAVAILABLE',
        enabled: true,
        priority: 'HIGH' as const,
        facultyId: 'fac-1',
        day: 'TUESDAY',
        periods: [3, 4],
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors).toEqual([])
    })

    it('should validate SUBJECT_MORNING_PREFERRED', () => {
      const constraint = {
        id: '1',
        type: 'SUBJECT_MORNING_PREFERRED',
        enabled: true,
        priority: 'MEDIUM' as const,
        subjectId: 'subj-1',
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors).toEqual([])
    })

    it('should validate GLOBAL_COMPACT_TIMETABLE', () => {
      const constraint = {
        id: '1',
        type: 'GLOBAL_COMPACT_TIMETABLE',
        enabled: true,
        priority: 'MEDIUM' as const,
        weight: 5,
      } as Constraint
      const errors = validateConstraint(constraint)
      expect(errors).toEqual([])
    })
  })

  describe('checkDuplicates', () => {
    it('should detect duplicate constraints', () => {
      const newConstraint = {
        id: '1',
        type: 'FACULTY_LEAVE',
        enabled: true,
        priority: 'HIGH' as const,
        facultyId: 'fac-1',
        startDate: '2025-02-01',
        endDate: '2025-02-05',
      } as Constraint

      const existing: Constraint[] = [
        {
          id: '2',
          type: 'FACULTY_LEAVE',
          enabled: true,
          priority: 'HIGH' as const,
          facultyId: 'fac-1',
          startDate: '2025-02-01',
          endDate: '2025-02-05',
        } as Constraint,
      ]

      const duplicates = checkDuplicates(newConstraint, existing)
      expect(duplicates.length).toBeGreaterThan(0)
    })

    it('should not flag different constraints as duplicates', () => {
      const newConstraint = {
        id: '1',
        type: 'FACULTY_LEAVE',
        enabled: true,
        priority: 'HIGH' as const,
        facultyId: 'fac-1',
        startDate: '2025-02-01',
        endDate: '2025-02-05',
      } as Constraint

      const existing: Constraint[] = [
        {
          id: '2',
          type: 'FACULTY_LEAVE',
          enabled: true,
          priority: 'HIGH' as const,
          facultyId: 'fac-2',
          startDate: '2025-02-01',
          endDate: '2025-02-05',
        } as Constraint,
      ]

      const duplicates = checkDuplicates(newConstraint, existing)
      expect(duplicates.length).toBe(0)
    })
  })

  describe('checkConflicts', () => {
    it('should detect conflict between STUDENT_FREE_FIRST_PERIOD and STUDENT_FREE_LAST_PERIOD for same group', () => {
      const newConstraint = {
        id: '1',
        type: 'STUDENT_FREE_FIRST_PERIOD',
        enabled: true,
        priority: 'HIGH' as const,
        studentGroupId: 'group-1',
      } as Constraint

      const existing: Constraint[] = [
        {
          id: '2',
          type: 'STUDENT_FREE_LAST_PERIOD',
          enabled: true,
          priority: 'HIGH' as const,
          studentGroupId: 'group-1',
        } as Constraint,
      ]

      const conflicts = checkConflicts(newConstraint, existing)
      expect(conflicts.length).toBeGreaterThan(0)
    })

    it('should not flag conflict for different groups', () => {
      const newConstraint = {
        id: '1',
        type: 'STUDENT_FREE_FIRST_PERIOD',
        enabled: true,
        priority: 'HIGH' as const,
        studentGroupId: 'group-1',
      } as Constraint

      const existing: Constraint[] = [
        {
          id: '2',
          type: 'STUDENT_FREE_LAST_PERIOD',
          enabled: true,
          priority: 'HIGH' as const,
          studentGroupId: 'group-2',
        } as Constraint,
      ]

      const conflicts = checkConflicts(newConstraint, existing)
      expect(conflicts.length).toBe(0)
    })

    it('should detect conflict between FACULTY_MORNING_PREFERENCE and FACULTY_AFTERNOON_PREFERENCE for same faculty', () => {
      const newConstraint = {
        id: '1',
        type: 'FACULTY_MORNING_PREFERENCE',
        enabled: true,
        priority: 'HIGH' as const,
        facultyId: 'fac-1',
      } as Constraint

      const existing: Constraint[] = [
        {
          id: '2',
          type: 'FACULTY_AFTERNOON_PREFERENCE',
          enabled: true,
          priority: 'HIGH' as const,
          facultyId: 'fac-1',
        } as Constraint,
      ]

      const conflicts = checkConflicts(newConstraint, existing)
      expect(conflicts.length).toBeGreaterThan(0)
    })
  })
})
