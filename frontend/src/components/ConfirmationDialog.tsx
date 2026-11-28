interface ConfirmationDialogProps {
  title: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
  dangerous?: boolean
  open: boolean
  onConfirm: () => void
  onCancel: () => void
}

export default function ConfirmationDialog({
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  dangerous = false,
  open,
  onConfirm,
  onCancel,
}: ConfirmationDialogProps) {
  if (!open) {
    return null
  }

  return (
    <div className="dialog-overlay" onClick={onCancel}>
      <div className="dialog-modal" onClick={(event) => event.stopPropagation()}>
        <h3 className="dialog-title">{title}</h3>
        <p className="dialog-message">{message}</p>
        <div className="dialog-actions">
          <button className="secondary-btn" onClick={onCancel}>
            {cancelLabel}
          </button>
          <button
            className={dangerous ? 'primary-btn danger-btn' : 'primary-btn'}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}