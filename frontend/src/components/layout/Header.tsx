import { useLocation, Link } from 'react-router-dom';
import { useRuns } from '../../hooks/useRuns';

function buildCrumbs(pathname: string, runs: ReturnType<typeof useRuns>['runs']) {
  const parts = pathname.split('/').filter(Boolean);
  const crumbs: { label: string; to?: string }[] = [];

  if (parts[0] === 'new') {
    crumbs.push({ label: 'Analyses', to: '/analyses' });
    crumbs.push({ label: 'New Analysis' });
  } else if (parts[0] === 'analyses') {
    crumbs.push({ label: 'Analyses' });
  } else if (parts[0] === 'analysis' && parts[1]) {
    const run = runs.find((r) => r.id === parts[1]);
    crumbs.push({ label: 'Analyses', to: '/analyses' });
    if (run) {
      crumbs.push({ label: `${run.gene} ${run.variant}` });
    } else {
      crumbs.push({ label: parts[1].slice(0, 8) + '…' });
    }
  } else if (parts[0] === 'molecules') {
    crumbs.push({ label: 'Molecules' });
  } else if (parts[0] === 'targets') {
    crumbs.push({ label: 'Targets' });
  } else if (parts[0] === 'batch') {
    crumbs.push({ label: 'Batch' });
  } else if (parts[0] === 'compare') {
    crumbs.push({ label: 'Compare' });
  } else if (parts[0] === 'benchmark') {
    crumbs.push({ label: 'Benchmark' });
  } else if (parts[0] === 'settings') {
    crumbs.push({ label: 'Settings' });
  } else if (parts[0] === 'chat') {
    crumbs.push({ label: 'Chat' });
  } else if (parts[0] === 'patients' && parts[1]) {
    crumbs.push({ label: 'Patients', to: '/patients' });
    crumbs.push({ label: parts[1].slice(0, 8) + '…' });
  } else if (parts[0] === 'patients') {
    crumbs.push({ label: 'Patients' });
  }

  return crumbs;
}

export function Header() {
  const location = useLocation();
  const { runs } = useRuns();
  const crumbs = buildCrumbs(location.pathname, runs);

  const role = localStorage.getItem('helix_role') ?? 'researcher';
  const initial = role[0].toUpperCase();

  return (
    <header className="h-12 border-b border-gray-200 bg-white flex items-center justify-between px-3 md:px-5 shrink-0">
      {/* Mobile hamburger */}
      <button
        onClick={() => window.dispatchEvent(new CustomEvent('helix:open-sidebar'))}
        className="md:hidden p-2 -ml-2 text-gray-600 hover:text-gray-900"
        aria-label="Open menu"
      >
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5" />
        </svg>
      </button>

      {/* Breadcrumb */}
      <nav className="flex items-center gap-1 text-sm flex-1 min-w-0 truncate">
        {crumbs.map((crumb, i) => (
          <span key={i} className="flex items-center gap-1">
            {i > 0 && <span className="text-gray-300 text-xs mx-0.5">/</span>}
            {crumb.to ? (
              <Link to={crumb.to} className="text-gray-400 hover:text-gray-600 transition-colors text-sm">
                {crumb.label}
              </Link>
            ) : (
              <span className="text-gray-700 text-sm">{crumb.label}</span>
            )}
          </span>
        ))}
        {crumbs.length === 0 && <span className="text-gray-400 text-sm">helix</span>}
      </nav>

      {/* Right area */}
      <div className="flex items-center gap-2">
        {/* Search trigger */}
        <button
          onClick={() => {
            const event = new KeyboardEvent('keydown', { key: 'k', metaKey: true, bubbles: true });
            window.dispatchEvent(event);
          }}
          className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-gray-50 border border-gray-200 text-gray-400 hover:text-gray-600 text-xs transition-colors"
        >
          <span>Search...</span>
          <kbd className="text-[10px] bg-gray-100 px-1.5 py-0.5 rounded font-mono">⌘K</kbd>
        </button>

        {/* User avatar */}
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-full bg-emerald-500/20 border border-emerald-500/30 flex items-center justify-center">
            <span className="text-[10px] font-semibold text-emerald-400 font-mono">{initial}</span>
          </div>
        </div>
      </div>
    </header>
  );
}
