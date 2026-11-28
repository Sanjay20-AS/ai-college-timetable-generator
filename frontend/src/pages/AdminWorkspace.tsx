import { useEffect, useState, useRef } from 'react'
import { BookOpen, Users, ShieldCheck, Grid2x2, CalendarDays, LogOut, Loader2, BarChart3 } from 'lucide-react'
import apiClient from '../api/client'
import type {
  DashboardSummary,
  Department,
  ExplainResponse,
  Faculty,
  GenerationJob,
  Room,
  StudentGroup,
  Subject,
  TimeSlot,
  TimetableEntry,
  TimetableVersion,
  UserProfile,
  ValidationReport,
} from '../types'
import type { Constraint } from '../types/constraints'
import MetricCard from '../components/MetricCard'
import PanelTitle from '../components/PanelTitle'
import CrudSection from '../components/CrudSection'
import TimetableGrid from '../components/TimetableGrid'
import ConfirmationDialog from '../components/ConfirmationDialog'
import GenerationStatistics from '../components/GenerationStatistics'
import SlotDetailsPanel from '../components/SlotDetailsPanel'
import VersionComparison from '../components/VersionComparison'
import TimetableReports from '../components/TimetableReports'
import EnhancedConstraintChanger from '../components/EnhancedConstraintChanger'
import { splitList } from '../utils/helpers'

type Tab = 'Dashboard' | 'Data Setup' | 'Generate' | 'Timetable' | 'Reports'

const TABS: Tab[] = ['Dashboard', 'Data Setup', 'Generate', 'Timetable', 'Reports']

const entityTabs = ['Departments', 'Faculty', 'Subjects', 'Rooms', 'Student Groups']

interface AdminWorkspaceProps {
  profile: UserProfile
  onLogout: () => void
}

