// Structured constraint type definitions for the constraint-driven solver

export type ConstraintCategory = 'FACULTY' | 'ROOM' | 'STUDENT' | 'SUBJECT' | 'GLOBAL'

export type ConstraintType =
  // Faculty Constraints
  | 'FACULTY_LEAVE'
  | 'FACULTY_UNAVAILABLE'
  | 'FACULTY_PREFERRED_TIME'
  | 'FACULTY_MAX_DAILY_CLASSES'
  | 'FACULTY_MORNING_PREFERENCE'
  | 'FACULTY_AFTERNOON_PREFERENCE'
  | 'FACULTY_CONSECUTIVE_CLASSES'
  // Room Constraints
  | 'ROOM_UNAVAILABLE'
  | 'ROOM_PREFERRED'
  | 'ROOM_SMART_CLASSROOM_REQUIRED'
  | 'ROOM_DEPARTMENT_ONLY'
  // Student Constraints
  | 'STUDENT_MINIMIZE_GAPS'
  | 'STUDENT_MAX_CLASSES_PER_DAY'
  | 'STUDENT_FREE_FIRST_PERIOD'
  | 'STUDENT_FREE_LAST_PERIOD'
  // Subject Constraints
  | 'SUBJECT_MORNING_PREFERRED'
  | 'SUBJECT_AFTERNOON_PREFERRED'
  | 'SUBJECT_CONSECUTIVE_LAB_REQUIRED'
  | 'SUBJECT_CONSECUTIVE_THEORY_PREFERRED'
  // Global Optimization
  | 'GLOBAL_COMPACT_TIMETABLE'
  | 'GLOBAL_BALANCE_FACULTY_WORKLOAD'
  | 'GLOBAL_BALANCE_STUDENT_WORKLOAD'
  | 'GLOBAL_MINIMIZE_FACULTY_GAPS'
  | 'GLOBAL_MINIMIZE_ROOM_CHANGES'

export type Priority = 'LOW' | 'MEDIUM' | 'HIGH'
export type DayOfWeek = 'MON' | 'TUE' | 'WED' | 'THU' | 'FRI' | 'SAT'

// Base constraint interface
export interface BaseConstraint {
  id: string
  type: ConstraintType
  category: ConstraintCategory
  priority: Priority
  enabled: boolean
  createdAt: Date
  reason?: string
}

// Faculty Leave: Faculty cannot teach (personal leave, sick leave, etc.)
export interface FacultyLeaveConstraint extends BaseConstraint {
  type: 'FACULTY_LEAVE'
  facultyId: string
  startDate: string
  endDate: string
  reason: string
}

// Faculty Unavailable: Faculty cannot teach specific day/periods (meeting, office hours, etc.)
export interface FacultyUnavailableConstraint extends BaseConstraint {
  type: 'FACULTY_UNAVAILABLE'
  facultyId: string
  day: DayOfWeek
  periods: number[]
  reason?: string
}

// Faculty Preferred Time: Faculty prefers to teach at certain times
export interface FacultyPreferredTimeConstraint extends BaseConstraint {
  type: 'FACULTY_PREFERRED_TIME'
  facultyId: string
  morningPreferred?: boolean
  afternoonPreferred?: boolean
}

// Faculty Max Daily Classes: Limit how many classes a faculty teaches per day
export interface FacultyMaxDailyConstraint extends BaseConstraint {
  type: 'FACULTY_MAX_DAILY_CLASSES'
  facultyId: string
  maxClasses: number
}

// Faculty Morning Preference
export interface FacultyMorningConstraint extends BaseConstraint {
  type: 'FACULTY_MORNING_PREFERENCE'
  facultyId: string
}

// Faculty Afternoon Preference
export interface FacultyAfternoonConstraint extends BaseConstraint {
  type: 'FACULTY_AFTERNOON_PREFERENCE'
  facultyId: string
}

// Faculty Consecutive Classes Preferred
export interface FacultyConsecutiveConstraint extends BaseConstraint {
  type: 'FACULTY_CONSECUTIVE_CLASSES'
  facultyId: string
}

