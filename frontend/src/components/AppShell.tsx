import { Link, Outlet, useLocation } from 'react-router-dom'
import UsageBanner from './UsageBanner'
import UserMenu from './UserMenu'

export default function AppShell() {
  const { pathname } = useLocation()

  return (
    <div className="min-h-screen bg-base text-ink font-sans">
      <header className="bg-white border-b border-border px-6 py-3 flex items-center gap-6">
        <Link to="/" className="font-display font-semibold text-cobalt text-lg tracking-tight">
          RequirementsAI
        </Link>
        <nav className="flex gap-4 text-sm">
          <Link
            to="/"
            className={pathname === '/' ? 'text-ink font-medium' : 'text-muted hover:text-ink transition-colors'}
          >
            Runs
          </Link>
        </nav>
        <div className="ml-auto flex items-center gap-4">
          <Link
            to="/new"
            className="bg-cobalt text-white text-sm font-medium px-4 py-1.5 rounded-md hover:bg-cobalt-hover transition-colors"
          >
            New Run
          </Link>
          <UserMenu />
        </div>
      </header>
      <main className="max-w-5xl mx-auto px-6 py-8">
        <UsageBanner />
        <Outlet />
      </main>
    </div>
  )
}
