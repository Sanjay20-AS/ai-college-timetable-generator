import { BarChart3, PieChart as PieChartIcon, TrendingUp, Zap } from 'lucide-react'
import type { TimetableEntry, TimetableVersion, Faculty, Room } from '../types'
import PanelTitle from './PanelTitle'

interface TimetableReportsProps {
  version: TimetableVersion | null
  entries: TimetableEntry[]
  faculty: Faculty[]
  rooms: Room[]
}

interface ChartData {
  label: string
  value: number
  percentage: number
}

export default function TimetableReports({
  version,
  entries,
  faculty,
  rooms,
}: TimetableReportsProps) {
  if (!version || entries.length === 0) {
    return (
      <section className="panel">
        <PanelTitle title="Analytics & Reports" subtitle="Visualization of timetable metrics" />
        <div className="muted-box">Generate a timetable to view analytics.</div>
      </section>
    )
  }

  const summary = version.summary_json as Record<string, any>

  // Calculate faculty workload distribution
  const facultyWorkload: Record<string, number> = {}
  entries.forEach((entry) => {
    facultyWorkload[entry.faculty_id] = (facultyWorkload[entry.faculty_id] || 0) + 1
  })

  const facultyData: ChartData[] = Object.entries(facultyWorkload)
    .map(([fid, count]) => ({
      label: faculty.find((f) => f.id === fid)?.name?.split(' ').pop() || 'Unknown',
      value: count,
      percentage: 0,
    }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 8)

  const totalFacultyCount = facultyData.reduce((sum, d) => sum + d.value, 0)
  facultyData.forEach((d) => {
    d.percentage = Math.round((d.value / totalFacultyCount) * 100)
  })

  // Calculate room utilization
  const roomUtilization: Record<string, number> = {}
  entries.forEach((entry) => {
    roomUtilization[entry.room_id] = (roomUtilization[entry.room_id] || 0) + 1
  })

  const roomData: ChartData[] = Object.entries(roomUtilization)
    .map(([rid, count]) => ({
      label: rooms.find((r) => r.id === rid)?.name || 'Unknown',
      value: count,
      percentage: 0,
    }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 8)

  const totalRoomCount = roomData.reduce((sum, d) => sum + d.value, 0)
  roomData.forEach((d) => {
    d.percentage = Math.round((d.value / totalRoomCount) * 100)
  })

  // Calculate subject type distribution
  const subjectTypes: Record<string, number> = {}
  entries.forEach((entry) => {
    const type = entry.subject_type || 'THEORY'
    subjectTypes[type] = (subjectTypes[type] || 0) + 1
  })

  const typeData: ChartData[] = Object.entries(subjectTypes)
    .map(([type, count]) => ({
      label: type === 'THEORY' ? 'Theory Classes' : 'Lab Sessions',
      value: count,
      percentage: Math.round((count / entries.length) * 100),
    }))
    .sort((a, b) => b.value - a.value)

  // Calculate institutional sessions
  const institutionalCount = entries.filter(
    (e) => e.subject_category === 'INSTITUTIONAL'
  ).length
  const regularCount = entries.length - institutionalCount

  const categoryData: ChartData[] = [
    {
      label: 'Regular Academic',
      value: regularCount,
      percentage: Math.round((regularCount / entries.length) * 100),
    },
    {
      label: 'Institutional',
      value: institutionalCount,
      percentage: Math.round((institutionalCount / entries.length) * 100),
    },
  ]

  // Quality metrics
  const isFallback = summary.fallback === true || summary.generator?.toString().startsWith('greedy_')
  const qualityScore = isFallback || summary.optimization_score == null
    ? null
    : Math.min(100, Math.round(summary.optimization_score))
  const constraintSatisfaction = summary.expected_entries
    ? Math.round((summary.hard_constraints_satisfied / summary.expected_entries) * 100)
    : 0
  const gapPercentage = summary.student_gaps
    ? Math.round((summary.student_gaps / (summary.total_sessions || 1)) * 100)
    : 0

  return (
    <section className="charts-grid">
      {/* Faculty Workload Distribution */}
      <div className="chart-card">
        <h4 className="chart-title">
          <BarChart3 size={14} /> Faculty Workload Distribution
        </h4>
        <div className="horizontal-bar-chart">
          {facultyData.map((item, idx) => (
            <div key={idx} className="bar-item">
              <div className="bar-label">{item.label}</div>
              <div className="bar-container">
                <div
                  className="bar-fill faculty"
                  style={{
                    width: `${(item.value / Math.max(...facultyData.map((d) => d.value))) * 100}%`,
                  }}
                />
                <span className="bar-value">{item.value}</span>
              </div>
            </div>
          ))}
        </div>
        <div className="chart-footer">
          Total: {totalFacultyCount} sessions across {faculty.length} faculty
        </div>
      </div>

      {/* Room Utilization */}
      <div className="chart-card">
        <h4 className="chart-title">
          <BarChart3 size={14} /> Room Utilization
        </h4>
        <div className="horizontal-bar-chart">
          {roomData.map((item, idx) => (
            <div key={idx} className="bar-item">
              <div className="bar-label">{item.label}</div>
              <div className="bar-container">
                <div
                  className="bar-fill room"
                  style={{
                    width: `${(item.value / Math.max(...roomData.map((d) => d.value))) * 100}%`,
                  }}
                />
                <span className="bar-value">{item.value}</span>
              </div>
            </div>
          ))}
        </div>
        <div className="chart-footer">
          Total: {totalRoomCount} sessions in {rooms.length} rooms
        </div>
      </div>

      {/* Session Type Distribution */}
      <div className="chart-card">
        <h4 className="chart-title">
          <PieChartIcon size={14} /> Session Type Distribution
        </h4>
        <div className="pie-chart">
          {typeData.map((item, idx) => (
            <div key={idx} className="pie-segment">
              <div className="pie-color" style={{ backgroundColor: idx === 0 ? '#2563eb' : '#14b8a6' }} />
              <div className="pie-label">
                <strong>{item.label}</strong>
                <span>{item.value} sessions ({item.percentage}%)</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Session Category Distribution */}
      <div className="chart-card">
        <h4 className="chart-title">
          <PieChartIcon size={14} /> Session Category
        </h4>
        <div className="pie-chart">
          {categoryData.map((item, idx) => (
            <div key={idx} className="pie-segment">
              <div className="pie-color" style={{ backgroundColor: idx === 0 ? '#8b5cf6' : '#f59e0b' }} />
              <div className="pie-label">
                <strong>{item.label}</strong>
                <span>{item.value} sessions ({item.percentage}%)</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Quality Score */}
      <div className="chart-card">
        <h4 className="chart-title">
          <Zap size={14} /> Optimization Quality
        </h4>
        <div className="gauge-chart">
          <div className="gauge-container">
            <div className="gauge-fill" style={{ width: `${qualityScore}%` }} />
          </div>
          <div className="gauge-value">{qualityScore}/100</div>
        </div>
        <div className="quality-metrics">
          <div className="metric">
            <span>Constraint Satisfaction</span>
            <strong>{constraintSatisfaction}%</strong>
          </div>
          <div className="metric">
            <span>Coverage</span>
            <strong>{100 - gapPercentage}%</strong>
          </div>
        </div>
      </div>

      {/* Key Metrics Summary */}
      <div className="chart-card">
        <h4 className="chart-title">
          <TrendingUp size={14} /> Key Metrics
        </h4>
        <div className="metrics-grid">
          <div className="metric-box">
            <span className="metric-label">Generation Time</span>
            <strong className="metric-number">{summary.generation_time_ms}ms</strong>
          </div>
          <div className="metric-box">
            <span className="metric-label">Total Sessions</span>
            <strong className="metric-number">{summary.expected_entries ?? summary.total_sessions}</strong>
          </div>
          <div className="metric-box">
            <span className="metric-label">Generated</span>
            <strong className="metric-number">{summary.generated_entries}</strong>
          </div>
          <div className="metric-box">
            <span className="metric-label">Gaps</span>
            <strong className="metric-number">{summary.student_gaps}</strong>
          </div>
          <div className="metric-box">
            <span className="metric-label">Faculty Util.</span>
            <strong className="metric-number">{Math.round(summary.faculty_utilization * 100)}%</strong>
          </div>
          <div className="metric-box">
            <span className="metric-label">Room Util.</span>
            <strong className="metric-number">{Math.round(summary.room_utilization * 100)}%</strong>
          </div>
        </div>
      </div>
    </section>
  )
}
