import { AlertCircle, Plus, Trash2, Zap, Calendar, Users, Home } from 'lucide-react'
import { useState } from 'react'
import type { Faculty, Room } from '../types'
import PanelTitle from './PanelTitle'

interface Constraint {
  id: string
  type: 'faculty_leave' | 'room_unavailable' | 'holiday' | 'preferred_slot'
  faculty_id?: string
  room_id?: string
  reason: string
  date_range?: string
}

interface ConstraintChangerProps {
  faculty: Faculty[]
  rooms: Room[]
  onPartialRegenerate: (constraints: Constraint[]) => void
  loading: boolean
}

export default function ConstraintChanger({
  faculty,
  rooms,
  onPartialRegenerate,
  loading,
}: ConstraintChangerProps) {
  const [constraints, setConstraints] = useState<Constraint[]>([])
  const [showForm, setShowForm] = useState(false)
  const [formType, setFormType] = useState<Constraint['type']>('faculty_leave')
  const [selectedFaculty, setSelectedFaculty] = useState('')
  const [selectedRoom, setSelectedRoom] = useState('')
  const [reason, setReason] = useState('')
  const [dateRange, setDateRange] = useState('')

  const handleAddConstraint = () => {
    if (!reason.trim()) return
    if (formType === 'faculty_leave' && !selectedFaculty) return
    if (formType === 'room_unavailable' && !selectedRoom) return

    const newConstraint: Constraint = {
      id: `${Date.now()}-${Math.random()}`,
      type: formType,
      faculty_id: selectedFaculty || undefined,
      room_id: selectedRoom || undefined,
      reason,
      date_range: dateRange || undefined,
    }

    setConstraints([...constraints, newConstraint])
    setReason('')
    setDateRange('')
    setSelectedFaculty('')
    setSelectedRoom('')
    setShowForm(false)
  }

  const handleRemoveConstraint = (id: string) => {
    setConstraints(constraints.filter((c) => c.id !== id))
  }

  const getConstraintLabel = (constraint: Constraint): string => {
    switch (constraint.type) {
      case 'faculty_leave':
        return faculty.find((f) => f.id === constraint.faculty_id)?.name || 'Unknown Faculty'
      case 'room_unavailable':
        return rooms.find((r) => r.id === constraint.room_id)?.name || 'Unknown Room'
      case 'holiday':
        return constraint.date_range || 'Holiday'
      case 'preferred_slot':
        return 'Preferred Slot Change'
    }
  }

  const getConstraintIcon = (type: Constraint['type']) => {
    switch (type) {
      case 'faculty_leave':
        return <Users size={14} />
      case 'room_unavailable':
        return <Home size={14} />
      case 'holiday':
        return <Calendar size={14} />
      case 'preferred_slot':
        return <Zap size={14} />
    }
  }

  const getConstraintColor = (type: Constraint['type']) => {
    switch (type) {
      case 'faculty_leave':
        return '#ec4899'
      case 'room_unavailable':
        return '#f59e0b'
      case 'holiday':
        return '#6366f1'
      case 'preferred_slot':
        return '#06b6d4'
    }
  }

  return (
    <section className="panel">
      <PanelTitle
        title="Constraint Changes"
        subtitle="Modify constraints and regenerate affected assignments"
      />

      {constraints.length > 0 && (
        <div className="constraints-summary">
          <div className="summary-stat">
            <strong>{constraints.length}</strong>
            <span>Constraint{constraints.length !== 1 ? 's' : ''}</span>
          </div>
        </div>
      )}

      {!showForm ? (
        <button
          className="secondary-btn full-width"
          onClick={() => setShowForm(true)}
          style={{ marginBottom: '1rem' }}
        >
          <Plus size={14} />
          Add Constraint
        </button>
      ) : (
        <div className="constraint-form">
          <div className="form-section">
            <label>
              <span>Constraint Type</span>
              <select
                value={formType}
                onChange={(e) => setFormType(e.target.value as Constraint['type'])}
              >
                <option value="faculty_leave">Faculty Leave</option>
                <option value="room_unavailable">Room Unavailable</option>
                <option value="holiday">Holiday</option>
                <option value="preferred_slot">Preferred Slot Change</option>
              </select>
            </label>
          </div>

          {(formType === 'faculty_leave') && (
            <div className="form-section">
              <label>
                <span>Faculty Member</span>
                <select
                  value={selectedFaculty}
                  onChange={(e) => setSelectedFaculty(e.target.value)}
                >
                  <option value="">Select Faculty</option>
                  {faculty.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}

          {(formType === 'room_unavailable') && (
            <div className="form-section">
              <label>
                <span>Room</span>
                <select
                  value={selectedRoom}
                  onChange={(e) => setSelectedRoom(e.target.value)}
                >
                  <option value="">Select Room</option>
                  {rooms.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}

          {(formType === 'holiday' || formType === 'preferred_slot') && (
            <div className="form-section">
              <label>
                <span>Date Range (optional)</span>
                <input
                  type="text"
                  value={dateRange}
                  onChange={(e) => setDateRange(e.target.value)}
                  placeholder="e.g., Jan 15-20 or Monday Period 3"
                />
              </label>
            </div>
          )}

          <div className="form-section">
            <label>
              <span>Reason</span>
              <textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Explain why this constraint is needed..."
                rows={3}
              />
            </label>
          </div>

          <div className="form-actions">
            <button
              className="secondary-btn"
              onClick={() => {
                setShowForm(false)
                setReason('')
                setDateRange('')
              }}
            >
              Cancel
            </button>
            <button
              className="primary-btn"
              onClick={handleAddConstraint}
              disabled={!reason.trim()}
            >
              Add Constraint
            </button>
          </div>
        </div>
      )}

      {constraints.length > 0 && (
        <>
          <div className="divider" />

          <div className="constraints-list">
            <h4 className="list-title">Applied Constraints ({constraints.length})</h4>
            {constraints.map((constraint) => (
              <div key={constraint.id} className="constraint-item">
                <div
                  className="constraint-icon"
                  style={{ color: getConstraintColor(constraint.type) }}
                >
                  {getConstraintIcon(constraint.type)}
                </div>
                <div className="constraint-details">
                  <strong className="constraint-label">
                    {constraint.type.split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ')}
                  </strong>
                  <div className="constraint-name">{getConstraintLabel(constraint)}</div>
                  <span className="constraint-reason">{constraint.reason}</span>
                  {constraint.date_range && (
                    <span className="constraint-date">{constraint.date_range}</span>
                  )}
                </div>
                <button
                  className="icon-btn danger"
                  onClick={() => handleRemoveConstraint(constraint.id)}
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>

          <div className="divider" />

          <div className="constraint-actions">
            <button
              className="secondary-btn full-width"
              onClick={() => setConstraints([])}
              disabled={loading}
            >
              Clear All
            </button>
            <button
              className="primary-btn full-width"
              onClick={() => onPartialRegenerate(constraints)}
              disabled={loading || constraints.length === 0}
            >
              <Zap size={14} />
              Regenerate Affected Sessions
            </button>
          </div>

          <div className="constraint-info">
            <AlertCircle size={14} />
            <span>
              Only sessions affected by these constraints will be regenerated, preserving other assignments.
            </span>
          </div>
        </>
      )}
    </section>
  )
}
