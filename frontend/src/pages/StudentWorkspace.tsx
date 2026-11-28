import { useEffect, useState } from 'react'
import { CalendarDays, Bell, Grid2x2, History, LogOut, Users } from 'lucide-react'
import apiClient from '../api/client'
import type { UserProfile, StudentGroup, TimetableVersion, TimetableEntry, TimeSlot, Notification } from '../types'
import PanelTitle from '../components/PanelTitle'
import TimetableGrid from '../components/TimetableGrid'
import MetricCard from '../components/MetricCard'

interface StudentWorkspaceProps {
  profile: UserProfile
  onLogout: () => void
}

type Tab = 'Overview' | 'Timetable' | 'Notifications'

const TABS: Tab[] = ['Overview', 'Timetable', 'Notifications']

export default function StudentWorkspace({ profile, onLogout }: StudentWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<Tab>('Overview')
  const [groups, setGroups] = useState<StudentGroup[]>([])
  const [versions, setVersions] = useState<TimetableVersion[]>([])
  const [timetableEntries, setTimetableEntries] = useState<TimetableEntry[]>([])
  const [timeslots, setTimeslots] = useState<TimeSlot[]>([])
  const [notifications, setNotifications] = useState<Notification[]>([])
  const [studentGroupId, setStudentGroupId] = useState('')
  const [notifyEnabled, setNotifyEnabled] = useState(false)

  const myGroup = groups.find((g) => g.id === studentGroupId) ?? groups[0]

  useEffect(() => {
    bootstrap()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const bootstrap = async () => {
    const [groupRes, slotRes] = await Promise.all([
      apiClient.get<StudentGroup[]>('/student-groups/'),
      apiClient.get<TimeSlot[]>('/timeslots/'),
    ])
    setGroups(groupRes.data)
    setTimeslots(slotRes.data)
    if (groupRes.data.length) {
      setStudentGroupId(groupRes.data[0].id)
    }
    await refreshVersions()
    await fetchNotifications()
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

  const fetchNotifications = async () => {
    try {
      const response = await apiClient.get<Notification[]>(`/notifications/${profile.id}`)
      setNotifications(response.data)
    } catch {
      setNotifications([])
    }
  }

  const toggleNotify = async (enabled: boolean) => {
    if (!myGroup) return
    await apiClient.post('/notifications/preference', {
      student_id: profile.id,
      student_group_id: myGroup.id,
      notify_on_publish: enabled,
      notify_channel: 'IN_APP',
    })
    setNotifyEnabled(enabled)
    await fetchNotifications()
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
              <MetricCard title="My Group" value={myGroup ? myGroup.size : 0} icon={<Users size={18} />} />
              <MetricCard title="Versions" value={versions.length} icon={<History size={18} />} />
            </div>
            <section className="panel">
              <PanelTitle title="Notify Me" subtitle="Get alerts when a new timetable is published" />
              <div className="stack">
                <label>
                  Group
                  <select value={studentGroupId} onChange={(event) => setStudentGroupId(event.target.value)}>
                    {groups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}
                  </select>
                </label>
                <label className="toggle-label">
                  <span>Notify me of changes</span>
                  <input type="checkbox" checked={notifyEnabled} onChange={(event) => toggleNotify(event.target.checked)} />
                </label>
              </div>
            </section>
          </section>
        )}

        {activeTab === 'Timetable' && (
          <section className="stack">
            <div className="panel">
              <PanelTitle title="Class Timetable" subtitle={`${myGroup?.name ?? 'Group'} weekly view`} />
              <TimetableGrid
                entries={timetableEntries.filter((entry) => !studentGroupId || entry.student_group_id === studentGroupId)}
                timeslots={timeslots}
                onCellClick={() => {}}
              />
            </div>
          </section>
        )}

        {activeTab === 'Notifications' && (
          <section className="panel">
            <PanelTitle title="Notifications" subtitle="Your alerts" />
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
