import { useState } from 'react'
import { Loader2 } from 'lucide-react'
import apiClient from '../api/client'

const emptyCredentials = { email: '', password: '' }

// Must match the accounts created by backend/seed.py. The student logins are
// per class now (II / III / IV Year); the old cse3a@college.edu no longer exists.
const demoAccounts = [
  { role: 'Admin', email: 'admin@college.edu' },
  { role: 'Coordinator', email: 'coordinator@college.edu' },
  { role: 'Faculty', email: 'faculty@college.edu' },
  { role: 'Student (II Year)', email: 'ii-year@college.edu' },
  { role: 'Student (III Year)', email: 'iii-year@college.edu' },
  { role: 'Student (IV Year)', email: 'iv-year@college.edu' },
]

export default function Login() {
  const [credentials, setCredentials] = useState(emptyCredentials)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleLogin = async (event: React.FormEvent) => {
    event.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const response = await apiClient.post<{ access_token: string }>('/auth/login', credentials)
      localStorage.setItem('auth_token', response.data.access_token)
      window.dispatchEvent(new Event('auth-token-changed'))
    } catch {
      setError('Invalid email or password. Use one of the demo accounts listed below.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-screen">
      <div className="login-panel">
        <div className="eyebrow">AI-Based College Timetable Generation</div>
        <h1>Sign in</h1>
        <p>Constraint-programming timetable generation with explainable assignments. Demo password: <code>Demo@1234</code></p>
        <form onSubmit={handleLogin} className="auth-form">
          <label>
            Email
            <input
              name="email"
              type="email"
              autoComplete="username"
              value={credentials.email}
              onChange={(event) => setCredentials((current) => ({ ...current, email: event.target.value }))}
              placeholder="admin@college.edu"
            />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              value={credentials.password}
              onChange={(event) => setCredentials((current) => ({ ...current, password: event.target.value }))}
              placeholder="Demo@1234"
            />
          </label>
          {error ? <div className="alert error">{error}</div> : null}
          <button type="submit" disabled={loading} className="primary-btn wide">
            {loading ? <Loader2 className="spin" size={16} /> : null}
            Sign in
          </button>
        </form>
        <div className="demo-accounts">
          <span>Demo accounts</span>
          {demoAccounts.map((account) => (
            <div key={account.email}>
              <strong>{account.role}</strong> · {account.email}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}