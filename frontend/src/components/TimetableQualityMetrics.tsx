import React from 'react'
import { BarChart3, AlertCircle, CheckCircle, TrendingUp } from 'lucide-react'
import PanelTitle from './PanelTitle'

interface QualityMetrics {
  total_entries: number
  theory_sessions: number
  lab_sessions: number
  institutional_sessions: number
  theory_ratio: number
  lab_ratio: number
  institutional_ratio: number
  consecutive_sessions_count: number
  average_daily_load: number
  max_daily_load: number
  min_daily_load: number
  faculty_gap_count: number
  student_gap_count: number
  room_utilization: number
  consecutive_labs_count: number
  institutional_sessions_in_preferred_periods: number
  theory_dominance_score: number
  compactness_score: number
  overall_quality_score: number
}

interface ValidationMetrics {
  is_valid: boolean
  total_errors: number
  total_warnings: number
  errors: string[]
  warnings: string[]
}

interface TimetableQualityMetricsProps {
  metrics?: QualityMetrics
  validation?: ValidationMetrics
  loading?: boolean
}

export default function TimetableQualityMetrics({
  metrics,
  validation,
  loading = false,
}: TimetableQualityMetricsProps) {
  if (loading) {
    return (
      <section className="panel">
        <PanelTitle title="Quality Metrics" subtitle="Timetable analysis..." />
        <div style={{ textAlign: 'center', color: '#64748b' }}>Loading metrics...</div>
      </section>
    )
  }

  if (!metrics) {
    return (
      <section className="panel">
        <PanelTitle title="Quality Metrics" subtitle="Timetable analysis..." />
        <div style={{ textAlign: 'center', color: '#64748b' }}>No metrics available</div>
      </section>
    )
  }

  // Determine quality level based on overall score
  const getQualityLevel = (score: number) => {
    if (score >= 85) return { label: 'Excellent', color: '#16a34a', bg: '#f0fdf4' }
    if (score >= 70) return { label: 'Good', color: '#2563eb', bg: '#eff6ff' }
    if (score >= 55) return { label: 'Fair', color: '#f59e0b', bg: '#fffbeb' }
    return { label: 'Poor', color: '#ef4444', bg: '#fef2f2' }
  }

  const qualityLevel = getQualityLevel(metrics.overall_quality_score)

  // Calculate actual vs ideal distributions
  const theoryIdeal = [0.65, 0.75]
  const labIdeal = [0.20, 0.30]
  const institutionalIdeal = [0.05, 0.10]

  const theoryOk = metrics.theory_ratio >= theoryIdeal[0] && metrics.theory_ratio <= theoryIdeal[1]
  const labOk = metrics.lab_ratio >= labIdeal[0] && metrics.lab_ratio <= labIdeal[1]
  const institutionalOk = metrics.institutional_ratio >= institutionalIdeal[0] && metrics.institutional_ratio <= institutionalIdeal[1]

  return (
    <section className="panel">
      <PanelTitle title="Quality Metrics" subtitle="Timetable analysis & recommendations" />

      {/* Overall Score */}
      <div
        style={{
          padding: '1rem',
          background: qualityLevel.bg,
          border: `2px solid ${qualityLevel.color}`,
          borderRadius: '0.5rem',
          marginBottom: '1rem',
          textAlign: 'center',
        }}
      >
        <div style={{ fontSize: '0.9rem', color: qualityLevel.color, fontWeight: '600', textTransform: 'uppercase' }}>
          Overall Quality
        </div>
        <div style={{ fontSize: '2.5rem', fontWeight: '800', color: qualityLevel.color, marginTop: '0.5rem' }}>
          {metrics.overall_quality_score.toFixed(1)}%
        </div>
        <div style={{ fontSize: '1rem', color: qualityLevel.color, fontWeight: '700', marginTop: '0.25rem' }}>
          {qualityLevel.label}
        </div>
      </div>

      {/* Session Distribution */}
      <div style={{ marginBottom: '1.25rem' }}>
        <h4 style={{ margin: '0 0 0.75rem', fontSize: '0.95rem', fontWeight: '700', color: '#0f172a' }}>
          Session Distribution
        </h4>

        {/* Theory */}
        <div style={{ marginBottom: '0.75rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.3rem', fontSize: '0.9rem' }}>
            <span style={{ fontWeight: '600', color: '#334155' }}>Theory Sessions</span>
            <span style={{ color: theoryOk ? '#16a34a' : '#ef4444', fontWeight: '700' }}>
              {metrics.theory_sessions} ({(metrics.theory_ratio * 100).toFixed(1)}%)
              {theoryOk ? ' ✓' : ' ✗'}
            </span>
          </div>
          <div style={{ background: '#f1f5f9', borderRadius: '0.3rem', height: '8px', overflow: 'hidden' }}>
            <div
              style={{
                width: `${Math.min(metrics.theory_ratio * 100, 100)}%`,
                height: '100%',
                background: theoryOk ? '#2563eb' : '#ef4444',
                transition: 'width 0.3s ease',
              }}
            />
          </div>
          <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.2rem' }}>
            Ideal: 65-75%
          </div>
        </div>

        {/* Labs */}
        <div style={{ marginBottom: '0.75rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.3rem', fontSize: '0.9rem' }}>
            <span style={{ fontWeight: '600', color: '#334155' }}>Lab Sessions</span>
            <span style={{ color: labOk ? '#16a34a' : '#ef4444', fontWeight: '700' }}>
              {metrics.lab_sessions} ({(metrics.lab_ratio * 100).toFixed(1)}%)
              {labOk ? ' ✓' : ' ✗'}
            </span>
          </div>
          <div style={{ background: '#f1f5f9', borderRadius: '0.3rem', height: '8px', overflow: 'hidden' }}>
            <div
              style={{
                width: `${Math.min(metrics.lab_ratio * 100, 100)}%`,
                height: '100%',
                background: labOk ? '#14b8a6' : '#ef4444',
                transition: 'width 0.3s ease',
              }}
            />
          </div>
          <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.2rem' }}>
            Ideal: 20-30%
          </div>
        </div>

        {/* Institutional */}
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.3rem', fontSize: '0.9rem' }}>
            <span style={{ fontWeight: '600', color: '#334155' }}>Institutional Sessions</span>
            <span style={{ color: institutionalOk ? '#16a34a' : '#ef4444', fontWeight: '700' }}>
              {metrics.institutional_sessions} ({(metrics.institutional_ratio * 100).toFixed(1)}%)
              {institutionalOk ? ' ✓' : ' ✗'}
            </span>
          </div>
          <div style={{ background: '#f1f5f9', borderRadius: '0.3rem', height: '8px', overflow: 'hidden' }}>
            <div
              style={{
                width: `${Math.min(metrics.institutional_ratio * 100, 100)}%`,
                height: '100%',
                background: institutionalOk ? '#d946ef' : '#ef4444',
                transition: 'width 0.3s ease',
              }}
            />
          </div>
          <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.2rem' }}>
            Ideal: 5-10%
          </div>
        </div>
      </div>

      {/* Compactness & Efficiency */}
      <div style={{ marginBottom: '1.25rem' }}>
        <h4 style={{ margin: '0 0 0.75rem', fontSize: '0.95rem', fontWeight: '700', color: '#0f172a' }}>
          Efficiency Metrics
        </h4>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
          <div style={{ padding: '0.75rem', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '0.5rem' }}>
            <div style={{ fontSize: '0.8rem', color: '#64748b', fontWeight: '600', textTransform: 'uppercase' }}>
              Compactness
            </div>
            <div style={{ fontSize: '1.5rem', fontWeight: '800', color: '#2563eb', marginTop: '0.25rem' }}>
              {metrics.compactness_score.toFixed(1)}%
            </div>
            <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.25rem' }}>
              {metrics.student_gap_count} gaps
            </div>
          </div>

          <div style={{ padding: '0.75rem', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '0.5rem' }}>
            <div style={{ fontSize: '0.8rem', color: '#64748b', fontWeight: '600', textTransform: 'uppercase' }}>
              Daily Load
            </div>
            <div style={{ fontSize: '1.5rem', fontWeight: '800', color: '#14b8a6', marginTop: '0.25rem' }}>
              {metrics.average_daily_load.toFixed(1)}
            </div>
            <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.25rem' }}>
              avg {metrics.min_daily_load} - {metrics.max_daily_load}
            </div>
          </div>

          <div style={{ padding: '0.75rem', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '0.5rem' }}>
            <div style={{ fontSize: '0.8rem', color: '#64748b', fontWeight: '600', textTransform: 'uppercase' }}>
              Consecutive Labs
            </div>
            <div style={{ fontSize: '1.5rem', fontWeight: '800', color: '#f59e0b', marginTop: '0.25rem' }}>
              {metrics.consecutive_labs_count}
            </div>
            <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.25rem' }}>
              2-period blocks
            </div>
          </div>

          <div style={{ padding: '0.75rem', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '0.5rem' }}>
            <div style={{ fontSize: '0.8rem', color: '#64748b', fontWeight: '600', textTransform: 'uppercase' }}>
              Room Util.
            </div>
            <div style={{ fontSize: '1.5rem', fontWeight: '800', color: '#6366f1', marginTop: '0.25rem' }}>
              {(metrics.room_utilization * 100).toFixed(1)}%
            </div>
            <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '0.25rem' }}>
              distribution
            </div>
          </div>
        </div>
      </div>

      {/* Validation Status */}
      {validation && (
        <div style={{ marginBottom: '1.25rem' }}>
          <h4 style={{ margin: '0 0 0.75rem', fontSize: '0.95rem', fontWeight: '700', color: '#0f172a' }}>
            Validation Status
          </h4>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.75rem',
              padding: '0.75rem',
              borderRadius: '0.5rem',
              background: validation.is_valid ? '#f0fdf4' : '#fef2f2',
              border: `1px solid ${validation.is_valid ? '#86efac' : '#fecaca'}`,
            }}
          >
            {validation.is_valid ? (
              <CheckCircle size={20} color="#16a34a" />
            ) : (
              <AlertCircle size={20} color="#ef4444" />
            )}
            <div>
              <div style={{ fontWeight: '700', color: validation.is_valid ? '#166534' : '#7f1d1d' }}>
                {validation.is_valid ? 'Valid Timetable' : 'Validation Issues'}
              </div>
              <div style={{ fontSize: '0.85rem', color: validation.is_valid ? '#166534' : '#7f1d1d' }}>
                {validation.total_errors > 0 && `${validation.total_errors} error${validation.total_errors !== 1 ? 's' : ''}`}
                {validation.total_errors > 0 && validation.total_warnings > 0 && ', '}
                {validation.total_warnings > 0 && `${validation.total_warnings} warning${validation.total_warnings !== 1 ? 's' : ''}`}
              </div>
            </div>
          </div>

          {/* Error Details */}
          {validation.total_errors > 0 && (
            <div style={{ marginTop: '0.75rem', padding: '0.75rem', background: '#fef2f2', border: '1px solid #fecaca', borderRadius: '0.5rem' }}>
              <strong style={{ color: '#991b1b', fontSize: '0.9rem' }}>Errors:</strong>
              <ul style={{ margin: '0.5rem 0 0', paddingLeft: '1.25rem', color: '#7f1d1d', fontSize: '0.85rem' }}>
                {validation.errors.slice(0, 3).map((error, i) => (
                  <li key={i}>{error}</li>
                ))}
                {validation.errors.length > 3 && (
                  <li>...and {validation.errors.length - 3} more</li>
                )}
              </ul>
            </div>
          )}

          {/* Warning Details */}
          {validation.total_warnings > 0 && (
            <div style={{ marginTop: '0.75rem', padding: '0.75rem', background: '#fffbeb', border: '1px solid #fcd34d', borderRadius: '0.5rem' }}>
              <strong style={{ color: '#92400e', fontSize: '0.9rem' }}>Warnings:</strong>
              <ul style={{ margin: '0.5rem 0 0', paddingLeft: '1.25rem', color: '#92400e', fontSize: '0.85rem' }}>
                {validation.warnings.slice(0, 3).map((warning, i) => (
                  <li key={i}>{warning}</li>
                ))}
                {validation.warnings.length > 3 && (
                  <li>...and {validation.warnings.length - 3} more</li>
                )}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Recommendations */}
      <div>
        <h4 style={{ margin: '0 0 0.75rem', fontSize: '0.95rem', fontWeight: '700', color: '#0f172a' }}>
          Recommendations
        </h4>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          {metrics.theory_ratio < 0.65 && (
            <div style={{ fontSize: '0.9rem', color: '#ef4444', padding: '0.5rem', background: '#fef2f2', borderRadius: '0.4rem' }}>
              ⚠ Increase theory sessions (currently {(metrics.theory_ratio * 100).toFixed(1)}%, target 65-75%)
            </div>
          )}

          {metrics.student_gap_count > 10 && (
            <div style={{ fontSize: '0.9rem', color: '#f59e0b', padding: '0.5rem', background: '#fffbeb', borderRadius: '0.4rem' }}>
              ⚠ Reduce student gaps ({metrics.student_gap_count} gaps detected)
            </div>
          )}

          {metrics.institutional_ratio > 0.15 && (
            <div style={{ fontSize: '0.9rem', color: '#f59e0b', padding: '0.5rem', background: '#fffbeb', borderRadius: '0.4rem' }}>
              ⚠ Reduce institutional sessions ({(metrics.institutional_ratio * 100).toFixed(1)}%, target 5-10%)
            </div>
          )}

          {metrics.consecutive_labs_count < metrics.lab_sessions * 0.8 && (
            <div style={{ fontSize: '0.9rem', color: '#f59e0b', padding: '0.5rem', background: '#fffbeb', borderRadius: '0.4rem' }}>
              ⚠ Some labs not in consecutive periods ({metrics.consecutive_labs_count}/{metrics.lab_sessions})
            </div>
          )}

          {metrics.overall_quality_score >= 80 && (
            <div style={{ fontSize: '0.9rem', color: '#16a34a', padding: '0.5rem', background: '#f0fdf4', borderRadius: '0.4rem' }}>
              ✓ Excellent timetable! Ready for publication.
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
