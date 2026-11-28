interface PanelTitleProps {
  title: string
  subtitle: string
}

export default function PanelTitle({ title, subtitle }: PanelTitleProps) {
  return (
    <div className="panel-title">
      <h3>{title}</h3>
      <p>{subtitle}</p>
    </div>
  )
}