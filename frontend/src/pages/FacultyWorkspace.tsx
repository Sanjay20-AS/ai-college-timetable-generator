import { useEffect, useState } from 'react'
import { CalendarDays, Bell, Grid2x2, History, LogOut } from 'lucide-react'
import apiClient from '../api/client'
import type { UserProfile, Faculty, TimetableVersion, TimetableEntry, TimeSlot, Notification } from '../types'
import PanelTitle from '../components/PanelTitle'
import TimetableGrid from '../components/TimetableGrid'
import MetricCard from '../components/MetricCard'

interface FacultyWorkspaceProps {
  profile: UserProfile
  onLogout: () => void
}

type Tab = 'Overview' | 'Timetable' | 'Notifications'

const TABS: Tab[] = ['Overview', 'Timetable', 'Notifications']

export default function FacultyWorkspace({ profile, onLogout }: FacultyWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<Tab>('Overview')
  const [faculty, setFaculty] = useState<Faculty[]>([])
  const [versions, setVersions] = useState<TimetableVersion[]>([])
  const [timetableEntries, setTimetableEntries] = useState<TimetableEntry[]>([])
  const [timeslots, setTimeslots] = useState<TimeSlot[]>([])
  const [notifications] = useState<Notification[]>([])

  const myFaculty = faculty.find((f) => f.email === profile.email)

  useEffect(() => {
    bootstrap()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const bootstrap = async () => {
    const [facultyRes, slotRes] = await Promise.all([
      apiClient.get<Faculty[]>('/faculty/'),
      apiClient.get<TimeSlot[]>('/timeslots/'),
    ])
    setFaculty(facultyRes.data)
    setTimeslots(slotRes.data)
    await refreshVersions()
  }

  const refreshVersions = async () => {
    const response = await apiClient.get<TimetableVersion[]>('/timetable/versions')
    setVersions(response.data)
    const selected = response.data[0]?.id ?? null
    if (selected) {
      const data = await apiClient.get<{ entries: TimetableEntry[] }>(`/timetable/${selected}`)
      setTimetableEntries(data.data.entries)
    }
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
              <MetricCard title="My Sessions" value={timetableEntries.filter((e) => e.faculty_id === myFaculty?.id).length} icon={<CalendarDays size={18} />} />
              <MetricCard title="Versions" value={versions.length} icon={<History size={18} />} />
            </div>
          </section>
        )}

        {activeTab === 'Timetable' && (
          <section className="stack">
            <div className="panel">
              <PanelTitle title="My Timetable" subtitle="Personal weekly grid" />
              <TimetableGrid
                entries={timetableEntries.filter((e) => !myFaculty || e.faculty_id === myFaculty.id)}
                timeslots={timeslots}
                onCellClick={() => {}}
              />
            </div>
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
