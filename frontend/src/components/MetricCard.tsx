import type { ReactNode } from 'react'

interface MetricCardProps {
  title: string
  value: number
  icon: ReactNode
}

export default function MetricCard({ title, value, icon }: MetricCardProps) {
  return (
    <article className="metric-card">
      <div className="metric-icon">{icon}</div>
      <div>
        <div className="metric-title">{title}</div>
        <div className="metric-value">{value}</div>
      </div>
    </article>
  )
}