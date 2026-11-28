import { Plus, Minus, Edit2 } from 'lucide-react'
import type { TimetableEntry } from '../types'
import PanelTitle from './PanelTitle'

interface VersionComparisonProps {
  currentEntries: TimetableEntry[]
  previousEntries: TimetableEntry[]
  showComparison: boolean
}

interface ComparisonStats {
  added: number
  removed: number
  modified: number
  total: number
}

export default function VersionComparison({
  currentEntries,
  previousEntries,
  showComparison,
}: VersionComparisonProps) {
  if (!showComparison || previousEntries.length === 0) {
    return null
  }

  // Build lookup maps
  const prevMap = new Map<string, TimetableEntry>()
  const currMap = new Map<string, TimetableEntry>()

  previousEntries.forEach((entry) => {
    const key = `${entry.student_group_id}:${entry.slot_id}`
    prevMap.set(key, entry)
  })

  currentEntries.forEach((entry) => {
    const key = `${entry.student_group_id}:${entry.slot_id}`
    currMap.set(key, entry)
  })

  // Calculate statistics
  const stats: ComparisonStats = {
    added: 0,
    removed: 0,
    modified: 0,
    total: Math.max(prevMap.size, currMap.size),
  }

  const addedEntries: TimetableEntry[] = []
  const removedEntries: TimetableEntry[] = []
  const modifiedEntries: { prev: TimetableEntry; curr: TimetableEntry }[] = []

  // Find added and modified
  currMap.forEach((currEntry, key) => {
    const prevEntry = prevMap.get(key)
    if (!prevEntry) {
      stats.added++
      addedEntries.push(currEntry)
    } else if (
      prevEntry.faculty_id !== currEntry.faculty_id ||
      prevEntry.room_id !== currEntry.room_id ||
      prevEntry.subject_id !== currEntry.subject_id
    ) {
      stats.modified++
      modifiedEntries.push({ prev: prevEntry, curr: currEntry })
    }
  })

  // Find removed
  prevMap.forEach((prevEntry, key) => {
    if (!currMap.has(key)) {
      stats.removed++
      removedEntries.push(prevEntry)
    }
  })

  return (
    <section className="comparison-panel">
      <PanelTitle
        title="Version Comparison"
        subtitle={`Showing ${stats.added + stats.removed + stats.modified} changes`}
      />

      {/* Summary Stats */}
      <div className="comparison-stats">
        <div className="stat-item added">
          <Plus size={14} />
          <span>Added</span>
          <strong>{stats.added}</strong>
        </div>
        <div className="stat-item modified">
          <Edit2 size={14} />
          <span>Modified</span>
          <strong>{stats.modified}</strong>
        </div>
        <div className="stat-item removed">
          <Minus size={14} />
          <span>Removed</span>
          <strong>{stats.removed}</strong>
        </div>
      </div>

      <div className="comparison-divider" />

      {/* Added Entries */}
      {addedEntries.length > 0 && (
        <>
          <div className="comparison-section">
            <h4 className="section-title">
              <Plus size={14} /> New Assignments ({addedEntries.length})
            </h4>
            <div className="entry-list">
              {addedEntries.slice(0, 5).map((entry, idx) => (
                <div key={idx} className="entry-item added">
                  <div className="entry-info">
                    <strong>{entry.subject_code}</strong>
                    <span>{entry.subject_name}</span>
                  </div>
                  <div className="entry-meta">
                    <span className="faculty-tag">{entry.faculty_name?.split(' ').pop()}</span>
                    <span className="room-tag">{entry.room_name}</span>
                    <span className="slot-tag">{entry.day} P{entry.period_index}</span>
                  </div>
                </div>
              ))}
              {addedEntries.length > 5 && (
                <div className="entry-overflow">+{addedEntries.length - 5} more</div>
              )}
            </div>
          </div>

          <div className="comparison-divider" />
        </>
      )}

      {/* Modified Entries */}
      {modifiedEntries.length > 0 && (
        <>
          <div className="comparison-section">
            <h4 className="section-title">
              <Edit2 size={14} /> Changed Assignments ({modifiedEntries.length})
            </h4>
            <div className="entry-list">
              {modifiedEntries.slice(0, 5).map((item, idx) => (
                <div key={idx} className="entry-item modified">
                  <div className="entry-info">
                    <strong>{item.curr.subject_code}</strong>
                    <span>{item.curr.subject_name}</span>
                  </div>
                  <div className="entry-changes">
                    {item.prev.faculty_id !== item.curr.faculty_id && (
                      <div className="change-row">
                        <span className="label">Faculty:</span>
                        <span className="old">{item.prev.faculty_name?.split(' ').pop()}</span>
                        <span className="arrow">→</span>
                        <span className="new">{item.curr.faculty_name?.split(' ').pop()}</span>
                      </div>
                    )}
                    {item.prev.room_id !== item.curr.room_id && (
                      <div className="change-row">
                        <span className="label">Room:</span>
                        <span className="old">{item.prev.room_name}</span>
                        <span className="arrow">→</span>
                        <span className="new">{item.curr.room_name}</span>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {modifiedEntries.length > 5 && (
                <div className="entry-overflow">+{modifiedEntries.length - 5} more</div>
              )}
            </div>
          </div>

          <div className="comparison-divider" />
        </>
      )}

      {/* Removed Entries */}
      {removedEntries.length > 0 && (
        <div className="comparison-section">
          <h4 className="section-title">
            <Minus size={14} /> Removed Assignments ({removedEntries.length})
          </h4>
          <div className="entry-list">
            {removedEntries.slice(0, 5).map((entry, idx) => (
              <div key={idx} className="entry-item removed">
                <div className="entry-info">
                  <strong>{entry.subject_code}</strong>
                  <span>{entry.subject_name}</span>
                </div>
                <div className="entry-meta">
                  <span className="faculty-tag">{entry.faculty_name?.split(' ').pop()}</span>
                  <span className="room-tag">{entry.room_name}</span>
                  <span className="slot-tag">{entry.day} P{entry.period_index}</span>
                </div>
              </div>
            ))}
            {removedEntries.length > 5 && (
              <div className="entry-overflow">+{removedEntries.length - 5} more</div>
            )}
          </div>
        </div>
      )}

      {stats.added === 0 && stats.modified === 0 && stats.removed === 0 && (
        <div className="muted-box">No changes between versions.</div>
      )}
    </section>
  )
}
