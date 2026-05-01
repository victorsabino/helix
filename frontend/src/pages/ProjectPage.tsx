import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  getProject,
  addNotebookEntry,
  updateProjectMolecule,
  linkProjectPatient,
  addProjectReference,
  listPatients,
  getMolSvgUrl,
} from '../api/client';
import type { ProjectDetail, ProjectMolecule, NotebookEntry, ProjectPatient, ProjectReference } from '../api/client';
import { SimilaritySearch } from '../components/research/SimilaritySearch';
import { SimilarityMatrix } from '../components/research/SimilarityMatrix';

// ─── Molecule status pipeline ─────────────────────────────────────────────────

const MOL_STATUSES = [
  { key: 'saved', label: 'Saved', color: 'gray' },
  { key: 'reviewing', label: 'Reviewing', color: 'blue' },
  { key: 'promising', label: 'Promising', color: 'amber' },
  { key: 'synthesis', label: 'Synthesis', color: 'purple' },
  { key: 'testing', label: 'Testing', color: 'orange' },
  { key: 'active', label: 'Active', color: 'emerald' },
  { key: 'rejected', label: 'Rejected', color: 'red' },
];

const MOL_STATUS_STYLES: Record<string, string> = {
  saved: 'bg-gray-100 text-gray-600 border-gray-200',
  reviewing: 'bg-blue-50 text-blue-700 border-blue-200',
  promising: 'bg-amber-50 text-amber-700 border-amber-200',
  synthesis: 'bg-purple-50 text-purple-700 border-purple-200',
  testing: 'bg-orange-50 text-orange-700 border-orange-200',
  active: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  rejected: 'bg-red-50 text-red-700 border-red-200',
};

const MOL_PIPELINE_COLORS: Record<string, string> = {
  saved: 'bg-gray-300',
  reviewing: 'bg-blue-400',
  promising: 'bg-amber-400',
  synthesis: 'bg-purple-400',
  testing: 'bg-orange-400',
  active: 'bg-emerald-500',
  rejected: 'bg-red-400',
};

// ─── Icons ────────────────────────────────────────────────────────────────────

function ChevronDownIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 8.25l-7.5 7.5-7.5-7.5" />
    </svg>
  );
}

function ChevronUpIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 15.75l7.5-7.5 7.5 7.5" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
    </svg>
  );
}

function BackIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18" />
    </svg>
  );
}