// Room Unavailable: Room cannot be used (maintenance, repair, etc.)
export interface RoomUnavailableConstraint extends BaseConstraint {
  type: 'ROOM_UNAVAILABLE'
  roomId: string
  day: DayOfWeek
  periods: number[]
  reason?: string
}

// Room Preferred: Subject prefers specific room
export interface RoomPreferredConstraint extends BaseConstraint {
  type: 'ROOM_PREFERRED'
  subjectId: string
  roomId: string
}

// Room Smart Classroom Required: Subject requires smart classroom equipment
export interface RoomSmartClassroomConstraint extends BaseConstraint {
  type: 'ROOM_SMART_CLASSROOM_REQUIRED'
  subjectId: string
}

// Room Department Only: Use only department's own rooms
export interface RoomDepartmentOnlyConstraint extends BaseConstraint {
  type: 'ROOM_DEPARTMENT_ONLY'
  departmentId: string
}

// Student Minimize Gaps: Minimize free periods between classes for a group
export interface StudentMinimizeGapsConstraint extends BaseConstraint {
  type: 'STUDENT_MINIMIZE_GAPS'
  studentGroupId: string
}

// Student Max Classes Per Day: Limit sessions per day for a group
export interface StudentMaxDailyConstraint extends BaseConstraint {
  type: 'STUDENT_MAX_CLASSES_PER_DAY'
  studentGroupId: string
  maxClasses: number
}

// Student Free First Period: Keep first period free for a group
export interface StudentFreeFirstConstraint extends BaseConstraint {
  type: 'STUDENT_FREE_FIRST_PERIOD'
  studentGroupId: string
}

// Student Free Last Period: Keep last period free for a group
export interface StudentFreeLastConstraint extends BaseConstraint {
  type: 'STUDENT_FREE_LAST_PERIOD'
  studentGroupId: string
}

// Subject Morning Preferred
export interface SubjectMorningConstraint extends BaseConstraint {
  type: 'SUBJECT_MORNING_PREFERRED'
  subjectId: string
}

// Subject Afternoon Preferred
export interface SubjectAfternoonConstraint extends BaseConstraint {
  type: 'SUBJECT_AFTERNOON_PREFERRED'
  subjectId: string
}

// Subject Consecutive Lab Required
export interface SubjectConsecutiveLabConstraint extends BaseConstraint {
  type: 'SUBJECT_CONSECUTIVE_LAB_REQUIRED'
  subjectId: string
}

// Subject Consecutive Theory Preferred
export interface SubjectConsecutiveTheoryConstraint extends BaseConstraint {
  type: 'SUBJECT_CONSECUTIVE_THEORY_PREFERRED'
  subjectId: string
}

// Global Compact Timetable: Cluster sessions, push free periods to beginning/end
export interface GlobalCompactConstraint extends BaseConstraint {
  type: 'GLOBAL_COMPACT_TIMETABLE'
  weight: number // 1-10, higher = more important
}

// Global Balance Faculty Workload
export interface GlobalBalanceFacultyConstraint extends BaseConstraint {
  type: 'GLOBAL_BALANCE_FACULTY_WORKLOAD'
  weight: number
}

// Global Balance Student Workload
export interface GlobalBalanceStudentConstraint extends BaseConstraint {
  type: 'GLOBAL_BALANCE_STUDENT_WORKLOAD'
  weight: number
}

// Global Minimize Faculty Gaps
export interface GlobalMinimizeFacultyGapsConstraint extends BaseConstraint {
  type: 'GLOBAL_MINIMIZE_FACULTY_GAPS'
  weight: number
}

// Global Minimize Room Changes
export interface GlobalMinimizeRoomChangesConstraint extends BaseConstraint {
  type: 'GLOBAL_MINIMIZE_ROOM_CHANGES'
  weight: number
}

