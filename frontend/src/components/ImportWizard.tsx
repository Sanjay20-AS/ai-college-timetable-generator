import { useState, useRef } from 'react'
import apiClient from '../api/client'

interface ImportWizardProps {
  entity: string
  onImportComplete: () => void
}

interface ValidationFlag {
  row: number
  field: string
  message: string
  severity: 'error' | 'warning'
}

interface ParsedRow {
  [key: string]: string
}

export default function ImportWizard({ entity, onImportComplete }: ImportWizardProps) {
  const [file, setFile] = useState<File | null>(null)
  const [parsedRows, setParsedRows] = useState<ParsedRow[]>([])
  const [validationFlags, setValidationFlags] = useState<ValidationFlag[]>([])
  const [previewOpen, setPreviewOpen] = useState(false)
  const [importing, setImporting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const parseCSV = (text: string): ParsedRow[] => {
    const lines = text.split('\n').filter((line) => line.trim())
    if (lines.length < 2) return []
    const headers = lines[0].split(',').map((h) => h.trim().replace(/^"|"$/g, ''))
      return lines
        .slice(1)
        .map((_line, _lineIndex) => {
          const values = _line.split(',').map((v: string) => v.trim().replace(/^"|"$/g, ''))
        const row: ParsedRow = {}
        headers.forEach((header, i) => {
          row[header] = values[i] ?? ''
        })
        return row
      })
  }

  const validateRows = (rows: ParsedRow[]): ValidationFlag[] => {
    const flags: ValidationFlag[] = []
    rows.forEach((row, index) => {
      const rowNum = index + 2
      Object.entries(row).forEach(([key, value]) => {
        if (!value.trim()) {
          flags.push({
            row: rowNum,
            field: key,
            message: `Row ${rowNum}: missing ${key}`,
            severity: 'error',
          })
        }
      })
    })
    return flags
  }

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const selected = event.target.files?.[0]
    if (!selected) return

    setFile(selected)
    setError(null)
    setValidationFlags([])
    setParsedRows([])
    setPreviewOpen(false)

    const reader = new FileReader()
    reader.onload = (e) => {
      const text = e.target?.result as string
      const rows = parseCSV(text)
      setParsedRows(rows)
      const flags = validateRows(rows)
      setValidationFlags(flags)
      setPreviewOpen(true)
    }
    reader.onerror = () => {
      setError('Failed to read file. Please try again.')
    }
    reader.readAsText(selected)
  }

  const handleConfirm = async () => {
    if (!file) return
    setImporting(true)
    setError(null)
    try {
      const formData = new FormData()
      formData.append('file', file)
      formData.append('entity', entity)
      await apiClient.post('/data/import', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      onImportComplete()
      setFile(null)
      setParsedRows([])
      setValidationFlags([])
      setPreviewOpen(false)
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    } catch (err) {
      setError('Import failed. Please check the file format and try again.')
    } finally {
      setImporting(false)
    }
  }

  const handleCancel = () => {
    setFile(null)
    setParsedRows([])
    setValidationFlags([])
    setPreviewOpen(false)
    setError(null)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  return (
    <section className="panel">
      <div className="panel-title">
        <h3>Import {entity}</h3>
        <p>Upload a CSV file to bulk-import records</p>
      </div>

      <div className="import-upload-area">
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv,.xlsx"
          onChange={handleFileChange}
          className="import-file-input"
          id={`import-${entity}`}
        />
        <label htmlFor={`import-${entity}`} className="import-file-label">
          Choose CSV or Excel file
        </label>
        {file ? (
          <span className="import-filename">{file.name}</span>
        ) : null}
      </div>

      {error ? <div className="alert error">{error}</div> : null}

      {previewOpen && parsedRows.length > 0 ? (
        <div className="import-preview">
          <h4>Preview ({parsedRows.length} rows)</h4>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {Object.keys(parsedRows[0]).map((key) => (
                    <th key={key}>{key}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {parsedRows.slice(0, 10).map((row, index) => (
                  <tr key={index}>
                    {Object.values(row).map((value, i) => (
                      <td key={i}>{value || '-'}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {validationFlags.length > 0 ? (
            <div className="validation-flags">
              <h4>Validation Issues</h4>
              <ul>
                {validationFlags.map((flag, index) => (
                  <li key={index} className={`flag-${flag.severity}`}>
                    {flag.message}
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="alert info">All rows look valid.</div>
          )}

          <div className="form-actions">
            <button
              className="primary-btn"
              onClick={handleConfirm}
              disabled={importing || validationFlags.some((f) => f.severity === 'error')}
            >
              {importing ? 'Importing...' : 'Confirm Import'}
            </button>
            <button className="ghost-btn" onClick={handleCancel}>
              Cancel
            </button>
          </div>
        </div>
      ) : null}
    </section>
  )
}