// ─── Status Badge ─────────────────────────────────────────────────────────────

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    active: 'bg-emerald-50 text-emerald-700 border border-emerald-200',
    completed: 'bg-blue-50 text-blue-700 border border-blue-200',
    archived: 'bg-gray-100 text-gray-500 border border-gray-200',
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium ${styles[status] ?? styles.archived}`}>
      {status}
    </span>
  );
}

// ─── Stat Card ────────────────────────────────────────────────────────────────

function StatCard({ label, value, color = 'gray' }: { label: string; value: number; color?: string }) {
  const colors: Record<string, string> = {
    gray: 'text-gray-900',
    emerald: 'text-emerald-600',
    blue: 'text-blue-600',
    purple: 'text-purple-600',
    amber: 'text-amber-600',
  };
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4">
      <p className={`text-2xl font-bold ${colors[color] ?? colors.gray}`}>{value}</p>
      <p className="text-xs text-gray-500 mt-0.5">{label}</p>
    </div>
  );
}

// ─── Molecule Pipeline ────────────────────────────────────────────────────────

function MoleculePipeline() {
  const pipeline = MOL_STATUSES.filter((s) => s.key !== 'rejected');
  return (
    <div className="flex items-center gap-1 flex-wrap">
      {pipeline.map((s, i) => (
        <div key={s.key} className="flex items-center gap-1">
          <div className="flex items-center gap-1">
            <div className={`w-2.5 h-2.5 rounded-full ${MOL_PIPELINE_COLORS[s.key]}`} />
            <span className="text-[11px] text-gray-500">{s.label}</span>
          </div>
          {i < pipeline.length - 1 && <span className="text-gray-200 text-xs">→</span>}
        </div>
      ))}
      <div className="flex items-center gap-1 ml-1">
        <div className={`w-2.5 h-2.5 rounded-full ${MOL_PIPELINE_COLORS.rejected}`} />
        <span className="text-[11px] text-gray-500">Rejected</span>
      </div>
    </div>
  );
}

// ─── Molecule Card ────────────────────────────────────────────────────────────

function MoleculeCard({
  mol,
  projectId,
  onUpdate,
}: {
  mol: ProjectMolecule;
  projectId: string;
  onUpdate: (updated: ProjectMolecule) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [changingStatus, setChangingStatus] = useState(false);
  const [showSimilar, setShowSimilar] = useState(false);
  const [reason, setReason] = useState(mol.decision_reason ?? '');
  const [saving, setSaving] = useState(false);

  const handleStatusChange = async (newStatus: string) => {
    setSaving(true);
    try {
      const updated = await updateProjectMolecule(projectId, String(mol.id), {
        status: newStatus,
        decision_reason: reason,
      });
      onUpdate(updated);
      setChangingStatus(false);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
      <div className="p-4">
        <div className="flex items-start gap-4">
          {mol.smiles ? (
            <img
              src={getMolSvgUrl(mol.smiles, 120, 120)}
              alt={mol.name ?? 'molecule'}
              className="w-24 h-24 rounded-lg border border-gray-100 bg-gray-50 object-contain shrink-0"
            />
          ) : (
            <div className="w-24 h-24 rounded-lg border border-gray-100 bg-gray-50 flex items-center justify-center text-gray-300 shrink-0">
              <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <circle cx="5" cy="12" r="2" />
                <circle cx="19" cy="6" r="2" />
                <circle cx="19" cy="18" r="2" />
                <path strokeLinecap="round" d="M7 12h5m2.5-4.5L12 12l4.5 4.5" />
              </svg>
            </div>
          )}

          <div className="flex-1 min-w-0">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h4 className="font-semibold text-gray-900 text-sm">{mol.name ?? 'Unnamed molecule'}</h4>
                {mol.smiles && (
                  <p className="text-[10px] text-gray-400 font-mono mt-0.5 truncate max-w-xs">{mol.smiles}</p>
                )}
              </div>
              <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium border ${MOL_STATUS_STYLES[mol.status] ?? MOL_STATUS_STYLES.saved}`}>
                {mol.status}
              </span>
            </div>

            <div className="flex items-center gap-4 mt-2">
              {mol.binding_score != null && (
                <div className="text-xs">
                  <span className="text-gray-400">Binding: </span>
                  <span className="font-medium text-gray-700">{mol.binding_score.toFixed(2)}</span>
                </div>
              )}
              {mol.qed != null && (
                <div className="text-xs">
                  <span className="text-gray-400">QED: </span>
                  <span className="font-medium text-gray-700">{mol.qed.toFixed(3)}</span>
                </div>
              )}
            </div>

            <div className="flex items-center gap-2 mt-3">
              <button
                onClick={() => setExpanded((e) => !e)}
                className="text-xs text-gray-500 hover:text-gray-700 flex items-center gap-1 transition-colors"
              >
                {expanded ? <ChevronUpIcon /> : <ChevronDownIcon />}
                {expanded ? 'Less' : 'Details'}
              </button>
              <button
                onClick={() => setChangingStatus((c) => !c)}
                className="text-xs text-blue-600 hover:text-blue-700 transition-colors"
              >
                Change status
              </button>
              {mol.smiles && (
                <button
                  onClick={() => setShowSimilar((v) => !v)}
                  className="text-xs text-emerald-600 hover:text-emerald-700 transition-colors"
                >
                  Find similar
                </button>
              )}
            </div>
          </div>
        </div>

        {expanded && (
          <div className="mt-4 pt-4 border-t border-gray-100">
            {mol.mechanism_hypothesis && (
              <div className="mb-3">
                <p className="text-xs font-medium text-gray-500 mb-1">Mechanism hypothesis</p>
                <p className="text-sm text-gray-700">{mol.mechanism_hypothesis}</p>
              </div>
            )}
            {mol.decision_reason && (
              <div>
                <p className="text-xs font-medium text-gray-500 mb-1">Decision reason</p>
                <p className="text-sm text-gray-700">{mol.decision_reason}</p>
              </div>
            )}
          </div>
        )}

        {changingStatus && (
          <div className="mt-4 pt-4 border-t border-gray-100">
            <p className="text-xs font-medium text-gray-600 mb-2">Move to status:</p>
            <div className="flex flex-wrap gap-2 mb-3">
              {MOL_STATUSES.filter((s) => s.key !== mol.status).map((s) => (
                <button
                  key={s.key}
                  onClick={() => handleStatusChange(s.key)}
                  disabled={saving}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-all ${MOL_STATUS_STYLES[s.key] ?? MOL_STATUS_STYLES.saved} hover:opacity-80 disabled:opacity-50`}
                >
                  {s.label}
                </button>
              ))}
            </div>
            <div>
              <label className="text-xs text-gray-500 block mb-1">Decision reason (optional)</label>
              <input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Why are you making this change?"
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200 focus:border-blue-400"
              />
            </div>
          </div>
        )}

        {showSimilar && mol.smiles && (
          <div className="mt-4 pt-4 border-t border-gray-100">
            <SimilaritySearch initialSmiles={mol.smiles} embedded />
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Notebook Tab ─────────────────────────────────────────────────────────────

const ENTRY_TYPE_STYLES: Record<string, string> = {
  note: 'bg-gray-100 text-gray-600',
  decision: 'bg-blue-50 text-blue-700',
  result: 'bg-emerald-50 text-emerald-700',
  milestone: 'bg-amber-50 text-amber-700',
};

function NotebookEntryCard({ entry }: { entry: NotebookEntry }) {
  const isDecision = entry.entry_type === 'decision';
  const isMilestone = entry.entry_type === 'milestone';
  const borderColor = isDecision
    ? entry.outcome === 'negative' ? 'border-l-red-400' : 'border-l-emerald-400'
    : isMilestone
    ? 'border-l-amber-400'
    : 'border-l-gray-200';

  return (
    <div className={`bg-white border border-gray-200 rounded-xl p-4 border-l-4 ${borderColor}`}>
      <div className="flex items-start justify-between gap-3 mb-2">
        <h4 className="font-semibold text-gray-900 text-sm">{entry.title}</h4>
        <div className="flex items-center gap-2 shrink-0">
          <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-[10px] font-medium ${ENTRY_TYPE_STYLES[entry.entry_type] ?? ENTRY_TYPE_STYLES.note}`}>
            {entry.entry_type}
          </span>
          {entry.created_at && (
            <span className="text-[10px] text-gray-400">
              {new Date(entry.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
            </span>
          )}
        </div>
      </div>
      {entry.content && (
        <p className="text-sm text-gray-600 whitespace-pre-wrap leading-relaxed">{entry.content}</p>
      )}
    </div>
  );
}

// ─── References Tab ───────────────────────────────────────────────────────────

const REF_TYPE_STYLES: Record<string, string> = {
  pubmed: 'bg-blue-50 text-blue-700',
  clinicaltrial: 'bg-purple-50 text-purple-700',
  url: 'bg-gray-100 text-gray-600',
};

function ReferenceCard({ ref }: { ref: ProjectReference }) {
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4">
      <div className="flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-2 mb-1">
            {ref.url ? (
              <a href={ref.url} target="_blank" rel="noopener noreferrer" className="font-medium text-sm text-blue-600 hover:underline leading-snug">
                {ref.title ?? ref.ref_id ?? ref.url}
              </a>
            ) : (
              <p className="font-medium text-sm text-gray-900 leading-snug">{ref.title ?? ref.ref_id}</p>
            )}
            <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-[10px] font-medium shrink-0 ${REF_TYPE_STYLES[ref.ref_type] ?? REF_TYPE_STYLES.url}`}>
              {ref.ref_type === 'clinicaltrial' ? 'Clinical Trial' : ref.ref_type === 'pubmed' ? 'PubMed' : 'URL'}
            </span>
          </div>
          {ref.ref_id && ref.ref_type !== 'url' && (
            <p className="text-xs text-gray-400 font-mono">{ref.ref_id}</p>
          )}
          {ref.notes && <p className="text-xs text-gray-500 mt-1">{ref.notes}</p>}
        </div>
      </div>
    </div>
  );
}

// ─── Main Page ────────────────────────────────────────────────────────────────

type Tab = 'overview' | 'molecules' | 'notebook' | 'patients' | 'references';

export function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<Tab>('overview');

  // Notebook form
  const [showNoteForm, setShowNoteForm] = useState(false);
  const [noteTitle, setNoteTitle] = useState('');
  const [noteContent, setNoteContent] = useState('');
  const [noteType, setNoteType] = useState<'note' | 'decision' | 'result' | 'milestone'>('note');
  const [savingNote, setSavingNote] = useState(false);

  // Patient link form
  const [showPatientForm, setShowPatientForm] = useState(false);
  const [allPatients, setAllPatients] = useState<{ id: number; name: string }[]>([]);
  const [selectedPatientId, setSelectedPatientId] = useState('');
  const [savingPatient, setSavingPatient] = useState(false);

  // Reference form
  const [showRefForm, setShowRefForm] = useState(false);
  const [refType, setRefType] = useState<'pubmed' | 'clinicaltrial' | 'url'>('pubmed');
  const [refId, setRefId] = useState('');
  const [refTitle, setRefTitle] = useState('');
  const [refUrl, setRefUrl] = useState('');
  const [refNotes, setRefNotes] = useState('');
  const [savingRef, setSavingRef] = useState(false);

  const load = useCallback(() => {
    if (!id) return;
    getProject(id)
      .then(setProject)
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const handleAddNote = async () => {
    if (!id || !noteTitle.trim()) return;
    setSavingNote(true);
    try {
      const entry = await addNotebookEntry(id, { title: noteTitle, content: noteContent, entry_type: noteType });
      setProject((p) => p ? { ...p, entries: [entry, ...p.entries], entry_count: p.entry_count + 1 } : p);
      setNoteTitle('');
      setNoteContent('');
      setNoteType('note');
      setShowNoteForm(false);
    } finally {
      setSavingNote(false);
    }
  };

  const handleLinkPatient = async () => {
    if (!id || !selectedPatientId) return;
    setSavingPatient(true);
    try {
      await linkProjectPatient(id, selectedPatientId);
      load();
      setShowPatientForm(false);
      setSelectedPatientId('');
    } finally {
      setSavingPatient(false);
    }
  };

  const handleAddRef = async () => {
    if (!id) return;
    setSavingRef(true);
    try {
      const ref = await addProjectReference(id, {
        ref_type: refType,
        ref_id: refId || undefined,
        title: refTitle || undefined,
        url: refUrl || undefined,
        notes: refNotes || undefined,
      });
      setProject((p) => p ? { ...p, references: [...p.references, ref] } : p);
      setRefId('');
      setRefTitle('');
      setRefUrl('');
      setRefNotes('');
      setShowRefForm(false);
    } finally {
      setSavingRef(false);
    }
  };

  const openPatientForm = async () => {
    setShowPatientForm(true);
    const result = await listPatients();
    setAllPatients(result.patients as { id: number; name: string }[]);
  };

  const handleMolUpdate = (updated: ProjectMolecule) => {
    setProject((p) =>
      p ? { ...p, molecules: p.molecules.map((m) => (m.id === updated.id ? updated : m)) } : p
    );
  };

  if (loading) {
    return (
      <div className="flex-1 flex items-center justify-center bg-gray-50">
        <div className="text-sm text-gray-400">Loading project...</div>
      </div>
    );
  }

  if (!project) {
    return (
      <div className="flex-1 flex items-center justify-center bg-gray-50">
        <div className="text-sm text-gray-500">Project not found</div>
      </div>
    );
  }

  const TABS: { key: Tab; label: string; count?: number }[] = [
    { key: 'overview', label: 'Overview' },
    { key: 'molecules', label: 'Molecules', count: project.molecule_count },
    { key: 'notebook', label: 'Notebook', count: project.entry_count },
    { key: 'patients', label: 'Patients', count: project.patient_count },
    { key: 'references', label: 'References', count: project.references.length },
  ];

  return (
    <div className="flex-1 overflow-auto bg-gray-50">
      <div className="max-w-5xl mx-auto px-6 py-8">
        {/* Back button */}
        <button
          onClick={() => navigate('/projects')}
          className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-700 mb-4 transition-colors"
        >
          <BackIcon />
          All Projects
        </button>

        {/* Project header */}
        <div className="bg-white border border-gray-200 rounded-xl p-6 mb-6">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 mb-1">
                <h1 className="text-xl font-semibold text-gray-900">{project.name}</h1>
                <StatusBadge status={project.status} />
              </div>
              {(project.gene || project.variant) && (
                <p className="text-sm text-gray-500 font-mono">
                  {project.gene}{project.variant ? ` · ${project.variant}` : ''}
                </p>
              )}
              {project.description && (
                <p className="text-sm text-gray-600 mt-2 max-w-2xl">{project.description}</p>
              )}
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex items-center gap-0.5 mb-6 border-b border-gray-200">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`px-4 py-2.5 text-sm font-medium transition-all border-b-2 -mb-px ${
                activeTab === tab.key
                  ? 'border-gray-900 text-gray-900'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              {tab.label}
              {tab.count != null && tab.count > 0 && (
                <span className={`ml-1.5 text-xs px-1.5 py-0.5 rounded-full ${activeTab === tab.key ? 'bg-gray-900 text-white' : 'bg-gray-100 text-gray-500'}`}>
                  {tab.count}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* ─── OVERVIEW TAB ─────────────────────────────────────────────────── */}
        {activeTab === 'overview' && (
          <div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
              <StatCard label="Molecules" value={project.molecule_count} color="emerald" />
              <StatCard label="Notebook entries" value={project.entry_count} color="blue" />
              <StatCard label="Patients" value={project.patient_count} color="purple" />
              <StatCard label="References" value={project.references.length} color="amber" />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <button
                onClick={() => { setActiveTab('notebook'); setShowNoteForm(true); }}
                className="bg-white border border-gray-200 rounded-xl p-4 hover:border-gray-300 hover:shadow-sm transition-all text-left group"
              >
                <p className="text-sm font-medium text-gray-700 group-hover:text-gray-900">Add note</p>
                <p className="text-xs text-gray-400 mt-0.5">Log a finding or decision</p>
              </button>
              <button
                onClick={() => setActiveTab('molecules')}
                className="bg-white border border-gray-200 rounded-xl p-4 hover:border-gray-300 hover:shadow-sm transition-all text-left group"
              >
                <p className="text-sm font-medium text-gray-700 group-hover:text-gray-900">View molecules</p>
                <p className="text-xs text-gray-400 mt-0.5">Browse the molecule library</p>
              </button>
              <button
                onClick={() => { setActiveTab('patients'); openPatientForm(); }}
                className="bg-white border border-gray-200 rounded-xl p-4 hover:border-gray-300 hover:shadow-sm transition-all text-left group"
              >
                <p className="text-sm font-medium text-gray-700 group-hover:text-gray-900">Link patient</p>
                <p className="text-xs text-gray-400 mt-0.5">Associate a patient with this project</p>
              </button>
            </div>

            {project.molecule_count >= 2 && (
              <div className="mt-6">
                <SimilarityMatrix projectId={id!} />
              </div>
            )}
          </div>
        )}

        {/* ─── MOLECULES TAB ────────────────────────────────────────────────── */}
        {activeTab === 'molecules' && (
          <div>
            <div className="mb-4">
              <MoleculePipeline />
            </div>
            {project.molecules.length === 0 ? (
              <div className="bg-white border border-gray-200 rounded-xl p-12 text-center">
                <p className="text-sm text-gray-500">No molecules saved to this project yet</p>
                <p className="text-xs text-gray-400 mt-1">Molecules will appear here when saved from pipeline analyses</p>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {project.molecules.map((mol) => (
                  <MoleculeCard key={mol.id} mol={mol} projectId={id!} onUpdate={handleMolUpdate} />
                ))}
              </div>
            )}
          </div>
        )}

        {/* ─── NOTEBOOK TAB ─────────────────────────────────────────────────── */}
        {activeTab === 'notebook' && (
          <div>
            <div className="flex items-center justify-between mb-4">
              <p className="text-sm text-gray-500">{project.entries.length} entries</p>
              <button
                onClick={() => setShowNoteForm((v) => !v)}
                className="flex items-center gap-1.5 px-3 py-2 bg-gray-900 text-white text-sm rounded-lg hover:bg-gray-700 transition-colors"
              >
                <PlusIcon />
                Add Entry
              </button>
            </div>

            {showNoteForm && (
              <div className="bg-white border border-gray-200 rounded-xl p-5 mb-4">
                <h4 className="text-sm font-semibold text-gray-800 mb-4">New notebook entry</h4>
                <div className="space-y-3">
                  <input
                    value={noteTitle}
                    onChange={(e) => setNoteTitle(e.target.value)}
                    placeholder="Entry title"
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200 focus:border-blue-400"
                  />
                  <textarea
                    value={noteContent}
                    onChange={(e) => setNoteContent(e.target.value)}
                    placeholder="Content (markdown supported)"
                    rows={4}
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200 focus:border-blue-400 resize-none"
                  />
                  <div className="flex items-center gap-3">
                    <select
                      value={noteType}
                      onChange={(e) => setNoteType(e.target.value as typeof noteType)}
                      className="text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200 bg-white"
                    >
                      <option value="note">Note</option>
                      <option value="decision">Decision</option>
                      <option value="result">Result</option>
                      <option value="milestone">Milestone</option>
                    </select>
                    <div className="flex-1" />
                    <button
                      onClick={() => setShowNoteForm(false)}
                      className="px-3 py-2 text-sm text-gray-500 hover:text-gray-700 transition-colors"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={handleAddNote}
                      disabled={!noteTitle.trim() || savingNote}
                      className="px-4 py-2 bg-gray-900 text-white text-sm rounded-lg hover:bg-gray-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {savingNote ? 'Saving...' : 'Save entry'}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {project.entries.length === 0 ? (
              <div className="bg-white border border-gray-200 rounded-xl p-12 text-center">
                <p className="text-sm text-gray-500">No notebook entries yet</p>
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                {project.entries.map((entry) => (
                  <NotebookEntryCard key={entry.id} entry={entry} />
                ))}
              </div>
            )}
          </div>
        )}

        {/* ─── PATIENTS TAB ─────────────────────────────────────────────────── */}
        {activeTab === 'patients' && (
          <div>
            <div className="flex items-center justify-between mb-4">
              <p className="text-sm text-gray-500">{project.patients.length} patients linked</p>
              <button
                onClick={openPatientForm}
                className="flex items-center gap-1.5 px-3 py-2 bg-gray-900 text-white text-sm rounded-lg hover:bg-gray-700 transition-colors"
              >
                <PlusIcon />
                Link Patient
              </button>
            </div>

            {showPatientForm && (
              <div className="bg-white border border-gray-200 rounded-xl p-5 mb-4">
                <h4 className="text-sm font-semibold text-gray-800 mb-3">Link a patient</h4>
                <div className="flex items-center gap-3">
                  <select
                    value={selectedPatientId}
                    onChange={(e) => setSelectedPatientId(e.target.value)}
                    className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200 bg-white"
                  >
                    <option value="">Select patient...</option>
                    {allPatients.map((p) => (
                      <option key={p.id} value={String(p.id)}>{p.name}</option>
                    ))}
                  </select>
                  <button
                    onClick={() => setShowPatientForm(false)}
                    className="px-3 py-2 text-sm text-gray-500 hover:text-gray-700"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleLinkPatient}
                    disabled={!selectedPatientId || savingPatient}
                    className="px-4 py-2 bg-gray-900 text-white text-sm rounded-lg hover:bg-gray-700 transition-colors disabled:opacity-50"
                  >
                    {savingPatient ? 'Linking...' : 'Link'}
                  </button>
                </div>
              </div>
            )}

            {project.patients.length === 0 ? (
              <div className="bg-white border border-gray-200 rounded-xl p-12 text-center">
                <p className="text-sm text-gray-500">No patients linked to this project</p>
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                {project.patients.map((patient: ProjectPatient) => (
                  <div
                    key={patient.id}
                    onClick={() => navigate(`/patients/${patient.id}`)}
                    className="bg-white border border-gray-200 rounded-xl p-4 hover:border-gray-300 hover:shadow-sm transition-all cursor-pointer group"
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="font-medium text-sm text-gray-900 group-hover:text-blue-600 transition-colors">{patient.name}</p>
                        {patient.mrn && <p className="text-xs text-gray-400 font-mono mt-0.5">MRN: {patient.mrn}</p>}
                        {(patient.variant || patient.medication) && (
                          <p className="text-xs text-gray-500 mt-1">
                            {patient.variant}{patient.medication ? ` · ${patient.medication}` : ''}
                          </p>
                        )}
                      </div>
                      {patient.project_count != null && (
                        <span className="text-xs text-gray-400">{patient.project_count} projects</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ─── REFERENCES TAB ───────────────────────────────────────────────── */}
        {activeTab === 'references' && (
          <div>
            <div className="flex items-center justify-between mb-4">
              <p className="text-sm text-gray-500">{project.references.length} references</p>
              <button
                onClick={() => setShowRefForm((v) => !v)}
                className="flex items-center gap-1.5 px-3 py-2 bg-gray-900 text-white text-sm rounded-lg hover:bg-gray-700 transition-colors"
              >
                <PlusIcon />
                Add Reference
              </button>
            </div>

            {showRefForm && (
              <div className="bg-white border border-gray-200 rounded-xl p-5 mb-4">
                <h4 className="text-sm font-semibold text-gray-800 mb-4">Add reference</h4>
                <div className="space-y-3">
                  <select
                    value={refType}
                    onChange={(e) => setRefType(e.target.value as typeof refType)}
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200 bg-white"
                  >
                    <option value="pubmed">PubMed</option>
                    <option value="clinicaltrial">Clinical Trial</option>
                    <option value="url">URL</option>
                  </select>
                  {refType !== 'url' && (
                    <input
                      value={refId}
                      onChange={(e) => setRefId(e.target.value)}
                      placeholder={refType === 'pubmed' ? 'PMID (auto-fetches title)' : 'NCT ID'}
                      className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200"
                    />
                  )}
                  {refType === 'url' && (
                    <input
                      value={refUrl}
                      onChange={(e) => setRefUrl(e.target.value)}
                      placeholder="https://..."
                      className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200"
                    />
                  )}
                  <input
                    value={refTitle}
                    onChange={(e) => setRefTitle(e.target.value)}
                    placeholder="Title (optional for PubMed — will auto-fetch)"
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200"
                  />
                  <input
                    value={refNotes}
                    onChange={(e) => setRefNotes(e.target.value)}
                    placeholder="Notes (optional)"
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-200"
                  />
                  <div className="flex items-center justify-end gap-2">
                    <button onClick={() => setShowRefForm(false)} className="px-3 py-2 text-sm text-gray-500 hover:text-gray-700">
                      Cancel
                    </button>
                    <button
                      onClick={handleAddRef}
                      disabled={savingRef || (refType !== 'url' && !refId.trim()) || (refType === 'url' && !refUrl.trim())}
                      className="px-4 py-2 bg-gray-900 text-white text-sm rounded-lg hover:bg-gray-700 transition-colors disabled:opacity-50"
                    >
                      {savingRef ? 'Saving...' : 'Add reference'}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {project.references.length === 0 ? (
              <div className="bg-white border border-gray-200 rounded-xl p-12 text-center">
                <p className="text-sm text-gray-500">No references linked yet</p>
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                {project.references.map((ref) => (
                  <ReferenceCard key={ref.id} ref={ref} />
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