// Union type for all constraints
export type Constraint =
  | FacultyLeaveConstraint
  | FacultyUnavailableConstraint
  | FacultyPreferredTimeConstraint
  | FacultyMaxDailyConstraint
  | FacultyMorningConstraint
  | FacultyAfternoonConstraint
  | FacultyConsecutiveConstraint
  | RoomUnavailableConstraint
  | RoomPreferredConstraint
  | RoomSmartClassroomConstraint
  | RoomDepartmentOnlyConstraint
  | StudentMinimizeGapsConstraint
  | StudentMaxDailyConstraint
  | StudentFreeFirstConstraint
  | StudentFreeLastConstraint
  | SubjectMorningConstraint
  | SubjectAfternoonConstraint
  | SubjectConsecutiveLabConstraint
  | SubjectConsecutiveTheoryConstraint
  | GlobalCompactConstraint
  | GlobalBalanceFacultyConstraint
  | GlobalBalanceStudentConstraint
  | GlobalMinimizeFacultyGapsConstraint
  | GlobalMinimizeRoomChangesConstraint

// Helper function to get constraint category
export function getConstraintCategory(type: ConstraintType): ConstraintCategory {
  if (type.startsWith('FACULTY')) return 'FACULTY'
  if (type.startsWith('ROOM')) return 'ROOM'
  if (type.startsWith('STUDENT')) return 'STUDENT'
  if (type.startsWith('SUBJECT')) return 'SUBJECT'
  if (type.startsWith('GLOBAL')) return 'GLOBAL'
  return 'GLOBAL'
}

// Helper function to get constraint label
export function getConstraintLabel(type: ConstraintType): string {
  const labels: Record<ConstraintType, string> = {
    FACULTY_LEAVE: 'Faculty Leave',
    FACULTY_UNAVAILABLE: 'Faculty Unavailable',
    FACULTY_PREFERRED_TIME: 'Preferred Teaching Time',
    FACULTY_MAX_DAILY_CLASSES: 'Maximum Daily Classes',
    FACULTY_MORNING_PREFERENCE: 'Morning Preference',
    FACULTY_AFTERNOON_PREFERENCE: 'Afternoon Preference',
    FACULTY_CONSECUTIVE_CLASSES: 'Consecutive Classes Preferred',
    ROOM_UNAVAILABLE: 'Room Unavailable',
    ROOM_PREFERRED: 'Preferred Room',
    ROOM_SMART_CLASSROOM_REQUIRED: 'Smart Classroom Required',
    ROOM_DEPARTMENT_ONLY: 'Department Room Only',
    STUDENT_MINIMIZE_GAPS: 'Minimize Student Gaps',
    STUDENT_MAX_CLASSES_PER_DAY: 'Maximum Classes Per Day',
    STUDENT_FREE_FIRST_PERIOD: 'Free First Period',
    STUDENT_FREE_LAST_PERIOD: 'Free Last Period',
    SUBJECT_MORNING_PREFERRED: 'Morning Preferred Subject',
    SUBJECT_AFTERNOON_PREFERRED: 'Afternoon Preferred Subject',
    SUBJECT_CONSECUTIVE_LAB_REQUIRED: 'Consecutive Lab Required',
    SUBJECT_CONSECUTIVE_THEORY_PREFERRED: 'Consecutive Theory Preferred',
    GLOBAL_COMPACT_TIMETABLE: 'Compact Timetable',
    GLOBAL_BALANCE_FACULTY_WORKLOAD: 'Balance Faculty Workload',
    GLOBAL_BALANCE_STUDENT_WORKLOAD: 'Balance Student Workload',
    GLOBAL_MINIMIZE_FACULTY_GAPS: 'Minimize Faculty Gaps',
    GLOBAL_MINIMIZE_ROOM_CHANGES: 'Minimize Room Changes',
  }
  return labels[type]
}

// Helper to check if constraint requires a reason field
export function requiresReasonField(type: ConstraintType): boolean {
  return [
    'FACULTY_LEAVE',
    'FACULTY_UNAVAILABLE',
    'ROOM_UNAVAILABLE',
  ].includes(type)
}
