import type { Role } from '../types';

interface Props {
  onSelect: (role: Role) => void;
}

const ROLES: { role: Role; icon: string; title: string; subtitle: string; accent: string; border: string; bg: string; items: string[] }[] = [
  {
    role: 'clinician',
    icon: '🩺',
    title: "I'm a Clinician",
    subtitle: 'Plain-language results for patient decisions',
    accent: 'text-emerald-400',
    border: 'border-emerald-800 hover:border-emerald-500',
    bg: 'hover:bg-emerald-950/30',
    items: ['Traffic-light safety ratings', 'Patient-friendly summaries', 'Top candidate cards', 'PDF report export'],
  },
  {
    role: 'researcher',
    icon: '🔬',
    title: "I'm a Researcher",
    subtitle: 'Full data, exports, and batch analysis',
    accent: 'text-blue-400',
    border: 'border-blue-800 hover:border-blue-500',
    bg: 'hover:bg-blue-950/30',
    items: ['Full data tables', 'CSV / SDF / JSON export', 'Batch variant input', 'Publication-quality radar chart'],
  },
  {
    role: 'biotech',
    icon: '🏗️',
    title: "I'm in Biotech",
    subtitle: 'Project management and custom scoring',
    accent: 'text-purple-400',
    border: 'border-purple-800 hover:border-purple-500',
    bg: 'hover:bg-purple-950/30',
    items: ['Project dashboard', 'Run annotations & tags', 'Custom scoring weights', 'Lead optimization triggers'],
  },
];

export function RoleSelector({ onSelect }: Props) {
  return (
    <div className="min-h-screen bg-gray-950 flex flex-col items-center justify-center px-4 py-12">
      <div className="mb-12 text-center">
        <div className="inline-flex items-center gap-2 mb-4">
          <div className="w-3 h-3 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-xs font-mono text-emerald-500 uppercase tracking-widest">AI Drug Discovery</span>
        </div>
        <h1 className="text-5xl font-bold text-white tracking-tight mb-3">Helix</h1>
        <p className="text-gray-400 text-lg max-w-md">
          Choose your role to get a tailored experience.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 max-w-4xl w-full">
        {ROLES.map(({ role, icon, title, subtitle, accent, border, bg, items }) => (
          <button
            key={role}
            onClick={() => onSelect(role)}
            className={`flex flex-col gap-4 bg-gray-900 border ${border} ${bg} rounded-2xl p-6 text-left transition-all duration-200 cursor-pointer`}
          >
            <div className="text-4xl">{icon}</div>
            <div>
              <h2 className={`text-xl font-bold ${accent}`}>{title}</h2>
              <p className="text-gray-400 text-sm mt-1">{subtitle}</p>
            </div>
            <ul className="flex flex-col gap-1.5 mt-auto">
              {items.map((item) => (
                <li key={item} className="text-xs text-gray-500 flex items-center gap-2">
                  <span className={`w-1 h-1 rounded-full ${accent.replace('text-', 'bg-')}`} />
                  {item}
                </li>
              ))}
            </ul>
          </button>
        ))}
      </div>
    </div>
  );
}
