export type Role = 'admin' | 'coordinator' | 'faculty' | 'student'

export type UserProfile = {
  id: string
  name: string
  email: string
  role: Role
  status: boolean
}

export type Department = { id: string; name: string; code: string }

export type Faculty = {
  id: string
  name: string
  email: string
  designation?: string
  department_id: string
  max_hours_per_week: number
  max_hours_per_day: number
  unavailable_slots: string[]
  preferred_slots: string[]
  expertise_subject_ids: string[]
}

export type Subject = {
  id: string
  name: string
  code: string
  department_id: string
  credit_hours: number
  sessions_per_week: number
  type: 'THEORY' | 'LAB'
  requires_room_type: 'LECTURE_HALL' | 'LAB'
}

export type Room = { id: string; name: string; type: 'LECTURE_HALL' | 'LAB'; capacity: number; equipment_tags: string[] }

export type StudentGroup = { 
  id: string
  name: string
  department_id: string
  size: number
  semester?: number
  academic_year?: string
  subject_ids: string[]
}

export type TimeSlot = { id: string; day: 'MON' | 'TUE' | 'WED' | 'THU' | 'FRI' | 'SAT'; period_index: number; start_time: string; end_time: string }

export type TimetableVersion = { id: string; status: 'DRAFT' | 'PUBLISHED' | 'ARCHIVED'; generated_at?: string; generation_time_ms?: number; solver_status: 'OPTIMAL' | 'FEASIBLE' | 'INFEASIBLE' | 'UNKNOWN'; summary_json?: Record<string, any>; constraint_report_json?: Record<string, any>; source_version_id?: string | null }

export type TimetableEntry = {
  id: string
  timetable_version_id: string
  subject_id: string
  faculty_id: string
  room_id: string
  student_group_id: string
  slot_id: string
  subject_name?: string
  subject_code?: string
  subject_type?: "THEORY" | "LAB"
  subject_category?: string
  confidence_score?: number
  faculty_name?: string
  room_name?: string
  group_name?: string
  day?: string
  period_index?: number
  start_time?: string
  end_time?: string
  is_relaxed?: boolean
}

export type ValidationReport = { passed: string[]; warnings: string[]; blockers: string[]; ready_to_generate: boolean }

export type DashboardSummary = {
  departments: number
  faculty: number
  subjects: number
  rooms: number
  student_groups: number
  timetable_versions: number
  published_versions: number
  notifications: number
}

export type Notification = {
  id: string
  student_id: string
  student_group_id: string
  timetable_version_id: string
  message: string
  channel: 'IN_APP' | 'EMAIL' | 'BOTH'
  is_read: boolean
  created_at: string
}

export type ChangeRequest = {
  id: string
  requested_by: string
  faculty_id?: string | null
  date_range?: string | null
  reason: string
  status: 'PENDING' | 'APPROVED' | 'REJECTED'
  created_at: string
  impact_summary: Record<string, any>
}

export type ReportResponse = {
  version_id: string
  title: string
  generated_at: string
  items: Array<{ label: string; value: number }>
  details: Record<string, any>
}

export type ExplainResponse = { entry_id: string; explanation: string; trace: Record<string, any>; cached: boolean }

export type GenerationJob = { job_id: string; status: string; message: string; version_id?: string; solver_status?: string; conflict_report?: Record<string, any>; summary?: Record<string, any> }

export const tabsByRole: Record<Role, string[]> = {
  admin: ['Overview', 'Data Setup', 'Generation', 'Timetable', 'Conflict Analysis', 'Reports', 'Version History', 'Regeneration Diff View', 'Notifications', 'Change Requests'],
  coordinator: ['Overview', 'Data Setup', 'Timetable', 'Conflict Analysis', 'Change Requests', 'Notifications'],
  faculty: ['Overview', 'Timetable', 'Notifications'],
  student: ['Overview', 'Timetable', 'Notifications'],
}

export const entityTabs = ['Departments', 'Faculty', 'Subjects', 'Rooms', 'Student Groups']

export const emptyCredentials = { email: '', password: '' }

export const emptyChangeRequest = { faculty_id: '', date_range: '', reason: '' }