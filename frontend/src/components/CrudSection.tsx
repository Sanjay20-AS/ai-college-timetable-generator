import { useState, useEffect } from 'react'
import { Edit3, Trash2 } from 'lucide-react'
import PanelTitle from './PanelTitle'
import { formatValue } from '../utils/helpers'

interface FieldDef {
  key: string
  label: string
  type: 'text' | 'number' | 'select' | 'textarea'
  options?: Array<{ value: string; label: string }>
  displayMap?: Record<string, string>
}

interface CrudSectionProps {
  title: string
  subtitle: string
  rows: Array<Record<string, any>>
  fields: FieldDef[]
  buildPayload: (values: Record<string, any>) => Record<string, any>
  onCreate: (payload: Record<string, any>) => Promise<void>
  onUpdate: (id: string, payload: Record<string, any>) => Promise<void>
  onDelete: (id: string) => Promise<void>
}

export default function CrudSection({
  title,
  subtitle,
  rows,
  fields,
  buildPayload,
  onCreate,
  onUpdate,
  onDelete,
}: CrudSectionProps) {
  const [editingId, setEditingId] = useState<string | null>(null)
  const [values, setValues] = useState<Record<string, any>>({})
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (editingId) {
      const row = rows.find((item) => item.id === editingId)
      if (row) {
        const next: Record<string, any> = {}
        fields.forEach((field) => {
          const raw = row[field.key]
          next[field.key] = Array.isArray(raw) ? raw.join(', ') : raw ?? ''
        })
        setValues(next)
      }
    }
  }, [editingId, fields, rows])

  const reset = () => {
    setEditingId(null)
    setValues({})
  }

  const submit = async () => {
    setSaving(true)
    try {
      const payload = buildPayload(values)
      if (editingId) {
        await onUpdate(editingId, payload)
      } else {
        await onCreate(payload)
      }
      reset()
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="panel">
      <PanelTitle title={title} subtitle={subtitle} />
      <div className="editor-grid">
        {fields.map((field) => (
          <label key={field.key}>
            {field.label}
            {field.type === 'select' ? (
              <select
                value={values[field.key] ?? ''}
                onChange={(event) =>
                  setValues((current) => ({ ...current, [field.key]: event.target.value }))
                }
              >
                <option value="">Select</option>
                {(field.options ?? []).map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            ) : field.type === 'textarea' ? (
              <textarea
                rows={3}
                value={values[field.key] ?? ''}
                onChange={(event) =>
                  setValues((current) => ({ ...current, [field.key]: event.target.value }))
                }
              />
            ) : (
              <input
                type={field.type}
                value={values[field.key] ?? ''}
                onChange={(event) =>
                  setValues((current) => ({ ...current, [field.key]: event.target.value }))
                }
              />
            )}
          </label>
        ))}
      </div>
      <div className="form-actions">
        <button className="primary-btn" onClick={submit} disabled={saving}>
          {editingId ? 'Update' : 'Add'} {title}
        </button>
        {editingId ? (
          <button className="ghost-btn" onClick={reset}>
            Cancel edit
          </button>
        ) : null}
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {fields.map((field) => (
                <th key={field.key}>{field.label}</th>
              ))}
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                {fields.map((field) => {
                  let displayValue = row[field.key]
                  
                  // Handle arrays of IDs with displayMap
                  if (Array.isArray(displayValue) && field.displayMap) {
                    displayValue = displayValue.map(id => field.displayMap?.[id] || id)
                  }
                  
                  // Handle single ID with displayMap
                  if (typeof displayValue === 'string' && field.displayMap) {
                    displayValue = field.displayMap[displayValue] || displayValue
                  }
                  
                  return <td key={field.key}>{formatValue(displayValue)}</td>
                })}
                <td>
                  <button
                    className="icon-btn"
                    onClick={() => setEditingId(row.id)}
                  >
                    <Edit3 size={14} />
                  </button>
                  <button
                    className="icon-btn danger"
                    onClick={() => onDelete(row.id)}
                  >
                    <Trash2 size={14} />
                  </button>
                </td>
              </tr>
            ))}
            {!rows.length ? (
              <tr>
                <td colSpan={fields.length + 1} className="empty-cell">
                  No records yet.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </section>
  )
}