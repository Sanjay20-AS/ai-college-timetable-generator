import { HelpCircle, CheckCircle2, AlertCircle, Zap, MessageCircle, TrendingUp, Loader2 } from 'lucide-react'
import type { TimetableEntry } from '../types'
import PanelTitle from './PanelTitle'

interface SlotDetailsPanelProps {
  entry: TimetableEntry | null
  onExplain: (entry: TimetableEntry) => void
  onPartialRegenerate: () => void
  explanation: string | null
  trace: any
  explaining: boolean
}

export default function SlotDetailsPanel({
  entry,
  onExplain,
  onPartialRegenerate,
  explanation,
  trace,
  explaining,
}: SlotDetailsPanelProps) {
  if (!entry) {
    return (
      <section className="panel side-panel">
        <PanelTitle title="Slot Details" subtitle="Click a cell to inspect assignment" />
        <div className="muted-box">Select a timetable cell to view details and AI reasoning.</div>
      </section>
    )
  }

  const getEntryType = () => {
    const name = (entry.subject_name ?? '').toLowerCase()
    if (entry.subject_type === 'LAB' || name.includes('lab')) return 'Lab'
    if (name.includes('seminar') || name.includes('workshop')) return 'Seminar'
    if (name.includes('placement')) return 'Placement Training'
    if (name.includes('aptitude')) return 'Aptitude Training'
    if (name.includes('mentoring')) return 'Mentoring'
    return 'Theory'
  }

  return (
    <section className="panel side-panel">
      <PanelTitle title="Slot Details" subtitle="AI assignment reasoning and alternatives" />

      {/* Basic Assignment Info */}
      <div className="details-section">
        <div className="detail-item">
          <span className="detail-label">Subject</span>
          <strong className="detail-value">{entry.subject_code} - {entry.subject_name}</strong>
        </div>
        <div className="detail-item">
          <span className="detail-label">Type</span>
          <strong className="detail-value">{getEntryType()}</strong>
        </div>
        <div className="detail-item">
          <span className="detail-label">Faculty</span>
          <strong className="detail-value">{entry.faculty_name}</strong>
        </div>
        <div className="detail-item">
          <span className="detail-label">Room</span>
          <strong className="detail-value">{entry.room_name}</strong>
        </div>
        <div className="detail-item">
          <span className="detail-label">Student Group</span>
          <strong className="detail-value">{entry.group_name}</strong>
        </div>
        <div className="detail-item">
          <span className="detail-label">Time Slot</span>
          <strong className="detail-value">{entry.day}, Period {entry.period_index}</strong>
        </div>
      </div>

      {/* Constraint Status */}
      {trace && (
        <>
          <div className="details-divider" />

          <div className="details-section">
            <h4 className="section-title">
              <CheckCircle2 size={14} /> Constraints Satisfied
            </h4>
            <div className="constraints-list">
              {(trace.constraints_satisfied ?? []).map((constraint: string, idx: number) => (
                <div key={idx} className="constraint-item satisfied">
                  <CheckCircle2 size={12} />
                  <span>{constraint}</span>
                </div>
              ))}
            </div>
          </div>

          {/* AI Explanation */}
          <div className="details-divider" />

          <div className="details-section">
            <h4 className="section-title">
              <Zap size={14} /> Why This Assignment?
            </h4>
            {explaining ? (
              <div className="loading-explanation">
                <Loader2 className="spin" size={16} />
                <span>Analyzing assignment reasoning...</span>
              </div>
            ) : explanation ? (
              <p className="explanation-text">{explanation}</p>
            ) : (
              <button className="secondary-btn full-width" onClick={() => onExplain(entry)} disabled={explaining}>
                <HelpCircle size={14} />
                Generate AI Explanation
              </button>
            )}
          </div>

          {/* Alternatives Considered */}
          {trace.alternative_assignments_considered && (
            <>
              <div className="details-divider" />

              <div className="details-section">
                <h4 className="section-title">
                  <MessageCircle size={14} /> Alternatives Considered
                </h4>
                <div className="alternatives-grid">
                  <div className="alt-item">
                    <span className="alt-label">Faculty Options</span>
                    <strong className="alt-count">{trace.alternative_assignments_considered.faculty}</strong>
                  </div>
                  <div className="alt-item">
                    <span className="alt-label">Room Options</span>
                    <strong className="alt-count">{trace.alternative_assignments_considered.rooms}</strong>
                  </div>
                </div>
              </div>

              {/* Rejected Alternatives */}
              {((trace.excluded_faculty ?? []).length > 0 || (trace.excluded_rooms ?? []).length > 0) && (
                <>
                  <div className="details-divider" />

                  <div className="details-section">
                    <h4 className="section-title">
                      <AlertCircle size={14} /> Why These Were Rejected
                    </h4>

                    {(trace.excluded_faculty ?? []).length > 0 && (
                      <div className="rejected-category">
                        <span className="category-label">Excluded Faculty</span>
                        {(trace.excluded_faculty ?? []).slice(0, 4).map((item: any, idx: number) => (
                          <div key={idx} className="rejected-item">
                            <strong>{item.name}</strong>
                            <span className="rejection-reason">{item.reason}</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {(trace.excluded_rooms ?? []).length > 0 && (
                      <div className="rejected-category">
                        <span className="category-label">Excluded Rooms</span>
                        {(trace.excluded_rooms ?? []).slice(0, 4).map((item: any, idx: number) => (
                          <div key={idx} className="rejected-item">
                            <strong>{item.name}</strong>
                            <span className="rejection-reason">{item.reason}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}
            </>
          )}

          {/* Confidence Score */}
          {trace.confidence_score !== undefined && (
            <>
              <div className="details-divider" />

              <div className="confidence-section">
                <h4 className="section-title">
                  <TrendingUp size={14} /> Assignment Confidence
                </h4>
                <div className="confidence-meter">
                  <div className="confidence-bar">
                    <div
                      className="confidence-fill"
                      style={{
                        width: `${Math.round(trace.confidence_score * 100)}%`,
                        backgroundColor: getConfidenceColor(trace.confidence_score),
                      }}
                    />
                  </div>
                  <span className="confidence-value">{Math.round(trace.confidence_score * 100)}%</span>
                </div>
                <span className="confidence-label">
                  {getConfidenceLabel(trace.confidence_score)}
                </span>
              </div>
            </>
          )}
        </>
      )}

      {/* Actions */}
      <div className="details-divider" />

      <div className="details-actions">
        {explanation && (
          <button className="primary-btn full-width" onClick={onPartialRegenerate}>
            <Zap size={14} />
            Partial Regeneration
          </button>
        )}
      </div>
    </section>
  )
}

function getConfidenceColor(score: number): string {
  if (score >= 0.85) return '#16a34a'  // green
  if (score >= 0.70) return '#2563eb'  // blue
  if (score >= 0.50) return '#f59e0b'  // amber
  return '#ef4444'  // red
}

function getConfidenceLabel(score: number): string {
  if (score >= 0.85) return '✓ Highly confident in this assignment'
  if (score >= 0.70) return '✓ Good confidence in this assignment'
  if (score >= 0.50) return '⚠ Moderate confidence; alternatives exist'
  return '⚠ Low confidence; consider regenerating'
}
