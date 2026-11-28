import type { TimetableEntry } from '../types'

export function splitList(value: string | undefined): string[] {
  if (!value) {
    return []
  }
  return value.split(',').map((item) => item.trim()).filter(Boolean)
}

export function formatValue(value: any): string {
  if (Array.isArray(value)) {
    const formatted = value.map(v => {
      // If it looks like a UUID, truncate it for display
      if (typeof v === 'string' && v.match(/^[0-9a-f]{8}-[0-9a-f]{4}-/i)) {
        return v.substring(0, 8) + '...'
      }
      return v
    })
    return formatted.join(', ')
  }
  if (value === null || value === undefined || value === '') {
    return '-'
  }
  return String(value)
}

export interface DiffRow {
  key: string
  current: TimetableEntry
  before: TimetableEntry | null
}

export function buildDiffRows(current: TimetableEntry[], source: TimetableEntry[]): DiffRow[] {
  const sourceMap = new Map(source.map((entry) => [entry.slot_id, entry]))
  return current
    .map((entry) => ({ key: entry.id, current: entry, before: sourceMap.get(entry.slot_id) ?? null }))
    .filter(({ current: entry, before }) => {
      if (!before) {
        return true
      }
      return before.subject_id !== entry.subject_id || before.faculty_id !== entry.faculty_id || before.room_id !== entry.room_id
    })
}