import { useEffect, useState } from 'react'
import { CalendarDays, Bell, Grid2x2, History, LogOut, BookOpen, Users, ShieldCheck, Send } from 'lucide-react'
import apiClient from '../api/client'
import type { UserProfile, Department, Faculty, TimetableVersion, TimetableEntry, ChangeRequest, Notification, ReportResponse, TimeSlot } from '../types'
import PanelTitle from '../components/PanelTitle'
import TimetableGrid from '../components/TimetableGrid'
import MetricCard from '../components/MetricCard'

interface CoordinatorWorkspaceProps {
  profile: UserProfile
  onLogout: () => void
}

type Tab = 'Overview' | 'Timetable' | 'Conflict Analysis' | 'Change Requests' | 'Notifications'

const TABS: Tab[] = ['Overview', 'Timetable', 'Conflict Analysis', 'Change Requests', 'Notifications']

export default function CoordinatorWorkspace({ profile, onLogout }: CoordinatorWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<Tab>('Overview')
  const [departments, setDepartments] = useState<Department[]>([])
  const [faculty, setFaculty] = useState<Faculty[]>([])
  const [versions, setVersions] = useState<TimetableVersion[]>([])
  const [timetableEntries, setTimetableEntries] = useState<TimetableEntry[]>([])
  const [timeslots, setTimeslots] = useState<TimeSlot[]>([])
  const [changeRequests, setChangeRequests] = useState<ChangeRequest[]>([])
  const [notifications] = useState<Notification[]>([])
  const [conflictReport, setConflictReport] = useState<ReportResponse | null>(null)
  const [changeForm, setChangeForm] = useState({ faculty_id: '', date_range: '', reason: '' })

  const myDepartment = departments.find((d) => d.id === profile.id) ?? departments[0]
  const departmentFaculty = faculty.filter((f) => !myDepartment || f.department_id === myDepartment.id)

  useEffect(() => {
    bootstrap()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const bootstrap = async () => {
    const [deptRes, facultyRes, slotRes] = await Promise.all([
      apiClient.get<Department[]>('/departments/'),
      apiClient.get<Faculty[]>('/faculty/'),
      apiClient.get<TimeSlot[]>('/timeslots/'),
    ])
    setDepartments(deptRes.data)
    setFaculty(facultyRes.data)
    setTimeslots(slotRes.data)
    await refreshVersions()
    await fetchChangeRequests()
  }

  const refreshVersions = async () => {
    const response = await apiClient.get<TimetableVersion[]>('/timetable/versions')
    setVersions(response.data)
    const selected = response.data[0]?.id ?? null
    if (selected) {
      const data = await apiClient.get<{ entries: TimetableEntry[] }>(`/timetable/${selected}`)
      setTimetableEntries(data.data.entries)
      const conflictRes = await apiClient.get<ReportResponse>(`/reports/conflicts/${selected}`)
      setConflictReport(conflictRes.data)
    }
  }

  const fetchChangeRequests = async () => {
    try {
      const response = await apiClient.get<ChangeRequest[]>('/change-requests')
      setChangeRequests(response.data)
    } catch {
      setChangeRequests([])
    }
  }

  const submitChangeRequest = async () => {
    if (!changeForm.reason.trim()) return
    await apiClient.post('/change-requests', {
      faculty_id: changeForm.faculty_id || null,
      date_range: changeForm.date_range || null,
      reason: changeForm.reason,
    })
    setChangeForm({ faculty_id: '', date_range: '', reason: '' })
    await fetchChangeRequests()
  }

  return (
    <div className="workspace-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">AI</div>
          <div>
            <h2>Timetable AI</h2>
            <p>{profile.role.toUpperCase()}</p>
          </div>
        </div>
        <nav>
          {TABS.map((tab) => (
            <button key={tab} className={tab === activeTab ? 'nav-item active' : 'nav-item'} onClick={() => setActiveTab(tab)}>
              {tab === 'Overview' ? <Grid2x2 size={16} /> : null}
              {tab === 'Timetable' ? <CalendarDays size={16} /> : null}
              {tab === 'Conflict Analysis' ? <ShieldCheck size={16} /> : null}
              {tab === 'Change Requests' ? <Send size={16} /> : null}
              {tab === 'Notifications' ? <Bell size={16} /> : null}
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
            <span className="pill">{profile.role}</span>
          </div>
        </header>

        {activeTab === 'Overview' && (
          <section className="page-grid">
            <div className="card-grid">
              <MetricCard title="Departments" value={departments.length} icon={<BookOpen size={18} />} />
              <MetricCard title="Faculty" value={departmentFaculty.length} icon={<Users size={18} />} />
              <MetricCard title="Versions" value={versions.length} icon={<History size={18} />} />
            </div>
          </section>
        )}

        {activeTab === 'Timetable' && (
          <section className="stack">
            <div className="panel">
              <PanelTitle title="Department Timetable" subtitle="Published master view" />
              <TimetableGrid entries={timetableEntries} timeslots={timeslots} onCellClick={() => {}} />
            </div>
          </section>
        )}

        {activeTab === 'Conflict Analysis' && (
          <section className="panel-row">
            <section className="panel">
              <PanelTitle title="Conflict Report" subtitle="Validation and solver diagnostics" />
              <div className="validation-box">
                {conflictReport ? <pre className="code-block">{JSON.stringify(conflictReport.details, null, 2)}</pre> : null}
              </div>
            </section>
          </section>
        )}

        {activeTab === 'Change Requests' && (
          <section className="panel-row">
            <section className="panel">
              <PanelTitle title="Change Request Form" subtitle="Request faculty leave or room changes" />
              <div className="stack">
                <label>
                  Faculty
                  <select value={changeForm.faculty_id} onChange={(event) => setChangeForm((current) => ({ ...current, faculty_id: event.target.value }))}>
                    <option value="">Select faculty</option>
                    {departmentFaculty.map((member) => <option key={member.id} value={member.id}>{member.name}</option>)}
                  </select>
                </label>
                <label>
                  Date range
                  <input value={changeForm.date_range} onChange={(event) => setChangeForm((current) => ({ ...current, date_range: event.target.value }))} placeholder="2026-08-10 to 2026-08-14" />
                </label>
                <label>
                  Reason
                  <textarea value={changeForm.reason} onChange={(event) => setChangeForm((current) => ({ ...current, reason: event.target.value }))} rows={4} />
                </label>
                <button className="primary-btn" onClick={submitChangeRequest}>Submit request</button>
              </div>
            </section>
            <section className="panel">
              <PanelTitle title="Pending Changes" subtitle="Your requests" />
              <div className="stack">
                {changeRequests.map((item) => (
                  <div key={item.id} className="history-row">
                    <div>
                      <strong>{item.reason}</strong>
                      <div>{item.status} · {item.date_range ?? 'No date range'}</div>
                    </div>
                  </div>
                ))}
                {!changeRequests.length ? <div className="muted-box">No change requests yet.</div> : null}
              </div>
            </section>
          </section>
        )}

        {activeTab === 'Notifications' && (
          <section className="panel">
            <PanelTitle title="Notifications" subtitle="Publish-triggered alerts" />
            <div className="stack">
              {notifications.map((item) => <div key={item.id} className="notification-row">{item.message}</div>)}
              {!notifications.length ? <div className="muted-box">No notifications yet.</div> : null}
            </div>
          </section>
        )}
      </main>
    </div>
  )
}
