import { Calendar } from 'lucide-react'

interface SemesterBadgeProps {
  semester?: number
  academicYear?: string
  className?: string
}

export default function SemesterBadge({ semester, academicYear, className = '' }: SemesterBadgeProps) {
  if (!semester) return null

  const isOdd = semester % 2 === 1
  const semesterType = isOdd ? 'Odd' : 'Even'
  
  return (
    <div className={`semester-badge ${className}`}>
      <Calendar size={14} />
      <span>
        Semester {semester} ({semesterType})
        {academicYear && ` • ${academicYear}`}
      </span>
    </div>
  )
}
