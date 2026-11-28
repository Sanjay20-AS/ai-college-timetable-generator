// Constraint validation utilities
import type { Constraint } from '../types/constraints'

export interface ValidationError {
  field: string
  message: string
}

/**
 * Validates a single constraint for data integrity and logic errors
 */
export function validateConstraint(constraint: Constraint): ValidationError[] {
  const errors: ValidationError[] = []

  // Type-specific validation
  switch (constraint.type) {
    case 'FACULTY_LEAVE':
      const facultyLeave = constraint as any
      if (!facultyLeave.facultyId) errors.push({ field: 'facultyId', message: 'Faculty is required' })
      if (!facultyLeave.startDate) errors.push({ field: 'startDate', message: 'Start date is required' })
      if (!facultyLeave.endDate) errors.push({ field: 'endDate', message: 'End date is required' })
      
      if (facultyLeave.startDate && facultyLeave.endDate) {
        const start = new Date(facultyLeave.startDate)
        const end = new Date(facultyLeave.endDate)
        if (start > end) {
          errors.push({ field: 'dateRange', message: 'Start date must be before end date' })
        }
      }
      if (!facultyLeave.reason || facultyLeave.reason.trim().length < 3) {
        errors.push({ field: 'reason', message: 'Reason must be at least 3 characters' })
      }
      break

    case 'FACULTY_UNAVAILABLE':
    case 'ROOM_UNAVAILABLE':
      const unavailable = constraint as any
      const entityId = constraint.type === 'FACULTY_UNAVAILABLE' ? unavailable.facultyId : unavailable.roomId
      const entityName = constraint.type === 'FACULTY_UNAVAILABLE' ? 'facultyId' : 'roomId'
      
      if (!entityId) errors.push({ field: entityName, message: `${entityName === 'facultyId' ? 'Faculty' : 'Room'} is required` })
      if (!unavailable.day) errors.push({ field: 'day', message: 'Day is required' })
      if (!unavailable.periods || unavailable.periods.length === 0) {
        errors.push({ field: 'periods', message: 'At least one period must be selected' })
      }
      if (unavailable.periods) {
        for (const period of unavailable.periods) {
          if (period < 1 || period > 6) {
            errors.push({ field: 'periods', message: 'Periods must be between 1 and 6' })
            break
          }
        }
      }
      break

    case 'FACULTY_PREFERRED_TIME':
      const prefTime = constraint as any
      if (!prefTime.facultyId) errors.push({ field: 'facultyId', message: 'Faculty is required' })
      if (!prefTime.morningPreferred && !prefTime.afternoonPreferred) {
        errors.push({ field: 'timePreference', message: 'At least one time preference must be selected' })
      }
      break

    case 'FACULTY_MAX_DAILY_CLASSES':
    case 'STUDENT_MAX_CLASSES_PER_DAY':
      const maxDaily = constraint as any
      const maxDailyId = constraint.type === 'FACULTY_MAX_DAILY_CLASSES' ? maxDaily.facultyId : maxDaily.studentGroupId
      if (!maxDailyId) {
        const entityType = constraint.type === 'FACULTY_MAX_DAILY_CLASSES' ? 'Faculty' : 'Student Group'
        errors.push({ field: 'entity', message: `${entityType} is required` })
      }
      if (!maxDaily.maxClasses || maxDaily.maxClasses < 1 || maxDaily.maxClasses > 10) {
        errors.push({ field: 'maxClasses', message: 'Max classes must be between 1 and 10' })
      }
      break

    case 'FACULTY_MORNING_PREFERENCE':
    case 'FACULTY_AFTERNOON_PREFERENCE':
    case 'FACULTY_CONSECUTIVE_CLASSES':
      const facConstraint = constraint as any
      if (!facConstraint.facultyId) errors.push({ field: 'facultyId', message: 'Faculty is required' })
      break

    case 'ROOM_PREFERRED':
      const roomPref = constraint as any
      if (!roomPref.subjectId) errors.push({ field: 'subjectId', message: 'Subject is required' })
      if (!roomPref.roomId) errors.push({ field: 'roomId', message: 'Room is required' })
      break

    case 'ROOM_SMART_CLASSROOM_REQUIRED':
    case 'SUBJECT_MORNING_PREFERRED':
    case 'SUBJECT_AFTERNOON_PREFERRED':
    case 'SUBJECT_CONSECUTIVE_LAB_REQUIRED':
    case 'SUBJECT_CONSECUTIVE_THEORY_PREFERRED':
      const subjConstraint = constraint as any
      if (!subjConstraint.subjectId) errors.push({ field: 'subjectId', message: 'Subject is required' })
      break

    case 'STUDENT_MINIMIZE_GAPS':
    case 'STUDENT_FREE_FIRST_PERIOD':
    case 'STUDENT_FREE_LAST_PERIOD':
      const studentConstraint = constraint as any
      if (!studentConstraint.studentGroupId) errors.push({ field: 'studentGroupId', message: 'Student group is required' })
      break

    case 'GLOBAL_COMPACT_TIMETABLE':
    case 'GLOBAL_BALANCE_FACULTY_WORKLOAD':
    case 'GLOBAL_BALANCE_STUDENT_WORKLOAD':
    case 'GLOBAL_MINIMIZE_FACULTY_GAPS':
    case 'GLOBAL_MINIMIZE_ROOM_CHANGES':
      const globalConstraint = constraint as any
      if (globalConstraint.weight < 1 || globalConstraint.weight > 10) {
        errors.push({ field: 'weight', message: 'Weight must be between 1 and 10' })
      }
      break

    case 'ROOM_DEPARTMENT_ONLY':
      const deptConstraint = constraint as any
      if (!deptConstraint.departmentId) errors.push({ field: 'departmentId', message: 'Department is required' })
      break
  }

  return errors
}

