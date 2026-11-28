import { AlertCircle, Plus, Trash2, Zap, Edit2, Check, X } from 'lucide-react'
import { useState, useEffect } from 'react'
import { validateConstraintComplete } from '../utils/constraintValidator'
import type { Constraint, ConstraintType, Priority, DayOfWeek } from '../types/constraints'
import { getConstraintLabel, getConstraintCategory } from '../types/constraints'
import type { Faculty, Room, StudentGroup, Subject, TimeSlot } from '../types'
import PanelTitle from './PanelTitle'

interface EnhancedConstraintChangerProps {
  faculty: Faculty[]
  rooms: Room[]
  groups: StudentGroup[]
  subjects: Subject[]
  timeslots: TimeSlot[]
  constraints: Constraint[]
  onAddConstraint: (constraint: Constraint) => void
  onUpdateConstraint: (id: string, updatedConstraint: Constraint) => void
  onDeleteConstraint: (id: string) => void
  onToggleConstraint: (id: string, enabled: boolean) => void
  onRegenerateWithConstraints: (constraints: Constraint[]) => Promise<void>
  loading: boolean
}

export default function EnhancedConstraintChanger({
  faculty,
  rooms,
  groups,
  subjects,
  timeslots,
  constraints,
  onAddConstraint,
  onUpdateConstraint,
  onDeleteConstraint,
  onToggleConstraint,
  onRegenerateWithConstraints,
  loading,
}: EnhancedConstraintChangerProps) {
  const [formMode, setFormMode] = useState<'add' | 'edit' | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [selectedConstraintType, setSelectedConstraintType] = useState<ConstraintType | ''>('')
  const [selectedPriority, setSelectedPriority] = useState<Priority>('MEDIUM')

  // Form field states
  const [selectedFaculty, setSelectedFaculty] = useState('')
  const [selectedRoom, setSelectedRoom] = useState('')
  const [selectedGroup, setSelectedGroup] = useState('')
  const [selectedSubject, setSelectedSubject] = useState('')
  const [selectedDay, setSelectedDay] = useState<DayOfWeek>('MON')
  const [selectedPeriods, setSelectedPeriods] = useState<number[]>([])
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [reason, setReason] = useState('')
  const [morningPreferred, setMorningPreferred] = useState(false)
  const [afternoonPreferred, setAfternoonPreferred] = useState(false)
  const [maxClasses, setMaxClasses] = useState(4)
  const [weight, setWeight] = useState(5)

  const [validationErrors, setValidationErrors] = useState<Array<{ field: string; message: string }>>([])
  const [validationWarnings, setValidationWarnings] = useState<Array<{ field: string; message: string }>>([])

  // Constraint summary stats
  const activeConstraints = constraints.filter(c => c.enabled).length
  const categoryCounts = {
    FACULTY: constraints.filter(c => c.category === 'FACULTY').length,
    ROOM: constraints.filter(c => c.category === 'ROOM').length,
    STUDENT: constraints.filter(c => c.category === 'STUDENT').length,
    SUBJECT: constraints.filter(c => c.category === 'SUBJECT').length,
    GLOBAL: constraints.filter(c => c.category === 'GLOBAL').length,
  }

  const resetForm = () => {
    setSelectedConstraintType('')
    setSelectedPriority('MEDIUM')
    setSelectedFaculty('')
    setSelectedRoom('')
    setSelectedGroup('')
    setSelectedSubject('')
    setSelectedDay('MON')
    setSelectedPeriods([])
    setStartDate('')
    setEndDate('')
    setReason('')
    setMorningPreferred(false)
    setAfternoonPreferred(false)
    setMaxClasses(4)
    setWeight(5)
    setValidationErrors([])
    setValidationWarnings([])
    setEditingId(null)
    setFormMode(null)
  }

  // Reset form fields when opening form for adding new constraint
  useEffect(() => {
    if (formMode === 'add') {
      // Clear form fields but keep formMode as 'add'
      setSelectedConstraintType('')
      setSelectedPriority('MEDIUM')
      setSelectedFaculty('')
      setSelectedRoom('')
      setSelectedGroup('')
      setSelectedSubject('')
      setSelectedDay('MON')
      setSelectedPeriods([])
      setStartDate('')
      setEndDate('')
      setReason('')
      setMorningPreferred(false)
      setAfternoonPreferred(false)
      setMaxClasses(4)
      setWeight(5)
      setValidationErrors([])
      setValidationWarnings([])
      setEditingId(null)
    }
  }, [formMode])

  const buildConstraint = (): Constraint | null => {
    if (!selectedConstraintType) return null

    const baseConstraint = {
      id: editingId || `${Date.now()}-${Math.random().toString(36).substr(2, 9)}`,
      type: selectedConstraintType as ConstraintType,
      category: getConstraintCategory(selectedConstraintType as ConstraintType),
      priority: selectedPriority,
      enabled: true,
      createdAt: new Date(),
      reason,
    }

    try {
      switch (selectedConstraintType) {
        case 'FACULTY_LEAVE':
          if (!selectedFaculty || !startDate || !endDate) return null
          return {
            ...baseConstraint,
            type: 'FACULTY_LEAVE',
            facultyId: selectedFaculty,
            startDate,
            endDate,
          } as any

        case 'FACULTY_UNAVAILABLE':
          if (!selectedFaculty || selectedPeriods.length === 0) return null
          return {
            ...baseConstraint,
            type: 'FACULTY_UNAVAILABLE',
            facultyId: selectedFaculty,
            day: selectedDay,
            periods: selectedPeriods,
          } as any

        case 'FACULTY_PREFERRED_TIME':
          if (!selectedFaculty) return null
          return {
            ...baseConstraint,
            type: 'FACULTY_PREFERRED_TIME',
            facultyId: selectedFaculty,
            morningPreferred,
            afternoonPreferred,
          } as any

        case 'FACULTY_MAX_DAILY_CLASSES':
          if (!selectedFaculty) return null
          return {
            ...baseConstraint,
            type: 'FACULTY_MAX_DAILY_CLASSES',
            facultyId: selectedFaculty,
            maxClasses,
          } as any

        case 'FACULTY_MORNING_PREFERENCE':
          if (!selectedFaculty) return null
          return {
            ...baseConstraint,
            type: 'FACULTY_MORNING_PREFERENCE',
            facultyId: selectedFaculty,
          } as any

        case 'FACULTY_AFTERNOON_PREFERENCE':
          if (!selectedFaculty) return null
          return {
            ...baseConstraint,
            type: 'FACULTY_AFTERNOON_PREFERENCE',
            facultyId: selectedFaculty,
          } as any

        case 'FACULTY_CONSECUTIVE_CLASSES':
          if (!selectedFaculty) return null
          return {
            ...baseConstraint,
            type: 'FACULTY_CONSECUTIVE_CLASSES',
            facultyId: selectedFaculty,
          } as any

        case 'ROOM_UNAVAILABLE':
          if (!selectedRoom || selectedPeriods.length === 0) return null
          return {
            ...baseConstraint,
            type: 'ROOM_UNAVAILABLE',
            roomId: selectedRoom,
            day: selectedDay,
            periods: selectedPeriods,
          } as any

        case 'ROOM_PREFERRED':
          if (!selectedSubject || !selectedRoom) return null
          return {
            ...baseConstraint,
            type: 'ROOM_PREFERRED',
            subjectId: selectedSubject,
            roomId: selectedRoom,
          } as any

        case 'ROOM_SMART_CLASSROOM_REQUIRED':
          if (!selectedSubject) return null
          return {
            ...baseConstraint,
            type: 'ROOM_SMART_CLASSROOM_REQUIRED',
            subjectId: selectedSubject,
          } as any

        case 'ROOM_DEPARTMENT_ONLY':
          // This would need a department field - using group as proxy
          if (!selectedGroup) return null
          return {
            ...baseConstraint,
            type: 'ROOM_DEPARTMENT_ONLY',
            departmentId: selectedGroup,
          } as any

        case 'STUDENT_MINIMIZE_GAPS':
          if (!selectedGroup) return null
          return {
            ...baseConstraint,
            type: 'STUDENT_MINIMIZE_GAPS',
            studentGroupId: selectedGroup,
          } as any

        case 'STUDENT_MAX_CLASSES_PER_DAY':
          if (!selectedGroup) return null
          return {
            ...baseConstraint,
            type: 'STUDENT_MAX_CLASSES_PER_DAY',
            studentGroupId: selectedGroup,
            maxClasses,
          } as any

        case 'STUDENT_FREE_FIRST_PERIOD':
          if (!selectedGroup) return null
          return {
            ...baseConstraint,
            type: 'STUDENT_FREE_FIRST_PERIOD',
            studentGroupId: selectedGroup,
          } as any

        case 'STUDENT_FREE_LAST_PERIOD':
          if (!selectedGroup) return null
          return {
            ...baseConstraint,
            type: 'STUDENT_FREE_LAST_PERIOD',
            studentGroupId: selectedGroup,
          } as any

        case 'SUBJECT_MORNING_PREFERRED':
          if (!selectedSubject) return null
          return {
            ...baseConstraint,
            type: 'SUBJECT_MORNING_PREFERRED',
            subjectId: selectedSubject,
          } as any

        case 'SUBJECT_AFTERNOON_PREFERRED':
          if (!selectedSubject) return null
          return {
            ...baseConstraint,
            type: 'SUBJECT_AFTERNOON_PREFERRED',
            subjectId: selectedSubject,
          } as any

        case 'SUBJECT_CONSECUTIVE_LAB_REQUIRED':
          if (!selectedSubject) return null
          return {
            ...baseConstraint,
            type: 'SUBJECT_CONSECUTIVE_LAB_REQUIRED',
            subjectId: selectedSubject,
          } as any

        case 'SUBJECT_CONSECUTIVE_THEORY_PREFERRED':
          if (!selectedSubject) return null
          return {
            ...baseConstraint,
            type: 'SUBJECT_CONSECUTIVE_THEORY_PREFERRED',
            subjectId: selectedSubject,
          } as any

        case 'GLOBAL_COMPACT_TIMETABLE':
          return {
            ...baseConstraint,
            type: 'GLOBAL_COMPACT_TIMETABLE',
            weight,
          } as any

        case 'GLOBAL_BALANCE_FACULTY_WORKLOAD':
          return {
            ...baseConstraint,
            type: 'GLOBAL_BALANCE_FACULTY_WORKLOAD',
            weight,
          } as any

        case 'GLOBAL_BALANCE_STUDENT_WORKLOAD':
          return {
            ...baseConstraint,
            type: 'GLOBAL_BALANCE_STUDENT_WORKLOAD',
            weight,
          } as any

        case 'GLOBAL_MINIMIZE_FACULTY_GAPS':
          return {
            ...baseConstraint,
            type: 'GLOBAL_MINIMIZE_FACULTY_GAPS',
            weight,
          } as any

        case 'GLOBAL_MINIMIZE_ROOM_CHANGES':
          return {
            ...baseConstraint,
            type: 'GLOBAL_MINIMIZE_ROOM_CHANGES',
            weight,
          } as any

        default:
          return null
      }
    } catch (error) {
      console.error('Error building constraint:', error)
      return null
    }
  }

  const handleAddConstraint = () => {
    const newConstraint = buildConstraint()
    if (!newConstraint) {
      setValidationErrors([{ field: 'form', message: 'Please fill in all required fields' }])
      return
    }

    const validation = validateConstraintComplete(newConstraint, constraints)

    if (!validation.valid) {
      setValidationErrors(validation.errors)
      setValidationWarnings(validation.warnings)
      return
    }

    if (validation.warnings.length > 0) {
      setValidationWarnings(validation.warnings)
    } else {
      setValidationWarnings([])
    }

    if (formMode === 'edit' && editingId) {
      onUpdateConstraint(editingId, newConstraint)
    } else {
      onAddConstraint(newConstraint)
    }

    resetForm()
  }

  const togglePeriod = (period: number) => {
    setSelectedPeriods(prev =>
      prev.includes(period)
        ? prev.filter(p => p !== period)
        : [...prev, period].sort((a, b) => a - b)
    )
  }

  const renderFormFields = () => {
    if (!selectedConstraintType) return null

    switch (selectedConstraintType) {
      case 'FACULTY_LEAVE':
        return (
          <>
            <div className="editor-grid">
              <label>
                <span>Faculty</span>
                <select
                  value={selectedFaculty}
                  onChange={(e) => setSelectedFaculty(e.target.value)}
                >
                  <option value="">Select Faculty</option>
                  {faculty.map(f => (
                    <option key={f.id} value={f.id}>{f.name}</option>
                  ))}
                </select>
              </label>
              <label>
                <span>Start Date</span>
                <input
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
              </label>
              <label>
                <span>End Date</span>
                <input
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                />
              </label>
            </div>
          </>
        )

      case 'FACULTY_UNAVAILABLE':
      case 'ROOM_UNAVAILABLE':
        const isRoom = selectedConstraintType === 'ROOM_UNAVAILABLE'
        return (
          <>
            <div className="editor-grid">
              <label>
                <span>{isRoom ? 'Room' : 'Faculty'}</span>
                <select
                  value={isRoom ? selectedRoom : selectedFaculty}
                  onChange={(e) => isRoom ? setSelectedRoom(e.target.value) : setSelectedFaculty(e.target.value)}
                >
                  <option value="">Select {isRoom ? 'Room' : 'Faculty'}</option>
                  {(isRoom ? rooms : faculty).map(item => (
                    <option key={item.id} value={item.id}>{item.name}</option>
                  ))}
                </select>
              </label>
              <label>
                <span>Day</span>
                <select value={selectedDay} onChange={(e) => setSelectedDay(e.target.value as DayOfWeek)}>
                  <option value="MON">Monday</option>
                  <option value="TUE">Tuesday</option>
                  <option value="WED">Wednesday</option>
                  <option value="THU">Thursday</option>
                  <option value="FRI">Friday</option>
                  <option value="SAT">Saturday</option>
                </select>
              </label>
            </div>
            <div className="period-selector">
              <span style={{ fontSize: '0.85rem', fontWeight: '600', color: '#334155', display: 'block', marginBottom: '0.5rem' }}>
                Periods
              </span>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                {[1, 2, 3, 4, 5, 6].map(period => (
                  <button
                    key={period}
                    className={`period-btn ${selectedPeriods.includes(period) ? 'active' : ''}`}
                    onClick={() => togglePeriod(period)}
                    style={{
                      padding: '0.5rem 0.75rem',
                      borderRadius: '0.4rem',
                      border: '1px solid',
                      background: selectedPeriods.includes(period) ? '#2563eb' : '#fff',
                      color: selectedPeriods.includes(period) ? '#fff' : '#334155',
                      borderColor: selectedPeriods.includes(period) ? '#2563eb' : '#cbd5e1',
                      fontWeight: '600',
                      fontSize: '0.9rem',
                      cursor: 'pointer',
                      transition: 'all 0.15s',
                    }}
                  >
                    {period}
                  </button>
                ))}
              </div>
            </div>
          </>
        )

      case 'FACULTY_PREFERRED_TIME':
        return (
          <>
            <div className="editor-grid">
              <label>
                <span>Faculty</span>
                <select
                  value={selectedFaculty}
                  onChange={(e) => setSelectedFaculty(e.target.value)}
                >
                  <option value="">Select Faculty</option>
                  {faculty.map(f => (
                    <option key={f.id} value={f.id}>{f.name}</option>
                  ))}
                </select>
              </label>
            </div>
            <div style={{ display: 'flex', gap: '0.75rem', marginBottom: '0.75rem' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={morningPreferred}
                  onChange={(e) => setMorningPreferred(e.target.checked)}
                  style={{ cursor: 'pointer' }}
                />
                <span style={{ fontSize: '0.9rem', color: '#334155' }}>Morning Preferred</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={afternoonPreferred}
                  onChange={(e) => setAfternoonPreferred(e.target.checked)}
                  style={{ cursor: 'pointer' }}
                />
                <span style={{ fontSize: '0.9rem', color: '#334155' }}>Afternoon Preferred</span>
              </label>
            </div>
          </>
        )

      case 'FACULTY_MAX_DAILY_CLASSES':
      case 'STUDENT_MAX_CLASSES_PER_DAY':
        const isStudent = selectedConstraintType === 'STUDENT_MAX_CLASSES_PER_DAY'
        return (
          <div className="editor-grid">
            <label>
              <span>{isStudent ? 'Student Group' : 'Faculty'}</span>
              <select
                value={isStudent ? selectedGroup : selectedFaculty}
                onChange={(e) => isStudent ? setSelectedGroup(e.target.value) : setSelectedFaculty(e.target.value)}
              >
                <option value="">Select {isStudent ? 'Student Group' : 'Faculty'}</option>
                {(isStudent ? groups : faculty).map(item => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
            <label>
              <span>Max Classes</span>
              <input
                type="number"
                min="1"
                max="10"
                value={maxClasses}
                onChange={(e) => setMaxClasses(parseInt(e.target.value) || 4)}
              />
            </label>
          </div>
        )

      case 'FACULTY_MORNING_PREFERENCE':
      case 'FACULTY_AFTERNOON_PREFERENCE':
      case 'FACULTY_CONSECUTIVE_CLASSES':
        return (
          <div className="editor-grid">
            <label>
              <span>Faculty</span>
              <select
                value={selectedFaculty}
                onChange={(e) => setSelectedFaculty(e.target.value)}
              >
                <option value="">Select Faculty</option>
                {faculty.map(f => (
                  <option key={f.id} value={f.id}>{f.name}</option>
                ))}
              </select>
            </label>
          </div>
        )

      case 'ROOM_PREFERRED':
        return (
          <div className="editor-grid">
            <label>
              <span>Subject</span>
              <select
                value={selectedSubject}
                onChange={(e) => setSelectedSubject(e.target.value)}
              >
                <option value="">Select Subject</option>
                {subjects.map(s => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </label>
            <label>
              <span>Room</span>
              <select
                value={selectedRoom}
                onChange={(e) => setSelectedRoom(e.target.value)}
              >
                <option value="">Select Room</option>
                {rooms.map(r => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
            </label>
          </div>
        )

      case 'ROOM_SMART_CLASSROOM_REQUIRED':
      case 'SUBJECT_MORNING_PREFERRED':
      case 'SUBJECT_AFTERNOON_PREFERRED':
      case 'SUBJECT_CONSECUTIVE_LAB_REQUIRED':
      case 'SUBJECT_CONSECUTIVE_THEORY_PREFERRED':
        return (
          <div className="editor-grid">
            <label>
              <span>Subject</span>
              <select
                value={selectedSubject}
                onChange={(e) => setSelectedSubject(e.target.value)}
              >
                <option value="">Select Subject</option>
                {subjects.map(s => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </label>
          </div>
        )

      case 'STUDENT_MINIMIZE_GAPS':
      case 'STUDENT_FREE_FIRST_PERIOD':
      case 'STUDENT_FREE_LAST_PERIOD':
        return (
          <div className="editor-grid">
            <label>
              <span>Student Group</span>
              <select
                value={selectedGroup}
                onChange={(e) => setSelectedGroup(e.target.value)}
              >
                <option value="">Select Group</option>
                {groups.map(g => (
                  <option key={g.id} value={g.id}>{g.name}</option>
                ))}
              </select>
            </label>
          </div>
        )

      case 'GLOBAL_COMPACT_TIMETABLE':
      case 'GLOBAL_BALANCE_FACULTY_WORKLOAD':
      case 'GLOBAL_BALANCE_STUDENT_WORKLOAD':
      case 'GLOBAL_MINIMIZE_FACULTY_GAPS':
      case 'GLOBAL_MINIMIZE_ROOM_CHANGES':
        return (
          <div className="editor-grid">
            <label>
              <span>Weight (1-10)</span>
              <input
                type="number"
                min="1"
                max="10"
                value={weight}
                onChange={(e) => setWeight(parseInt(e.target.value) || 5)}
              />
            </label>
          </div>
        )

      case 'ROOM_DEPARTMENT_ONLY':
        return (
          <div className="editor-grid">
            <label>
              <span>Department/Group</span>
              <select
                value={selectedGroup}
                onChange={(e) => setSelectedGroup(e.target.value)}
              >
                <option value="">Select Group</option>
                {groups.map(g => (
                  <option key={g.id} value={g.id}>{g.name}</option>
                ))}
              </select>
            </label>
          </div>
        )

      default:
        return null
    }
  }

  const constraintTypeOptions: ConstraintType[] = [
    // Faculty
    'FACULTY_LEAVE',
    'FACULTY_UNAVAILABLE',
    'FACULTY_PREFERRED_TIME',
    'FACULTY_MAX_DAILY_CLASSES',
    'FACULTY_MORNING_PREFERENCE',
    'FACULTY_AFTERNOON_PREFERENCE',
    'FACULTY_CONSECUTIVE_CLASSES',
    // Room
    'ROOM_UNAVAILABLE',
    'ROOM_PREFERRED',
    'ROOM_SMART_CLASSROOM_REQUIRED',
    'ROOM_DEPARTMENT_ONLY',
    // Student
    'STUDENT_MINIMIZE_GAPS',
    'STUDENT_MAX_CLASSES_PER_DAY',
    'STUDENT_FREE_FIRST_PERIOD',
    'STUDENT_FREE_LAST_PERIOD',
    // Subject
    'SUBJECT_MORNING_PREFERRED',
    'SUBJECT_AFTERNOON_PREFERRED',
    'SUBJECT_CONSECUTIVE_LAB_REQUIRED',
    'SUBJECT_CONSECUTIVE_THEORY_PREFERRED',
    // Global
    'GLOBAL_COMPACT_TIMETABLE',
    'GLOBAL_BALANCE_FACULTY_WORKLOAD',
    'GLOBAL_BALANCE_STUDENT_WORKLOAD',
    'GLOBAL_MINIMIZE_FACULTY_GAPS',
    'GLOBAL_MINIMIZE_ROOM_CHANGES',
  ]

  return (
    <section className="panel">
      <PanelTitle
        title="Constraint Management"
        subtitle="Add, edit, and manage scheduling constraints"
      />

      {/* Constraint Summary */}
      {constraints.length > 0 && (
        <div className="stats-bar">
          <div className="stat-card">
            <span>Total</span>
            <strong>{constraints.length}</strong>
          </div>
          <div className="stat-card">
            <span>Active</span>
            <strong>{activeConstraints}</strong>
          </div>
          <div className="stat-card">
            <span>Faculty</span>
            <strong>{categoryCounts.FACULTY}</strong>
          </div>
          <div className="stat-card">
            <span>Room</span>
            <strong>{categoryCounts.ROOM}</strong>
          </div>
          <div className="stat-card">
            <span>Student</span>
            <strong>{categoryCounts.STUDENT}</strong>
          </div>
          <div className="stat-card">
            <span>Subject</span>
            <strong>{categoryCounts.SUBJECT}</strong>
          </div>
          <div className="stat-card">
            <span>Global</span>
            <strong>{categoryCounts.GLOBAL}</strong>
          </div>
        </div>
      )}

      {/* Add Constraint Button */}
      {formMode === null && (
        <button
          className="secondary-btn"
          onClick={() => {
            setFormMode('add')
            // Don't call resetForm here - it resets formMode back to null!
          }}
          style={{ width: '100%', marginBottom: '1rem' }}
          disabled={loading}
        >
          <Plus size={14} />
          Add New Constraint
        </button>
      )}

      {/* Form */}
      {formMode && (
        <div className="constraint-form" style={{ marginBottom: '1.25rem', padding: '1rem', border: '1px solid #e2e8f0', borderRadius: '0.5rem', background: '#f8fafc' }}>
          <div className="editor-grid">
            <label>
              <span>Constraint Type</span>
              <select
                value={selectedConstraintType}
                onChange={(e) => {
                  setSelectedConstraintType(e.target.value as ConstraintType)
                  setSelectedPeriods([])
                }}
              >
                <option value="">-- Select Constraint Type --</option>
                <optgroup label="Faculty">
                  <option value="FACULTY_LEAVE">Faculty Leave</option>
                  <option value="FACULTY_UNAVAILABLE">Faculty Unavailable</option>
                  <option value="FACULTY_PREFERRED_TIME">Preferred Teaching Time</option>
                  <option value="FACULTY_MAX_DAILY_CLASSES">Max Daily Classes</option>
                  <option value="FACULTY_MORNING_PREFERENCE">Morning Preference</option>
                  <option value="FACULTY_AFTERNOON_PREFERENCE">Afternoon Preference</option>
                  <option value="FACULTY_CONSECUTIVE_CLASSES">Consecutive Classes Preferred</option>
                </optgroup>
                <optgroup label="Room">
                  <option value="ROOM_UNAVAILABLE">Room Unavailable</option>
                  <option value="ROOM_PREFERRED">Preferred Room</option>
                  <option value="ROOM_SMART_CLASSROOM_REQUIRED">Requires Smart Classroom</option>
                  <option value="ROOM_DEPARTMENT_ONLY">Department Rooms Only</option>
                </optgroup>
                <optgroup label="Student">
                  <option value="STUDENT_MINIMIZE_GAPS">Minimize Gaps</option>
                  <option value="STUDENT_MAX_CLASSES_PER_DAY">Max Classes Per Day</option>
                  <option value="STUDENT_FREE_FIRST_PERIOD">Keep First Period Free</option>
                  <option value="STUDENT_FREE_LAST_PERIOD">Keep Last Period Free</option>
                </optgroup>
                <optgroup label="Subject">
                  <option value="SUBJECT_MORNING_PREFERRED">Morning Preferred</option>
                  <option value="SUBJECT_AFTERNOON_PREFERRED">Afternoon Preferred</option>
                  <option value="SUBJECT_CONSECUTIVE_LAB_REQUIRED">Consecutive Lab Sessions</option>
                  <option value="SUBJECT_CONSECUTIVE_THEORY_PREFERRED">Consecutive Theory Sessions</option>
                </optgroup>
                <optgroup label="Global">
                  <option value="GLOBAL_COMPACT_TIMETABLE">Compact Timetable</option>
                  <option value="GLOBAL_BALANCE_FACULTY_WORKLOAD">Balance Faculty Workload</option>
                  <option value="GLOBAL_BALANCE_STUDENT_WORKLOAD">Balance Student Workload</option>
                  <option value="GLOBAL_MINIMIZE_FACULTY_GAPS">Minimize Faculty Gaps</option>
                  <option value="GLOBAL_MINIMIZE_ROOM_CHANGES">Minimize Room Changes</option>
                </optgroup>
              </select>
            </label>
            <label>
              <span>Priority</span>
              <select value={selectedPriority} onChange={(e) => setSelectedPriority(e.target.value as Priority)}>
                <option value="LOW">Low</option>
                <option value="MEDIUM">Medium</option>
                <option value="HIGH">High</option>
              </select>
            </label>
          </div>

          {/* Show message if type not selected */}
          {!selectedConstraintType && (
            <div style={{ padding: '1rem', textAlign: 'center', color: '#64748b', fontSize: '0.9rem' }}>
              👆 Please select a constraint type above to continue
            </div>
          )}

          {/* Dynamic Form Fields */}
          {selectedConstraintType && renderFormFields()}

          {/* Reason Field (if applicable) */}
          {['FACULTY_LEAVE', 'FACULTY_UNAVAILABLE', 'ROOM_UNAVAILABLE'].includes(selectedConstraintType) && (
            <label style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', fontSize: '0.85rem', fontWeight: '600', color: '#334155', marginBottom: '0.75rem' }}>
              <span>Reason</span>
              <textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Explain the reason for this constraint..."
                rows={3}
                style={{
                  padding: '0.5rem 0.65rem',
                  border: '1px solid #cbd5e1',
                  borderRadius: '0.5rem',
                  fontSize: '0.9rem',
                  fontFamily: 'inherit',
                  outline: 'none',
                  background: '#fff',
                  transition: 'border-color 0.15s, box-shadow 0.15s',
                }}
              />
            </label>
          )}

          {/* Validation Errors */}
          {validationErrors.length > 0 && (
            <div className="alert error" style={{ marginBottom: '0.75rem' }}>
              <strong>Validation Errors:</strong>
              <ul style={{ margin: '0.5rem 0 0', paddingLeft: '1.25rem' }}>
                {validationErrors.map((err, i) => (
                  <li key={i} style={{ margin: '0.25rem 0' }}>
                    {err.message}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Validation Warnings */}
          {validationWarnings.length > 0 && (
            <div className="validation-alert" style={{ 
              padding: '0.6rem 0.75rem', 
              background: '#fffbeb', 
              border: '1px solid #fcd34d',
              borderRadius: '0.5rem', 
              color: '#92400e', 
              fontSize: '0.9rem',
              marginBottom: '0.75rem' 
            }}>
              <strong>⚠ Warnings:</strong>
              <ul style={{ margin: '0.5rem 0 0', paddingLeft: '1.25rem' }}>
                {validationWarnings.map((warn, i) => (
                  <li key={i} style={{ margin: '0.25rem 0' }}>
                    {warn.message}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Form Actions */}
          <div className="form-actions" style={{ display: 'flex', gap: '0.5rem', justifyContent: 'flex-end' }}>
            <button className="secondary-btn" onClick={() => setFormMode(null)} disabled={loading}>
              <X size={14} />
              Cancel
            </button>
            <button className="primary-btn" onClick={handleAddConstraint} disabled={loading || !selectedConstraintType}>
              <Check size={14} />
              {formMode === 'edit' ? 'Update' : 'Add'} Constraint
            </button>
          </div>
        </div>
      )}

      {/* Active Constraints List */}
      {constraints.length > 0 && (
        <>
          <div className="constraints-list" style={{ marginTop: '1.25rem' }}>
            <h4 style={{ margin: '0 0 0.75rem', fontSize: '0.95rem', fontWeight: '700', color: '#0f172a' }}>
              Active Constraints ({constraints.length})
            </h4>
            {constraints.map(constraint => {
              const label = getConstraintLabel(constraint.type)
              return (
                <div
                  key={constraint.id}
                  className="constraint-item"
                  style={{
                    display: 'flex',
                    alignItems: 'flex-start',
                    gap: '0.75rem',
                    padding: '0.75rem',
                    borderRadius: '0.5rem',
                    border: '1px solid #dbeafe',
                    background: '#f0f9ff',
                    marginBottom: '0.5rem',
                  }}
                >
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', marginBottom: '0.25rem' }}>
                      <input
                        type="checkbox"
                        checked={constraint.enabled}
                        onChange={(e) => onToggleConstraint(constraint.id, e.target.checked)}
                        style={{ cursor: 'pointer' }}
                      />
                      <strong style={{ fontSize: '0.9rem', color: '#0f172a' }}>
                        {label}
                      </strong>
                      <span style={{ fontSize: '0.75rem', padding: '0.15rem 0.4rem', borderRadius: '0.25rem', background: '#dbeafe', color: '#0c4a6e', fontWeight: '600' }}>
                        {constraint.priority}
                      </span>
                    </div>
                    {constraint.reason && (
                      <p style={{ margin: '0.3rem 0 0', fontSize: '0.85rem', color: '#475569' }}>
                        {constraint.reason}
                      </p>
                    )}
                  </div>
                  <div style={{ display: 'flex', gap: '0.35rem' }}>
                    <button
                      className="icon-btn"
                      onClick={() => {
                        setEditingId(constraint.id)
                        setFormMode('edit')
                        // Populate form with existing constraint data
                        // This would require more logic to properly deserialize the constraint
                      }}
                      disabled={loading}
                    >
                      <Edit2 size={14} />
                    </button>
                    <button
                      className="icon-btn danger"
                      onClick={() => onDeleteConstraint(constraint.id)}
                      disabled={loading}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              )
            })}
          </div>

          {/* Regenerate Button */}
          <button
            className="primary-btn"
            onClick={() => onRegenerateWithConstraints(constraints)}
            disabled={loading || activeConstraints === 0}
            style={{ width: '100%', marginTop: '1rem', justifyContent: 'center' }}
          >
            <Zap size={14} />
            Regenerate with {activeConstraints} Constraint{activeConstraints !== 1 ? 's' : ''}
          </button>
        </>
      )}
    </section>
  )
}
