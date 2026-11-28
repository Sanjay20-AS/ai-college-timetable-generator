import { useEffect, useState } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import apiClient from './api/client'
import type { Role, UserProfile } from './types'
import AdminWorkspace from './pages/AdminWorkspace'
import CoordinatorWorkspace from './pages/CoordinatorWorkspace'
import FacultyWorkspace from './pages/FacultyWorkspace'
import StudentWorkspace from './pages/StudentWorkspace'
import Timetable from './pages/Timetable'
import Login from './pages/Login'
import './App.css'

function App() {
  const [token, setToken] = useState<string | null>(localStorage.getItem('auth_token'))
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [bootstrapping, setBootstrapping] = useState(true)

  useEffect(() => {
    const handleTokenChange = () => setToken(localStorage.getItem('auth_token'))
    window.addEventListener('auth-token-changed', handleTokenChange)
    if (!token) {
      setBootstrapping(false)
      return
    }
    bootstrap()
    return () => window.removeEventListener('auth-token-changed', handleTokenChange)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  const bootstrap = async () => {
    setBootstrapping(true)
    try {
      const profileResponse = await apiClient.get<UserProfile>('/auth/profile')
      setProfile(profileResponse.data)
    } catch {
      localStorage.removeItem('auth_token')
      setToken(null)
      setProfile(null)
    } finally {
      setBootstrapping(false)
    }
  }

  if (bootstrapping) {
    return <div className="app-loader">Loading...</div>
  }

  if (!profile) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }

  const role = profile.role as Role
  const defaultRoute = `/${role}`

  return (
    <Routes>
      <Route path="/login" element={<Navigate to={defaultRoute} replace />} />
      <Route path="/admin" element={<AdminWorkspace profile={profile} onLogout={() => { localStorage.removeItem('auth_token'); window.dispatchEvent(new Event('auth-token-changed')); setToken(null); setProfile(null); }} />} />
      <Route path="/coordinator" element={<CoordinatorWorkspace profile={profile} onLogout={() => { localStorage.removeItem('auth_token'); window.dispatchEvent(new Event('auth-token-changed')); setToken(null); setProfile(null); }} />} />
      <Route path="/faculty" element={<FacultyWorkspace profile={profile} onLogout={() => { localStorage.removeItem('auth_token'); window.dispatchEvent(new Event('auth-token-changed')); setToken(null); setProfile(null); }} />} />
      <Route path="/student" element={<StudentWorkspace profile={profile} onLogout={() => { localStorage.removeItem('auth_token'); window.dispatchEvent(new Event('auth-token-changed')); setToken(null); setProfile(null); }} />} />
      <Route path="/timetable" element={<Timetable />} />
      <Route path="*" element={<Navigate to={defaultRoute} replace />} />
    </Routes>
  )
}

export default App
