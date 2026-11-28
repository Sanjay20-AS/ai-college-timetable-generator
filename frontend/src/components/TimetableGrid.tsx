import type { TimetableEntry, TimeSlot } from '../types'
import { useMemo } from 'react'
import { BookOpen, Microscope, Users, MessageSquare, Briefcase, Lightbulb } from 'lucide-react'

function getEntryTone(entry: TimetableEntry): string {
  const code = (entry.subject_code ?? '').toUpperCase()
  const name = (entry.subject_name ?? '').toLowerCase()
  
  if (entry.is_relaxed) return 'relaxed'
  if (entry.subject_type === 'LAB' || code.endsWith('L') || name.includes('lab') || name.includes('project work')) return 'lab'
  if (name.includes('library')) return 'library'
  if (name.includes('placement')) return 'placement'
  if (name.includes('aptitude')) return 'aptitude'
  if (name.includes('seminar') || name.includes('workshop') || name.includes('guest lecture')) return 'seminar'
  if (name.includes('mentoring')) return 'mentoring'
  if (entry.subject_category === 'INSTITUTIONAL') return 'institutional'
  return 'theory'
}

function getSessionIcon(entry: TimetableEntry) {
  const tone = getEntryTone(entry)
  const size = 12
  
  switch (tone) {
    case 'theory':
      return <BookOpen size={size} />
    case 'lab':
      return <Microscope size={size} />
    case 'seminar':
      return <MessageSquare size={size} />
    case 'placement':
      return <Briefcase size={size} />
    case 'aptitude':
      return <Lightbulb size={size} />
    case 'library':
      return <BookOpen size={size} />
    case 'mentoring':
      return <Users size={size} />
    default:
      return null
  }
}

interface TimetableGridProps {
  entries: TimetableEntry[]
  timeslots: TimeSlot[]
  onCellClick: (entry: TimetableEntry) => void
}

export default function TimetableGrid({
  entries,
  timeslots,
  onCellClick,
}: TimetableGridProps) {
  const days: TimeSlot['day'][] = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT']
  // Always display the complete 7 teaching periods. Breaks and lunch are
  // display-only columns and do not correspond to backend time slots.
  const periods = useMemo(() => [1, 2, 3, 4, 5, 6, 7], [])
  const grouped = useMemo(() => {
    const map = new Map<string, TimetableEntry[]>()
    entries.forEach((entry) => {
      if (!entry.day || typeof entry.period_index !== 'number') return
      const key = `${entry.day}-${entry.period_index}`
      const list = map.get(key) ?? []
      list.push(entry)
      map.set(key, list)
    })
    return map
  }, [entries])

  if (!periods.length) {
    return <div className="muted-box">No timetable data available yet. Generate a timetable to see the grid.</div>
  }

  const gridStyle: React.CSSProperties = {
    gridTemplateColumns: `100px repeat(2, minmax(160px, 1fr)) 80px repeat(2, minmax(160px, 1fr)) 120px repeat(2, minmax(160px, 1fr)) 80px minmax(160px, 1fr)`,
  }

  const renderEntry = (entry: TimetableEntry) => {
    const tone = getEntryTone(entry)
    return (
      <button
        key={entry.id}
        type="button"
        className={`cell-entry tone-${tone}`}
        onClick={() => onCellClick(entry)}
        title={`${entry.subject_name} - ${entry.faculty_name} - ${entry.room_name}`}
      >
        <div className="entry-header">
          <div className="entry-icon">{getSessionIcon(entry)}</div>
          <strong className="entry-code">{entry.subject_code ?? entry.subject_name?.substring(0, 8)}</strong>
        </div>
        <div className="entry-subject">
          <span className="subject-name">{entry.subject_name}</span>
        </div>
        <div className="entry-details">
          <span className="faculty-name">{entry.faculty_name}</span>
          <span className="room-badge">{entry.room_name}</span>
        </div>
        {entry.is_relaxed && <div className="relaxed-badge">Relaxed</div>}
      </button>
    )
  }

  const renderPeriodCell = (day: TimeSlot['day'], period: number) => {
    const cellEntries = grouped.get(`${day}-${period}`) ?? []
    return (
      <div key={`${day}-${period}`} className="grid-cell">
        {cellEntries.map(renderEntry)}
        {!cellEntries.length && <span className="cell-empty">-</span>}
      </div>
    )
  }

  const renderBreakCell = (label: string, key: string) => (
    <div key={key} className="grid-cell grid-break-cell">
      <span className="cell-break">{label}</span>
    </div>
  )

  return (
    <div className="grid-wrapper">
      <div className="grid-shell" style={gridStyle}>
        <div className="grid-header-row" style={gridStyle}>
          <div className="grid-corner">Day / Period</div>
          {periods.slice(0, 2).map((period) => (
            <div key={period} className="grid-head"><div>Period {period}</div></div>
          ))}
          <div className="grid-head grid-break-head"><div>Break</div></div>
          {periods.slice(2, 4).map((period) => (
            <div key={period} className="grid-head"><div>Period {period}</div></div>
          ))}
          <div className="grid-head grid-lunch-head"><div>Lunch</div></div>
          {periods.slice(4, 6).map((period) => (
            <div key={period} className="grid-head"><div>Period {period}</div></div>
          ))}
          <div className="grid-head grid-break-head"><div>Break</div></div>
          <div className="grid-head"><div>Period 7</div></div>
        </div>
        {days.map((day) => (
          <div key={day} className="grid-row" style={gridStyle}>
            <div className="grid-day">{day}</div>
            {periods.slice(0, 2).map((period) => renderPeriodCell(day, period))}
            {renderBreakCell('Break', `${day}-break-2-3`)}
            {periods.slice(2, 4).map((period) => renderPeriodCell(day, period))}
            <div className="grid-cell grid-lunch-cell"><span className="cell-lunch">Lunch</span></div>
            {periods.slice(4, 6).map((period) => renderPeriodCell(day, period))}
            {renderBreakCell('Break', `${day}-break-6-7`)}
            {renderPeriodCell(day, 7)}
          </div>
        ))}
      </div>
    </div>
  )
}