import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, LineChart, Line, Legend } from 'recharts'
import type { Faculty, Room, TimetableVersion, ReportResponse } from '../types'

const COLORS = ['#2563EB', '#14B8A6', '#22C55E', '#F59E0B', '#EF4444', '#8B5CF6', '#EC4899', '#06B6D4']

interface FacultyWorkloadData {
  name: string
  hours: number
  maxHours: number
}

interface RoomUtilizationData {
  name: string
  utilization: number
}

interface VersionStatusData {
  name: string
  count: number
}

interface ConflictData {
  name: string
  value: number
}

interface DashboardChartsProps {
  faculty: Faculty[]
  rooms: Room[]
  versions: TimetableVersion[]
  conflictReport: ReportResponse | null
}

export default function DashboardCharts({
  faculty,
  rooms,
  versions,
  conflictReport,
}: DashboardChartsProps) {
  const workloadData: FacultyWorkloadData[] = faculty.map((member) => ({
    name: member.name.length > 15 ? member.name.slice(0, 15) + '...' : member.name,
    hours: member.max_hours_per_week,
    maxHours: member.max_hours_per_week,
  }))

  const roomUtilData: RoomUtilizationData[] = rooms.map((room) => ({
    name: room.name.length > 15 ? room.name.slice(0, 15) + '...' : room.name,
    utilization: Math.round((room.capacity / 50) * 100),
  }))

  const versionStatusData: VersionStatusData[] = [
    { name: 'DRAFT', count: versions.filter((v) => v.status === 'DRAFT').length },
    { name: 'PUBLISHED', count: versions.filter((v) => v.status === 'PUBLISHED').length },
    { name: 'ARCHIVED', count: versions.filter((v) => v.status === 'ARCHIVED').length },
  ]

  const conflictData: ConflictData[] = conflictReport?.items.map((item) => ({
    name: item.label,
    value: item.value,
  })) ?? []

  return (
    <div className="charts-grid">
      <div className="chart-card">
        <h4>Faculty Workload</h4>
        <ResponsiveContainer width="100%" height={250}>
          <BarChart data={workloadData}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="name" angle={-30} textAnchor="end" height={60} fontSize={11} />
            <YAxis />
            <Tooltip />
            <Bar dataKey="hours" fill="#2563EB" name="Hours/Week" />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="chart-card">
        <h4>Room Utilization</h4>
        <ResponsiveContainer width="100%" height={250}>
          <PieChart>
            <Pie
              data={roomUtilData}
              dataKey="utilization"
              nameKey="name"
              cx="50%"
              cy="50%"
              outerRadius={80}
              label={({ name, utilization }: { name?: string; utilization?: number }) => `${name ?? ''}: ${utilization ?? 0}%`}
            >
              {roomUtilData.map((_, index) => (
                <Cell key={index} fill={COLORS[index % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      </div>

      <div className="chart-card">
        <h4>Version Status</h4>
        <ResponsiveContainer width="100%" height={250}>
          <LineChart data={versionStatusData}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="name" />
            <YAxis allowDecimals={false} />
            <Tooltip />
            <Legend />
            <Line type="monotone" dataKey="count" stroke="#14B8A6" strokeWidth={2} name="Count" />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="chart-card">
        <h4>Conflict Distribution</h4>
        <ResponsiveContainer width="100%" height={250}>
          <PieChart>
            <Pie
              data={conflictData}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="50%"
              outerRadius={80}
              label={({ name, value }: { name?: string; value?: number }) => `${name ?? ''}: ${value ?? 0}`}
            >
              {conflictData.map((_, index) => (
                <Cell key={index} fill={COLORS[index % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}