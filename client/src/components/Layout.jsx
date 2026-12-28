import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../lib/auth.jsx';
import { Logo } from './ui.jsx';

export default function Layout() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  return (
    <div className="min-h-screen">
      <header className="border-b border-chalk-3 bg-chalk/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <Link to="/" className="text-ink no-underline"><Logo /></Link>
          <nav className="flex items-center gap-1 text-sm" aria-label="Main">
            <NavLink to="/" end className={({ isActive }) => `rounded-md px-3 py-1.5 font-semibold no-underline ${isActive ? 'bg-chalk-2 text-ink' : 'text-ink-2 hover:text-ink'}`}>Start</NavLink>
            <NavLink to="/plans" className={({ isActive }) => `rounded-md px-3 py-1.5 font-semibold no-underline ${isActive ? 'bg-chalk-2 text-ink' : 'text-ink-2 hover:text-ink'}`}>My plans</NavLink>
            <span className="mx-2 hidden h-5 w-px bg-chalk-3 sm:block" />
            <span className="hidden text-ink-3 sm:inline">{user?.name}</span>
            <button className="btn-quiet ml-2" onClick={async () => { await logout(); nav('/login'); }}>Sign out</button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10"><Outlet /></main>
    </div>
  );
}
