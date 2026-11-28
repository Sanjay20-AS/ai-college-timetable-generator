import { Outlet, Link } from 'react-router-dom'

export default function Layout() {
  return (
    <div className="compat-layout">
      <aside className="compat-sidebar">
        <h2>Timetable AI</h2>
        <nav>
          <Link to="/">Dashboard</Link>
          <Link to="/timetable">Timetable</Link>
          <Link to="/departments">Departments</Link>
          <Link to="/faculty">Faculty</Link>
          <Link to="/rooms">Rooms</Link>
        </nav>
      </aside>
      <main className="compat-content">
        <Outlet />
      </main>
    </div>
  )
}