/**
 * Checks for duplicate constraints
 */
export function checkDuplicates(newConstraint: Constraint, existingConstraints: Constraint[]): ValidationError[] {
  const errors: ValidationError[] = []

  for (const existing of existingConstraints) {
    if (existing.id === newConstraint.id) continue // Skip self when updating

    if (existing.type !== newConstraint.type) continue // Different types can't be duplicates

    let isDuplicate = false

    switch (newConstraint.type) {
      case 'FACULTY_LEAVE':
        const fl1 = newConstraint as any
        const fl2 = existing as any
        if (fl1.facultyId === fl2.facultyId && fl1.startDate === fl2.startDate && fl1.endDate === fl2.endDate) {
          isDuplicate = true
        }
        break

      case 'FACULTY_UNAVAILABLE':
      case 'ROOM_UNAVAILABLE':
        const fu1 = newConstraint as any
        const fu2 = existing as any
        const id1 = newConstraint.type === 'FACULTY_UNAVAILABLE' ? fu1.facultyId : fu1.roomId
        const id2 = newConstraint.type === 'FACULTY_UNAVAILABLE' ? fu2.facultyId : fu2.roomId
        const day1 = fu1.day
        const day2 = fu2.day
        const periods1 = fu1.periods?.sort((a: number, b: number) => a - b).join(',')
        const periods2 = fu2.periods?.sort((a: number, b: number) => a - b).join(',')
        
        if (id1 === id2 && day1 === day2 && periods1 === periods2) {
          isDuplicate = true
        }
        break

      case 'FACULTY_PREFERRED_TIME':
      case 'FACULTY_MORNING_PREFERENCE':
      case 'FACULTY_AFTERNOON_PREFERENCE':
      case 'FACULTY_CONSECUTIVE_CLASSES':
        const fp1 = newConstraint as any
        const fp2 = existing as any
        if (fp1.facultyId === fp2.facultyId) {
          isDuplicate = true
        }
        break

      case 'FACULTY_MAX_DAILY_CLASSES':
        const fm1 = newConstraint as any
        const fm2 = existing as any
        if (fm1.facultyId === fm2.facultyId) {
          isDuplicate = true
        }
        break

      case 'ROOM_PREFERRED':
        const rp1 = newConstraint as any
        const rp2 = existing as any
        if (rp1.subjectId === rp2.subjectId && rp1.roomId === rp2.roomId) {
          isDuplicate = true
        }
        break

      case 'ROOM_SMART_CLASSROOM_REQUIRED':
      case 'SUBJECT_MORNING_PREFERRED':
      case 'SUBJECT_AFTERNOON_PREFERRED':
      case 'SUBJECT_CONSECUTIVE_LAB_REQUIRED':
      case 'SUBJECT_CONSECUTIVE_THEORY_PREFERRED':
        const sp1 = newConstraint as any
        const sp2 = existing as any
        if (sp1.subjectId === sp2.subjectId) {
          isDuplicate = true
        }
        break

      case 'STUDENT_MINIMIZE_GAPS':
      case 'STUDENT_FREE_FIRST_PERIOD':
      case 'STUDENT_FREE_LAST_PERIOD':
        const sm1 = newConstraint as any
        const sm2 = existing as any
        if (sm1.studentGroupId === sm2.studentGroupId) {
          isDuplicate = true
        }
        break

      case 'STUDENT_MAX_CLASSES_PER_DAY':
        const smc1 = newConstraint as any
        const smc2 = existing as any
        if (smc1.studentGroupId === smc2.studentGroupId) {
          isDuplicate = true
        }
        break

      case 'GLOBAL_COMPACT_TIMETABLE':
      case 'GLOBAL_BALANCE_FACULTY_WORKLOAD':
      case 'GLOBAL_BALANCE_STUDENT_WORKLOAD':
      case 'GLOBAL_MINIMIZE_FACULTY_GAPS':
      case 'GLOBAL_MINIMIZE_ROOM_CHANGES':
        // Only one of each global constraint type allowed
        isDuplicate = true
        break

      case 'ROOM_DEPARTMENT_ONLY':
        const rd1 = newConstraint as any
        const rd2 = existing as any
        if (rd1.departmentId === rd2.departmentId) {
          isDuplicate = true
        }
        break
    }

    if (isDuplicate) {
      errors.push({
        field: 'duplicate',
        message: `This constraint already exists. Please modify or delete the existing one instead.`,
      })
      break
    }
  }

  return errors
}

