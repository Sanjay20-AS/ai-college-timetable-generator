import { useEffect, useState } from 'react'
import apiClient from '../api/client'
import PanelTitle from '../components/PanelTitle'
import TimetableGrid from '../components/TimetableGrid'
import SemesterBadge from '../components/SemesterBadge'
import type { TimetableEntry, TimetableVersion, TimeSlot, ExplainResponse, StudentGroup } from '../types'

export default function Timetable() {
  const [versions, setVersions] = useState<TimetableVersion[]>([])
  const [selectedVersionId, setSelectedVersionId] = useState('')
  const [entries, setEntries] = useState<TimetableEntry[]>([])
  const [timeslots, setTimeslots] = useState<TimeSlot[]>([])
  const [groups, setGroups] = useState<StudentGroup[]>([])
  const [selectedGroupId, setSelectedGroupId] = useState('')
  const [loading, setLoading] = useState(true)
  const [selectedEntry, setSelectedEntry] = useState<TimetableEntry | null>(null)
  const [selectedExplanation, setSelectedExplanation] = useState('')
  const [selectedTrace, setSelectedTrace] = useState<ExplainResponse['trace'] | null>(null)
  const optimization = versions[0]?.summary_json ?? {}
  
  const selectedGroup = groups.find(g => g.id === selectedGroupId)

  useEffect(() => {
    let mounted = true

    const load = async () => {
      try {
        const [versionsRes, slotsRes, groupsRes] = await Promise.all([
          apiClient.get<TimetableVersion[]>('/timetable/versions'),
          apiClient.get<TimeSlot[]>('/timeslots/'),
          apiClient.get<StudentGroup[]>('/groups/'),
        ])
        if (!mounted) return

        setVersions(versionsRes.data)
        setTimeslots(slotsRes.data)
        setGroups(groupsRes.data)
        
        // Set first group as default
        const firstGroupId = groupsRes.data[0]?.id ?? ''
        setSelectedGroupId(firstGroupId)

        const versionId = versionsRes.data[0]?.id ?? ''
        setSelectedVersionId(versionId)
        if (versionId) {
          const timetableRes = await apiClient.get<{ entries: TimetableEntry[] }>(`/timetable/${versionId}`)
          if (!mounted) return
          setEntries(timetableRes.data.entries)
        }
      } finally {
        if (mounted) setLoading(false)
      }
    }

    load()
    return () => {
      mounted = false
    }
  }, [])

  const handleVersionChange = async (versionId: string) => {
    setSelectedVersionId(versionId)
    if (!versionId) {
      setEntries([])
      return
    }
    const response = await apiClient.get<{ entries: TimetableEntry[] }>(`/timetable/${versionId}`)
    setEntries(response.data.entries)
  }

  const isFallback = (optimization as any)?.fallback === true || String((optimization as any)?.generator ?? '').startsWith('greedy_')
  
  // Filter entries by selected group
  const filteredEntries = selectedGroupId 
    ? entries.filter(e => e.student_group_id === selectedGroupId)
    : entries

  return (
    <section className="stack">
      <div className="panel">
        <PanelTitle 
          title={selectedGroup ? `${selectedGroup.name} Timetable` : "Timetable"} 
          subtitle="Latest generated version" 
        />
        
        {selectedGroup && (
          <SemesterBadge 
            semester={selectedGroup.semester} 
            academicYear={selectedGroup.academic_year}
            className="mb-4"
          />
        )}
        
        <div className="stats-bar">
          <div className="stat-card"><span>Generation time</span><strong>{(optimization as any).generation_time_ms ?? 0} ms</strong></div>
          <div className="stat-card"><span>Hard constraints</span><strong>{(optimization as any).hard_constraints_satisfied ?? 0}</strong></div>
          <div className="stat-card"><span>Soft constraints</span><strong>{(optimization as any).soft_constraints_satisfied ?? 0}</strong></div>
          <div className="stat-card"><span>Student gaps</span><strong>{(optimization as any).student_gaps ?? 0}</strong></div>
          <div className="stat-card"><span>Faculty gaps</span><strong>{(optimization as any).faculty_gaps ?? 0}</strong></div>
          <div className="stat-card"><span>Room utilization</span><strong>{Math.round(Number((optimization as any).room_utilization ?? 0) * 100)}%</strong></div>
          <div className="stat-card"><span>Faculty utilization</span><strong>{Math.round(Number((optimization as any).faculty_utilization ?? 0) * 100)}%</strong></div>
          <div className="stat-card"><span>Optimization score</span><strong>{isFallback || (optimization as any).optimization_score == null ? 'N/A' : (optimization as any).optimization_score}</strong></div>
        </div>
        <div className="toolbar">
          <label>
            Student Group
            <select value={selectedGroupId} onChange={(event) => setSelectedGroupId(event.target.value)}>
              <option value="">All Groups</option>
              {groups.map((group) => (
                <option key={group.id} value={group.id}>
                  {group.name} {group.semester ? `(Sem ${group.semester})` : ''}
                </option>
              ))}
            </select>
          </label>
          <label>
            Version
            <select value={selectedVersionId} onChange={(event) => handleVersionChange(event.target.value)}>
              {versions.map((version) => (
                <option key={version.id} value={version.id}>
                  {version.id.slice(0, 8)} · {version.status} · {version.solver_status}
                </option>
              ))}
            </select>
          </label>
        </div>
        {loading ? <div className="muted-box">Loading timetable...</div> : <TimetableGrid entries={filteredEntries} timeslots={timeslots} onCellClick={async (entry) => { setSelectedEntry(entry); const response = await apiClient.post<ExplainResponse>('/explain/slot', { entry_id: entry.id }); setSelectedExplanation(response.data.explanation); setSelectedTrace(response.data.trace) }} />}
        {selectedEntry ? <div className="explanation-card"><strong>{selectedEntry.subject_code} - {selectedEntry.subject_name}</strong><p className="explanation-text">{selectedExplanation || 'Click a cell to see an AI explanation.'}</p>{selectedTrace ? <div className="stack"><div><strong>Subject:</strong> {selectedTrace.subject?.code} - {selectedTrace.subject?.name}</div><div><strong>Faculty:</strong> {selectedTrace.assigned_faculty?.name}</div><div><strong>Room:</strong> {selectedTrace.assigned_room?.name}</div><div><strong>Confidence:</strong> {Math.round((selectedTrace.confidence_score ?? 0) * 100)}%</div></div> : null}</div> : null}
      </div>
    </section>
  )
}