export default function AdminWorkspace({ profile, onLogout }: AdminWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<Tab>('Dashboard')
  const [loading, setLoading] = useState(false)
  const [summary, setSummary] = useState<DashboardSummary | null>(null)
  const [validation, setValidation] = useState<ValidationReport | null>(null)
  const [departments, setDepartments] = useState<Department[]>([])
  const [faculty, setFaculty] = useState<Faculty[]>([])
  const [subjects, setSubjects] = useState<Subject[]>([])
  const [rooms, setRooms] = useState<Room[]>([])
  const [groups, setGroups] = useState<StudentGroup[]>([])
  const [timeslots, setTimeslots] = useState<TimeSlot[]>([])
  const [versions, setVersions] = useState<TimetableVersion[]>([])
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null)
  const [timetableEntries, setTimetableEntries] = useState<TimetableEntry[]>([])
  const [sourceEntries, setSourceEntries] = useState<TimetableEntry[]>([])
  const [regenSummary, setRegenSummary] = useState<Record<string, any> | null>(null)

  const [showDataEntity, setShowDataEntity] = useState('Departments')
  const [selectedEntry, setSelectedEntry] = useState<TimetableEntry | null>(null)
  const [selectedExplanation, setSelectedExplanation] = useState<string | null>(null)
  const [selectedTrace, setSelectedTrace] = useState<ExplainResponse['trace'] | null>(null)
  const [explaining, setExplaining] = useState(false)

  const [generationJob, setGenerationJob] = useState<GenerationJob | null>(null)
  const [generationStartTime, setGenerationStartTime] = useState<number | null>(null)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [generationNote, setGenerationNote] = useState('')

  const [confirmOpen, setConfirmOpen] = useState(false)
  const [confirmAction, setConfirmAction] = useState<(() => void) | null>(null)
  const [confirmTitle, setConfirmTitle] = useState('')
  const [confirmMessage, setConfirmMessage] = useState('')
  const [confirmDanger, setConfirmDanger] = useState(false)

  const [departmentFilter, setDepartmentFilter] = useState<string>('')
  const [groupFilter, setGroupFilter] = useState<string>('')
  const [constraints, setConstraints] = useState<Constraint[]>([])

  const elapsedIntervalRef = useRef<number | null>(null)

  const activeVersion = versions[0] ?? null

  useEffect(() => {
    bootstrap()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!generationJob || (generationJob.status !== 'running' && generationJob.status !== 'queued')) {
      return
    }
    const pollInterval = window.setInterval(async () => {
      try {
        const response = await apiClient.get<GenerationJob>(`/timetable/status/${generationJob.job_id}`)
        setGenerationJob(response.data)
        if (response.data.status === 'completed' && response.data.version_id) {
          window.clearInterval(pollInterval)
          await refreshVersions(response.data.version_id)
          setActiveTab('Timetable')
          stopElapsedTimer()
        }
        if (response.data.status === 'failed') {
          setGenerationNote(response.data.message || 'Timetable generation failed.')
          window.clearInterval(pollInterval)
          stopElapsedTimer()
        }
      } catch {
        window.clearInterval(pollInterval)
        stopElapsedTimer()
      }
    }, 2500)
    return () => window.clearInterval(pollInterval)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [generationJob?.job_id])

  const startElapsedTimer = () => {
    const startTime = Date.now()
    setGenerationStartTime(startTime)
    setElapsedSeconds(0)
    if (elapsedIntervalRef.current) window.clearInterval(elapsedIntervalRef.current)
    elapsedIntervalRef.current = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - startTime) / 1000))
    }, 1000)
  }

  const stopElapsedTimer = () => {
    if (elapsedIntervalRef.current) {
      window.clearInterval(elapsedIntervalRef.current)
      elapsedIntervalRef.current = null
    }
    setGenerationStartTime(null)
  }

  const bootstrap = async () => {
    setLoading(true)
    try {
      const [summaryRes, validationRes] = await Promise.all([
        apiClient.get<DashboardSummary>('/dashboard/summary'),
        apiClient.get<ValidationReport>('/data/validate'),
      ])
      setSummary(summaryRes.data)
      setValidation(validationRes.data)
      await refreshAllData()
      await refreshVersions()
      // Load constraints from localStorage
      const savedConstraints = localStorage.getItem('timetable-constraints')
      if (savedConstraints) {
        try {
          setConstraints(JSON.parse(savedConstraints))
        } catch {
          // Ignore parsing errors
        }
      }
    } finally {
      setLoading(false)
    }
  }

  // ===== CONSTRAINT MANAGEMENT =====
  const handleAddConstraint = (constraint: Constraint) => {
    const newConstraints = [...constraints, constraint]
    setConstraints(newConstraints)
    localStorage.setItem('timetable-constraints', JSON.stringify(newConstraints))
  }

  const handleUpdateConstraint = (id: string, updatedConstraint: Constraint) => {
    const newConstraints = constraints.map((c) => (c.id === id ? updatedConstraint : c))
    setConstraints(newConstraints)
    localStorage.setItem('timetable-constraints', JSON.stringify(newConstraints))
  }

  const handleDeleteConstraint = (id: string) => {
    const newConstraints = constraints.filter((c) => c.id !== id)
    setConstraints(newConstraints)
    localStorage.setItem('timetable-constraints', JSON.stringify(newConstraints))
  }

  const handleToggleConstraint = (id: string, enabled: boolean) => {
    const newConstraints = constraints.map((c) => (c.id === id ? { ...c, enabled } : c))
    setConstraints(newConstraints)
    localStorage.setItem('timetable-constraints', JSON.stringify(newConstraints))
  }

  const handleRegenerateWithConstraints = async (activeConstraints: Constraint[]) => {
    // This will be implemented in Task 7 (integrate with backend)
    // For now, just call the regular generate with the constraints passed
    setGenerationNote(`Will regenerate with ${activeConstraints.length} active constraint${activeConstraints.length !== 1 ? 's' : ''}...`)
    // Call handleGenerate which will pass constraints to backend
  }

  const refreshAllData = async () => {
    const [deptRes, facultyRes, subjectRes, roomRes, groupRes, slotRes] = await Promise.all([
      apiClient.get<Department[]>('/departments/'),
      apiClient.get<Faculty[]>('/faculty/'),
      apiClient.get<Subject[]>('/subjects/'),
      apiClient.get<Room[]>('/rooms/'),
      apiClient.get<StudentGroup[]>('/student-groups/'),
      apiClient.get<TimeSlot[]>('/timeslots/'),
    ])
    setDepartments(deptRes.data)
    setFaculty(facultyRes.data)
    setSubjects(subjectRes.data)
    setRooms(roomRes.data)
    setGroups(groupRes.data)
    setTimeslots(slotRes.data)
  }

  const refreshVersions = async (preferredVersionId?: string) => {
    const response = await apiClient.get<TimetableVersion[]>('/timetable/versions')
    setVersions(response.data)
    const selected = preferredVersionId ?? response.data[0]?.id ?? null
    setSelectedVersionId(selected)
    if (selected) {
      const version = response.data.find((item) => item.id === selected) ?? null
      await fetchVersionEntries(selected)
      if (version?.source_version_id) {
        const source = await apiClient.get<{ entries: TimetableEntry[] }>(`/timetable/${version.source_version_id}`)
        setSourceEntries(source.data.entries)
        setRegenSummary(compareVersions(timetableEntries, source.data.entries))
      } else {
        setSourceEntries([])
        setRegenSummary(null)
      }
    }
  }

  const fetchVersionEntries = async (versionId: string) => {
    const response = await apiClient.get<{ entries: TimetableEntry[] }>(`/timetable/${versionId}`)
    setSelectedVersionId(versionId)
    setSelectedEntry(null)
    setSelectedExplanation(null)
    setSelectedTrace(null)
    setTimetableEntries(response.data.entries)
    const version = versions.find((item) => item.id === versionId) ?? null
    if (version?.source_version_id) {
      const source = await apiClient.get<{ entries: TimetableEntry[] }>(`/timetable/${version.source_version_id}`)
      setSourceEntries(source.data.entries)
      setRegenSummary(compareVersions(response.data.entries, source.data.entries))
    } else {
      setSourceEntries([])
      setRegenSummary(null)
    }
  }

  const handleGenerate = async () => {
    setLoading(true)
    setGenerationNote('')
    try {
      // Get only enabled constraints
      const activeConstraints = constraints.filter((c) => c.enabled !== false)
      
      const response = await apiClient.post<GenerationJob>('/timetable/generate', {
        timeout_seconds: 120,
        prefer_partial: false,
        constraints: activeConstraints,
      })
      setGenerationJob({ ...response.data, status: 'queued' })
      startElapsedTimer()
    } finally {
      setLoading(false)
    }
  }

  const handleDeleteEntity = async (entity: string, id: string) => {
    setConfirmTitle('Delete Record')
    setConfirmMessage('This action cannot be undone. Are you sure?')
    setConfirmDanger(true)
    setConfirmAction(async () => {
      await apiClient.delete(`/${entity}/${id}`)
      await refreshAllData()
    })
    setConfirmOpen(true)
  }

  const createEntity = async (entity: string, payload: Record<string, any>) => {
    setLoading(true)
    try {
      await apiClient.post(`/${entity}/`, payload)
      await refreshAllData()
    } finally {
      setLoading(false)
    }
  }

  const updateEntity = async (entity: string, id: string, payload: Record<string, any>) => {
    setLoading(true)
    try {
      await apiClient.put(`/${entity}/${id}`, payload)
      await refreshAllData()
    } finally {
      setLoading(false)
    }
  }

  const requestExplainability = async (entry: TimetableEntry) => {
    setSelectedEntry(entry)
    setSelectedExplanation(null)
    setExplaining(true)
    try {
      const response = await apiClient.post<ExplainResponse>('/explain/slot', { entry_id: entry.id })
      setSelectedExplanation(response.data.explanation)
      setSelectedTrace(response.data.trace)
    } catch {
      setSelectedExplanation('Unable to generate explanation at this time.')
    } finally {
      setExplaining(false)
    }
  }

  const handlePartialRegeneration = async () => {
    if (!selectedEntry || !selectedVersionId) return
    setLoading(true)
    try {
      const response = await apiClient.post<GenerationJob>(`/timetable/${selectedVersionId}/regenerate`, {
        affected_faculty_ids: [selectedEntry.faculty_id],
        timeout_seconds: 90,
      })
      setGenerationJob(response.data)
      setGenerationNote('Partial regeneration queued for affected faculty.')
    } finally {
      setLoading(false)
    }
  }

  const getEntryKey = (entry: TimetableEntry) => `${entry.student_group_id}:${entry.slot_id}`

  const compareVersions = (current: TimetableEntry[], source: TimetableEntry[]) => {
    const sourceMap = new Map(source.map((entry) => [getEntryKey(entry), entry]))
    let added = 0
    let removed = 0
    let modified = 0
    current.forEach((entry) => {
      const prior = sourceMap.get(getEntryKey(entry))
      if (!prior) {
        added += 1
        return
      }
      if (prior.faculty_id !== entry.faculty_id || prior.room_id !== entry.room_id || prior.subject_id !== entry.subject_id) {
        modified += 1
      }
      sourceMap.delete(getEntryKey(entry))
    })
    removed = sourceMap.size
    return { added, removed, modified, changedCells: added + removed + modified }
  }

  const filteredEntries = timetableEntries.filter((entry) => {
    if (departmentFilter && entry.student_group_id) {
      const group = groups.find((g) => g.id === entry.student_group_id)
      if (group?.department_id !== departmentFilter) return false
    }
    if (groupFilter && entry.student_group_id !== groupFilter) return false
    return true
  })

  const renderDashboard = () => (
    <section className="page-grid">
      <div className="card-grid">
        <MetricCard title="Departments" value={summary?.departments ?? departments.length} icon={<BookOpen size={18} />} />
        <MetricCard title="Faculty" value={summary?.faculty ?? faculty.length} icon={<Users size={18} />} />
        <MetricCard title="Subjects" value={summary?.subjects ?? subjects.length} icon={<ShieldCheck size={18} />} />
        <MetricCard title="Rooms" value={summary?.rooms ?? rooms.length} icon={<Grid2x2 size={18} />} />
        <MetricCard title="Student Groups" value={summary?.student_groups ?? groups.length} icon={<CalendarDays size={18} />} />
      </div>
      <div className="panel-row">
        <section className="panel">
          <PanelTitle title="Generation Status" subtitle="Async job-based solve with elapsed-time feedback" />
          <div className="stack">
            <div className="status-line">
              <strong>{generationJob?.status ?? 'idle'}</strong>
              <span>
                {generationJob?.status === 'running' || generationJob?.status === 'queued'
                  ? `Solving... ${elapsedSeconds}s elapsed`
                  : generationJob?.message ?? 'Ready to generate a timetable'}
              </span>
            </div>
            <button
              className="primary-btn"
              onClick={handleGenerate}
              disabled={loading || (generationJob?.status === 'running' || generationJob?.status === 'queued') || (validation ? !validation.ready_to_generate : false)}
            >
              {generationJob?.status === 'running' || generationJob?.status === 'queued' ? (
                <><Loader2 className="spin" size={16} /> Generating...</>
              ) : (
                'Generate Timetable'
              )}
            </button>
            {generationNote ? <div className="alert info">{generationNote}</div> : null}
            {validation ? (
              <div className="validation-box">
                <strong>{validation.ready_to_generate ? 'Ready to generate' : 'Fix blockers first'}</strong>
                <ul>
                  {validation.blockers.map((item) => <li key={item}>{item}</li>)}
                  {validation.warnings.map((item) => <li key={item}>{item}</li>)}
                </ul>
              </div>
            ) : null}
          </div>
        </section>
        <section className="panel">
          <PanelTitle title="Demo Accounts" subtitle="Seeded login identities" />
          <div className="account-grid">
            <div>Admin · admin@college.edu</div>
            <div>Coordinator · coordinator@college.edu</div>
            <div>Faculty · faculty@college.edu</div>
            <div>Student · cse3a@college.edu</div>
          </div>
        </section>
      </div>
    </section>
  )

  const renderDataSetup = () => (
    <section className="stack">
      <div className="entity-tabs">
        {entityTabs.map((tab) => (
          <button key={tab} className={tab === showDataEntity ? 'tab active' : 'tab'} onClick={() => setShowDataEntity(tab)}>
            {tab}
          </button>
        ))}
      </div>
      {showDataEntity === 'Departments' && (
        <CrudSection
          title="Departments"
          subtitle="Department master data"
          rows={departments}
          fields={[
            { key: 'name', label: 'Name', type: 'text' },
            { key: 'code', label: 'Code', type: 'text' },
          ]}
          buildPayload={(values) => ({ name: values.name, code: values.code })}
          onCreate={(payload) => createEntity('departments', payload)}
          onUpdate={(id, payload) => updateEntity('departments', id, payload)}
          onDelete={(id) => handleDeleteEntity('departments', id)}
        />
      )}
      {showDataEntity === 'Faculty' && (
        <CrudSection
          title="Faculty"
          subtitle="Expertise, workload, and availability"
          rows={faculty}
          fields={[
            { key: 'name', label: 'Name', type: 'text' },
            { key: 'email', label: 'Email', type: 'text' },
            { key: 'designation', label: 'Designation', type: 'text' },
            { 
              key: 'department_id', 
              label: 'Department', 
              type: 'select', 
              options: departments.map((d) => ({ value: d.id, label: `${d.code} · ${d.name}` })),
              displayMap: Object.fromEntries(departments.map((d) => [d.id, `${d.code} · ${d.name}`]))
            },
            { key: 'max_hours_per_week', label: 'Max Hours/Week', type: 'number' },
            { key: 'max_hours_per_day', label: 'Max Hours/Day', type: 'number' },
            { 
              key: 'expertise_subject_ids', 
              label: 'Expertise Subject IDs', 
              type: 'textarea',
              displayMap: Object.fromEntries(subjects.map((s) => [s.id, `${s.code} (${s.name})`]))
            },
          ]}
          buildPayload={(values) => ({
            name: values.name,
            email: values.email,
            designation: values.designation,
            department_id: values.department_id,
            max_hours_per_week: Number(values.max_hours_per_week || 18),
            max_hours_per_day: Number(values.max_hours_per_day || 4),
            expertise_subject_ids: splitList(values.expertise_subject_ids),
          })}
          onCreate={(payload) => createEntity('faculty', payload)}
          onUpdate={(id, payload) => updateEntity('faculty', id, payload)}
          onDelete={(id) => handleDeleteEntity('faculty', id)}
        />
      )}
      {showDataEntity === 'Subjects' && (
        <CrudSection
          title="Subjects"
          subtitle="Credit hours, weekly sessions, and room type rules"
          rows={subjects}
          fields={[
            { key: 'name', label: 'Name', type: 'text' },
            { key: 'code', label: 'Code', type: 'text' },
            { 
              key: 'department_id', 
              label: 'Department', 
              type: 'select', 
              options: departments.map((d) => ({ value: d.id, label: `${d.code} · ${d.name}` })),
              displayMap: Object.fromEntries(departments.map((d) => [d.id, `${d.code} · ${d.name}`]))
            },
            { key: 'credit_hours', label: 'Credit Hours', type: 'number' },
            { key: 'sessions_per_week', label: 'Sessions/Week', type: 'number' },
            { key: 'type', label: 'Type', type: 'select', options: ['THEORY', 'LAB'].map((item) => ({ value: item, label: item })) },
            { key: 'requires_room_type', label: 'Room Type', type: 'select', options: ['LECTURE_HALL', 'LAB'].map((item) => ({ value: item, label: item })) },
          ]}
          buildPayload={(values) => ({
            name: values.name,
            code: values.code,
            department_id: values.department_id,
            credit_hours: Number(values.credit_hours || 3),
            sessions_per_week: Number(values.sessions_per_week || 3),
            type: values.type,
            requires_room_type: values.requires_room_type,
          })}
          onCreate={(payload) => createEntity('subjects', payload)}
          onUpdate={(id, payload) => updateEntity('subjects', id, payload)}
          onDelete={(id) => handleDeleteEntity('subjects', id)}
        />
      )}
      {showDataEntity === 'Rooms' && (
        <CrudSection
          title="Rooms"
          subtitle="Lecture halls, labs, and libraries"
          rows={rooms}
          fields={[
            { key: 'name', label: 'Name', type: 'text' },
            { key: 'type', label: 'Type', type: 'select', options: ['LECTURE_HALL', 'LAB', 'LIBRARY'].map((item) => ({ value: item, label: item })) },
            { key: 'capacity', label: 'Capacity', type: 'number' },
            { key: 'equipment_tags', label: 'Equipment Tags', type: 'textarea' },
          ]}
          buildPayload={(values) => ({
            name: values.name,
            type: values.type,
            capacity: Number(values.capacity || 0),
            equipment_tags: splitList(values.equipment_tags),
          })}
          onCreate={(payload) => createEntity('rooms', payload)}
          onUpdate={(id, payload) => updateEntity('rooms', id, payload)}
          onDelete={(id) => handleDeleteEntity('rooms', id)}
        />
      )}
      {showDataEntity === 'Student Groups' && (
        <CrudSection
          title="Student Groups"
          subtitle="Sections and curriculum mapping"
          rows={groups}
          fields={[
            { key: 'name', label: 'Name', type: 'text' },
            { 
              key: 'department_id', 
              label: 'Department', 
              type: 'select', 
              options: departments.map((d) => ({ value: d.id, label: `${d.code} · ${d.name}` })),
              displayMap: Object.fromEntries(departments.map((d) => [d.id, `${d.code} · ${d.name}`]))
            },
            { key: 'size', label: 'Size', type: 'number' },
            { 
              key: 'subject_ids', 
              label: 'Subject IDs', 
              type: 'textarea',
              displayMap: Object.fromEntries(subjects.map((s) => [s.id, `${s.code} (${s.name})`]))
            },
          ]}
          buildPayload={(values) => ({
            name: values.name,
            department_id: values.department_id,
            size: Number(values.size || 0),
            subject_ids: splitList(values.subject_ids),
          })}
          onCreate={(payload) => createEntity('student-groups', payload)}
          onUpdate={(id, payload) => updateEntity('student-groups', id, payload)}
          onDelete={(id) => handleDeleteEntity('student-groups', id)}
        />
      )}
    </section>
  )

  const renderGenerate = () => (
    <section className="stack">
      <EnhancedConstraintChanger
        faculty={faculty}
        rooms={rooms}
        groups={groups}
        subjects={subjects}
        timeslots={timeslots}
        constraints={constraints}
        onAddConstraint={handleAddConstraint}
        onUpdateConstraint={handleUpdateConstraint}
        onDeleteConstraint={handleDeleteConstraint}
        onToggleConstraint={handleToggleConstraint}
        onRegenerateWithConstraints={handleRegenerateWithConstraints}
        loading={loading}
      />
      <div className="panel-row">
        <section className="panel">
          <PanelTitle title="Generate Timetable" subtitle="Async CP-SAT solve with elapsed-time feedback" />
          <div className="stack">
            <button
              className="primary-btn"
              onClick={handleGenerate}
              disabled={loading || generationJob?.status === 'running' || generationJob?.status === 'queued' || (validation ? !validation.ready_to_generate : false)}
            >
              {generationJob?.status === 'running' || generationJob?.status === 'queued' ? (
                <><Loader2 className="spin" size={16} /> Generating...</>
              ) : (
                'Generate Timetable'
              )}
            </button>
            <div className="status-line">
              <strong>{generationJob?.status ?? 'idle'}</strong>
              <span>
                {(generationJob?.status === 'running' || generationJob?.status === 'queued')
                  ? `Solving... ${elapsedSeconds}s elapsed`
                  : generationJob?.message ?? 'No active job'}
              </span>
            </div>
            {generationNote ? <div className="alert info">{generationNote}</div> : null}
            {generationJob?.conflict_report && (generationJob.conflict_report.blockers?.length > 0 || generationJob.conflict_report.warnings?.length > 0) ? (
              <div className="validation-box" style={{ borderColor: 'var(--red-400)', backgroundColor: 'var(--red-50)' }}>
                <strong style={{ color: 'var(--red-700)' }}>Constraint Conflict Report</strong>
                <div style={{ marginTop: '0.5rem', fontSize: '0.85rem' }}>
                  {generationJob.conflict_report.blockers?.length > 0 && (
                    <div style={{ marginBottom: '0.5rem' }}>
                      <strong style={{ color: 'var(--red-800)' }}>Blocking Constraints (Infeasible):</strong>
                      <ul style={{ color: 'var(--red-900)', marginTop: '0.25rem', paddingLeft: '1.2rem' }}>
                        {generationJob.conflict_report.blockers.map((b: string, i: number) => <li key={i}>{b}</li>)}
                      </ul>
                    </div>
                  )}
                  {generationJob.conflict_report.warnings?.length > 0 && (
                    <div>
                      <strong style={{ color: 'var(--amber-800)' }}>Warnings & Suggested Fixes:</strong>
                      <ul style={{ color: 'var(--amber-900)', marginTop: '0.25rem', paddingLeft: '1.2rem' }}>
                        {generationJob.conflict_report.warnings.map((w: string, i: number) => <li key={i}>{w}</li>)}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            ) : null}
            {validation ? (
              <div className="validation-box">
                <strong>{validation.ready_to_generate ? 'Ready to generate' : 'Fix blockers first'}</strong>
                <ul>
                  {validation.blockers.map((item) => <li key={item}>{item}</li>)}
                  {validation.warnings.map((item) => <li key={item}>{item}</li>)}
                </ul>
              </div>
            ) : null}
          </div>
        </section>
        <section className="panel">
          <PanelTitle title="Latest Version" subtitle="Current timetable version status" />
          <div className="stack">
            <div className="status-line">
              <strong>{activeVersion?.solver_status ?? 'UNKNOWN'}</strong>
              <span>{activeVersion?.status ?? 'No version yet'}</span>
            </div>
            {activeVersion?.generation_time_ms ? (
              <div className="metric-row">
                <span>Generation time</span>
                <strong>{activeVersion.generation_time_ms}ms</strong>
              </div>
            ) : null}
          </div>
        </section>
      </div>
    </section>
  )

  const optimization = activeVersion?.summary_json ?? {}

  const renderTimetable = () => (
    <>
      {regenSummary && (
        <VersionComparison
          currentEntries={timetableEntries}
          previousEntries={sourceEntries}
          showComparison={true}
        />
      )}
      <section className="panel-row">
        <section className="panel">
          <GenerationStatistics version={activeVersion} />
          <div className="toolbar">
            <label>
              Department
              <select value={departmentFilter} onChange={(e) => setDepartmentFilter(e.target.value)}>
                <option value="">All Departments</option>
                {departments.map((dept) => <option key={dept.id} value={dept.id}>{dept.name}</option>)}
              </select>
            </label>
            <label>
              Student Group
              <select value={groupFilter} onChange={(e) => setGroupFilter(e.target.value)}>
                <option value="">All Groups</option>
                {groups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}
              </select>
            </label>
            <label>
              Version
              <select value={selectedVersionId ?? ''} onChange={(e) => fetchVersionEntries(e.target.value)}>
                {versions.map((version) => <option key={version.id} value={version.id}>{version.id.slice(0, 8)} · {version.status} · {version.solver_status}</option>)}
              </select>
            </label>
          </div>
          <PanelTitle title="Timetable Grid" subtitle="Weekly schedule overview" />
          <TimetableGrid
            entries={filteredEntries}
            timeslots={timeslots}
            onCellClick={(entry) => {
              setSelectedEntry(entry)
              setSelectedExplanation(null)
              setSelectedTrace(null)
            }}
          />
        </section>
        <SlotDetailsPanel
          entry={selectedEntry}
          onExplain={requestExplainability}
          onPartialRegenerate={handlePartialRegeneration}
          explanation={selectedExplanation}
          trace={selectedTrace}
          explaining={explaining}
        />
      </section>
    </>
  )

  return (
    <div className="workspace-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">AI</div>
          <div>
            <h2>Timetable AI</h2>
            <p>ADMIN</p>
          </div>
        </div>
        <nav>
          {TABS.map((tab) => (
            <button key={tab} className={tab === activeTab ? 'nav-item active' : 'nav-item'} onClick={() => setActiveTab(tab)}>
              {tab === 'Dashboard' ? <Grid2x2 size={16} /> : null}
              {tab === 'Data Setup' ? <BookOpen size={16} /> : null}
              {tab === 'Generate' ? <ShieldCheck size={16} /> : null}
              {tab === 'Timetable' ? <CalendarDays size={16} /> : null}
              {tab === 'Reports' ? <BarChart3 size={16} /> : null}
              <span>{tab}</span>
            </button>
          ))}
        </nav>
        <button onClick={onLogout} className="nav-item logout">
          <LogOut size={16} />
          <span>Logout</span>
        </button>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div>
            <div className="eyebrow">Automatic College Timetable Generation System Using AI</div>
            <h1>{activeTab}</h1>
            <p>Signed in as {profile.name} · {profile.email}</p>
          </div>
          <div className="top-actions">
            <span className="pill">Admin</span>
            {summary ? <span className="pill muted">{summary.published_versions} published versions</span> : null}
          </div>
        </header>

        {activeTab === 'Dashboard' && renderDashboard()}
        {activeTab === 'Data Setup' && renderDataSetup()}
        {activeTab === 'Generate' && renderGenerate()}
        {activeTab === 'Timetable' && renderTimetable()}
        {activeTab === 'Reports' && (
          <section className="stack">
            <TimetableReports
              version={activeVersion}
              entries={timetableEntries}
              faculty={faculty}
              rooms={rooms}
            />
          </section>
        )}
      </main>

      <ConfirmationDialog
        title={confirmTitle}
        message={confirmMessage}
        open={confirmOpen}
        dangerous={confirmDanger}
        onConfirm={() => { confirmAction?.(); setConfirmOpen(false) }}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  )
}