/**
 * Detects conflicting constraints that may cause infeasibility
 */
export function checkConflicts(newConstraint: Constraint, existingConstraints: Constraint[]): ValidationError[] {
  const errors: ValidationError[] = []

  // Faculty leave on same day as faculty unavailable for same faculty
  if (newConstraint.type === 'FACULTY_LEAVE') {
    const leave = newConstraint as any
    const conflicting = existingConstraints.filter((c) => {
      if (c.type !== 'FACULTY_UNAVAILABLE' && c.type !== 'FACULTY_MORNING_PREFERENCE' && c.type !== 'FACULTY_AFTERNOON_PREFERENCE') {
        return false
      }
      const other = c as any
      if (other.facultyId !== leave.facultyId) return false
      
      if (c.type === 'FACULTY_UNAVAILABLE') {
        // Check if date range overlaps with unavailable date
        const startDate = new Date(leave.startDate)
        const endDate = new Date(leave.endDate)
        // This is a warning, not a hard conflict
        return true
      }
      return false
    })

    if (conflicting.length > 0) {
      errors.push({
        field: 'conflict',
        message: `Warning: This faculty has conflicting constraints during the same period. The solver will prioritize harder constraints.`,
      })
    }
  }

  // Free first period and free last period both enabled for same group
  if (newConstraint.type === 'STUDENT_FREE_FIRST_PERIOD') {
    const first = newConstraint as any
    const hasLast = existingConstraints.some(
      (c) => c.type === 'STUDENT_FREE_LAST_PERIOD' && (c as any).studentGroupId === first.studentGroupId
    )
    if (hasLast) {
      errors.push({
        field: 'conflict',
        message: `Warning: This group will have both first and last periods free, which may reduce timetable flexibility.`,
      })
    }
  }

  if (newConstraint.type === 'STUDENT_FREE_LAST_PERIOD') {
    const last = newConstraint as any
    const hasFirst = existingConstraints.some(
      (c) => c.type === 'STUDENT_FREE_FIRST_PERIOD' && (c as any).studentGroupId === last.studentGroupId
    )
    if (hasFirst) {
      errors.push({
        field: 'conflict',
        message: `Warning: This group will have both first and last periods free, which may reduce timetable flexibility.`,
      })
    }
  }

  // Subject morning preference but all rooms only available afternoon
  // This would require room data to check - skip for now as it's complex

  return errors
}

/**
 * Full validation including all checks
 */
export function validateConstraintComplete(
  newConstraint: Constraint,
  existingConstraints: Constraint[]
): {
  valid: boolean
  errors: ValidationError[]
  warnings: ValidationError[]
} {
  const errors = validateConstraint(newConstraint)
  const duplicateErrors = checkDuplicates(newConstraint, existingConstraints)
  const conflictWarnings = checkConflicts(newConstraint, existingConstraints)

  const allErrors = [...errors, ...duplicateErrors]
  const hasWarnings = conflictWarnings.length > 0

  return {
    valid: allErrors.length === 0,
    errors: allErrors,
    warnings: hasWarnings ? conflictWarnings : [],
  }
}
