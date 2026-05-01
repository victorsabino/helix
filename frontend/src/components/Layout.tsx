import { Link, useLocation } from 'react-router-dom';
import type { Role } from '../types';

interface NavItem {
  path: string;
  label: string;
  icon: string;
}

const NAV: Record<Role, NavItem[]> = {
  clinician: [
    { path: '/pipeline/new', label: 'New Analysis', icon: '🩺' },
  ],
  researcher: [
    { path: '/pipeline/new', label: 'New Analysis', icon: '🔬' },
    { path: '/batch', label: 'Batch Mode', icon: '📋' },
    { path: '/compare', label: 'Compare Runs', icon: '⚖️' },
  ],
  biotech: [
    { path: '/projects', label: 'Projects', icon: '📁' },
    { path: '/pipeline/new', label: 'New Analysis', icon: '➕' },
    { path: '/compare', label: 'Compare Runs', icon: '⚖️' },
  ],
};

const ROLE_ACCENTS: Record<Role, { badge: string; dot: string; active: string }> = {
  clinician: { badge: 'text-emerald-400', dot: 'bg-emerald-500', active: 'bg-emerald-900/40 text-emerald-300 border-emerald-800' },
  researcher: { badge: 'text-blue-400', dot: 'bg-blue-500', active: 'bg-blue-900/40 text-blue-300 border-blue-800' },
  biotech: { badge: 'text-purple-400', dot: 'bg-purple-500', active: 'bg-purple-900/40 text-purple-300 border-purple-800' },
};

const ROLE_LABELS: Record<Role, string> = {
  clinician: 'Clinician',
  researcher: 'Researcher',
  biotech: 'Biotech',
};

interface Props {
  role: Role;
  onSwitchRole: () => void;
  children: React.ReactNode;
}

export function Layout({ role, onSwitchRole, children }: Props) {
  const location = useLocation();
  const nav = NAV[role];
  const accent = ROLE_ACCENTS[role];

  return (
    <div className="min-h-screen bg-gray-950 text-white flex">
      {/* Sidebar */}
      <aside className="w-56 shrink-0 bg-gray-900 border-r border-gray-800 flex flex-col">
        <div className="px-4 py-5 border-b border-gray-800">
          <div className="flex items-center gap-2 mb-1">
            <div className={`w-2 h-2 rounded-full ${accent.dot}`} />
            <span className="font-bold text-base tracking-tight">Helix</span>
          </div>
          <span className={`text-xs font-mono ${accent.badge}`}>{ROLE_LABELS[role]}</span>
        </div>

        <nav className="flex-1 p-3 flex flex-col gap-1">
          {nav.map(({ path, label, icon }) => {
            const isActive = location.pathname === path;
            return (
              <Link
                key={path}
                to={path}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors border ${
                  isActive
                    ? accent.active
                    : 'text-gray-400 hover:text-white hover:bg-gray-800 border-transparent'
                }`}
              >
                <span>{icon}</span>
                {label}
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-gray-800">
          <button
            onClick={onSwitchRole}
            className="w-full text-xs text-gray-500 hover:text-gray-300 py-2 px-3 rounded-lg hover:bg-gray-800 transition text-left"
          >
            ↩ Switch role
          </button>
        </div>
      </aside>

      {/* Main */}
      <div className="flex-1 flex flex-col min-w-0">
        <main className="flex-1 p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
