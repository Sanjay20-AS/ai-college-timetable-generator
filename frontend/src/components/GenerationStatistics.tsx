import { TrendingUp, CheckCircle2, AlertCircle, Zap, Users, Clock, Home } from 'lucide-react'
import type { TimetableVersion } from '../types'
import PanelTitle from './PanelTitle'

interface GenerationStatisticsProps {
  version: TimetableVersion | null
}

export default function GenerationStatistics({ version }: GenerationStatisticsProps) {
  if (!version) {
    return (
      <section className="panel">
        <PanelTitle title="Generation Statistics" subtitle="Metrics from latest timetable generation" />
        <div className="muted-box">No timetable generated yet.</div>
      </section>
    )
  }

  const summary = (version.summary_json || {}) as Record<string, any>

  // These values come from the scheduler summary. Do not invent dashboard
  // values when a metric is missing; missing values are shown as N/A/0.
  const generationTime = Number(summary.generation_time_ms ?? version.generation_time_ms ?? 0)
  const scheduledEntries = Number(
    summary.scheduled_entries ??
      summary.generated_entries ??
      summary.hard_constraints_satisfied ??
      0,
  )
  const expectedEntries = Number(
    summary.expected_entries ??
      summary.total_sessions ??
      summary.scheduled_entries ??
      summary.generated_entries ??
      0,
  )
  const scheduledPercentage =
    expectedEntries > 0 ? Math.round((scheduledEntries / expectedEntries) * 100) : 0

  const penaltyBreakdown = summary.penalty_breakdown ?? {}
  const penaltyCategories = Object.values(penaltyBreakdown) as Array<{ violations?: number }>
  const softConstraintChecks =
    summary.total_soft_checks == null ? null : Number(summary.total_soft_checks)
  const softConstraintsRaw =
    summary.soft_constraints_satisfied ??
    summary.soft_checks_satisfied ??
    (penaltyCategories.length
      ? penaltyCategories.filter((item) => Number(item?.violations ?? 0) === 0).length
      : null)
  const softConstraints = softConstraintsRaw == null ? null : Number(softConstraintsRaw)

  const studentGaps = Number(summary.student_gaps ?? 0)
  const facultyGaps = Number(summary.faculty_gaps ?? 0)
  const roomUtilizationRaw = summary.room_utilization
  const facultyUtilizationRaw = summary.faculty_utilization
  const roomUtil =
    roomUtilizationRaw == null
      ? null
      : Number(roomUtilizationRaw) > 1
        ? Number(roomUtilizationRaw)
        : Number(roomUtilizationRaw) * 100
  const facultyUtil =
    facultyUtilizationRaw == null
      ? null
      : Number(facultyUtilizationRaw) > 1
        ? Number(facultyUtilizationRaw)
        : Number(facultyUtilizationRaw) * 100

  const optimizationScore =
    summary.optimization_score == null ? null : Number(summary.optimization_score)
  const isFallback = summary.fallback === true
  const consecutiveSessions = Number(summary.consecutive_sessions ?? 0)
  const avgFacultyWorkload =
    summary.avg_faculty_workload == null ? null : Number(summary.avg_faculty_workload)
  const preferencesSatisfied =
    summary.preferences_satisfied == null ? null : Number(summary.preferences_satisfied)
  const preferenceChecks =
    summary.preference_checks == null ? null : Number(summary.preference_checks)
  const allocationValid =
    summary.allocation_valid == null ? null : Boolean(summary.allocation_valid)
  const allocationMismatches = Array.isArray(summary.allocation_mismatches)
    ? summary.allocation_mismatches
    : []
  const theoryRepeatSameDay = Number(summary.theory_repeat_same_day ?? 0)
  const facultyWorkloadSpread =
    summary.faculty_workload_spread == null
      ? null
      : Number(summary.faculty_workload_spread)
  const solverStatus = String(
    summary.solver_status ?? version.solver_status ?? 'UNKNOWN',
  ).toUpperCase()
  const isOptimal = solverStatus === 'OPTIMAL'
  const isFeasible = solverStatus === 'FEASIBLE'

  return (
    <section className="panel">
      <PanelTitle
        title="Generation Statistics"
        subtitle={`Generated ${new Date(version.generated_at || '').toLocaleString()}`}
      />

      <div className="stats-grid">
        <div className="stat-section">
          <div className="stat-header">
            <Clock size={16} />
            <span>Generation Time</span>
          </div>
          <div className="stat-value">{generationTime > 0 ? `${generationTime} ms` : 'N/A'}</div>
          <div className="stat-detail">
            {generationTime > 0 ? `${(generationTime / 1000).toFixed(2)}s` : 'Not available'}
          </div>
        </div>

        <div className="stat-section">
          <div className="stat-header">
            <CheckCircle2 size={16} />
            <span>Scheduled Sessions</span>
          </div>
          <div className="stat-value">{scheduledEntries}</div>
          <div className="stat-detail">
            {expectedEntries > 0 ? `${scheduledPercentage}% scheduled` : 'Expected count unavailable'}
          </div>
        </div>

        <div className="stat-section">
          <div className="stat-header">
            <Zap size={16} />
            <span>Soft Constraints</span>
          </div>
          <div className="stat-value">
            {softConstraints == null || Number.isNaN(softConstraints) ? 'N/A' : softConstraints}
          </div>
          <div className="stat-detail">
            {softConstraints == null || softConstraintChecks == null
              ? 'Check count unavailable'
              : `${softConstraints}/${softConstraintChecks} checks satisfied`}
          </div>
        </div>

        <div className="stat-section">
          <div className="stat-header">
            <AlertCircle size={16} />
            <span>Student Gaps</span>
          </div>
          <div className="stat-value">{studentGaps}</div>
          <div className="stat-detail">Internal schedule gaps</div>
        </div>

        <div className="stat-section">
          <div className="stat-header">
            <Users size={16} />
            <span>Faculty Gaps</span>
          </div>
          <div className="stat-value">{facultyGaps}</div>
          <div className="stat-detail">Internal faculty gaps</div>
        </div>

        <div className="stat-section">
          <div className="stat-header">
            <Home size={16} />
            <span>Room Utilization</span>
          </div>
          <div className="stat-value">
            {roomUtil == null || Number.isNaN(roomUtil) ? 'N/A' : `${Math.round(roomUtil)}%`}
          </div>
          <div className="stat-detail">
            {summary.room_count != null ? `${summary.room_count} rooms available` : 'Room count unavailable'}
          </div>
        </div>

        <div className="stat-section">
          <div className="stat-header">
            <Users size={16} />
            <span>Faculty Utilization</span>
          </div>
          <div className="stat-value">
            {facultyUtil == null || Number.isNaN(facultyUtil)
              ? 'N/A'
              : `${Math.round(facultyUtil)}%`}
          </div>
          <div className="stat-detail">
            {summary.faculty_count != null
              ? `${summary.faculty_count} faculty members`
              : 'Faculty count unavailable'}
          </div>
        </div>

        <div className="stat-section">
          <div className="stat-header">
            <TrendingUp size={16} />
            <span>Optimization Score</span>
          </div>
          <div className="stat-value">
            {isFallback || optimizationScore == null || Number.isNaN(optimizationScore)
              ? 'N/A'
              : `${optimizationScore}/100`}
          </div>
          <div className="stat-detail">
            {isFallback
              ? 'Fallback schedule'
              : isOptimal
                ? 'Optimal solution'
                : isFeasible
                  ? 'Best feasible solution found'
                  : 'Solver result'}
          </div>
        </div>
      </div>

      <div className="advanced-metrics">
        {summary.variables_created !== undefined && (
          <div className="metric-row">
            <span>Variables Created</span>
            <strong>{Number(summary.variables_created).toLocaleString()}</strong>
          </div>
        )}

        <div className="metric-row">
          <span>Consecutive Sessions</span>
          <strong>{consecutiveSessions}</strong>
        </div>

        <div className="metric-row">
          <span>Preferences</span>
          <strong>
            {preferencesSatisfied != null && preferenceChecks != null
              ? `${preferencesSatisfied} / ${preferenceChecks} satisfied`
              : 'Not configured'}
          </strong>
        </div>

        <div className="metric-row">
          <span>Avg Faculty Workload</span>
          <strong>
            {avgFacultyWorkload == null || Number.isNaN(avgFacultyWorkload)
              ? 'N/A'
              : `${avgFacultyWorkload.toFixed(1)} sessions`}
          </strong>
        </div>

        <div className="metric-row">
          <span>Weekly Allocation</span>
          <strong>
            {allocationValid == null
              ? 'N/A'
              : allocationValid
                ? 'Valid'
                : `${allocationMismatches.length} mismatch${
                    allocationMismatches.length !== 1 ? 'es' : ''
                  }`}
          </strong>
        </div>

        <div className="metric-row">
          <span>Theory Repeats Same Day</span>
          <strong>{theoryRepeatSameDay}</strong>
        </div>

        <div className="metric-row">
          <span>Faculty Workload Spread</span>
          <strong>
            {facultyWorkloadSpread == null || Number.isNaN(facultyWorkloadSpread)
              ? 'N/A'
              : facultyWorkloadSpread.toFixed(2)}
          </strong>
        </div>

        <div className="metric-row">
          <span>Generated Entries</span>
          <strong>
            {scheduledEntries} / {expectedEntries}
          </strong>
        </div>

        <div className="metric-row">
          <span>Solver Status</span>
          <strong className={`status-${solverStatus.toLowerCase()}`}>
            {solverStatus}
          </strong>
        </div>
      </div>

      {Object.keys(penaltyBreakdown).length > 0 && (
        <div className="penalty-breakdown">
          <h4>Constraint Penalties Breakdown</h4>
          <div className="penalty-items">
            {Object.entries(penaltyBreakdown).map(([name, data]: [string, any]) => (
              <div key={name} className="penalty-item">
                <span className="penalty-name">{name.replace(/_/g, ' ')}</span>
                <span className="penalty-value">
                  {data.violations ?? 0} violation{(data.violations ?? 0) !== 1 ? 's' : ''} (
                  {data.total_penalty ?? 0} pts)
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}
