import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { openPatientReportWindow } from '../components/PatientReport';
import {
  getPatient,
  addVariant,
  confirmVariant,
  addMedication,
  uploadDocument,
  parseDocument,
  checkInteractions,
  startPipeline,
  addCondition,
  confirmCondition,
  deleteCondition,
} from '../api/client';
import type { PatientProfile, Variant, Medication, Document, Condition } from '../api/client';
import { resolveAlert } from '../api/patients';
import { Tabs } from '../components/ui/Tabs';
import { MetricCard } from '../components/ui/MetricCard';
import { Badge } from '../components/ui/Badge';
import { AlertCard } from '../components/patients/AlertCard';
import { DocumentUpload } from '../components/patients/DocumentUpload';

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'conditions', label: 'Conditions' },
  { id: 'genetics', label: 'Genetics' },
  { id: 'medications', label: 'Medications' },
  { id: 'documents', label: 'Documents' },
];

function BackIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 19.5L8.25 12l7.5-7.5" />
    </svg>
  );
}

function SpinnerIcon() {
  return <div className="w-5 h-5 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />;
}

// ─── Overview Tab ─────────────────────────────────────────────────────────────

function OverviewTab({
  profile,
  onCheckInteractions,
  onResolveAlert,
  onRunDiscovery,
  checkingInteractions,
  navigateToTab,
}: {
  profile: PatientProfile;
  onCheckInteractions: () => void;
  onResolveAlert: (alertId: number) => void;
  onRunDiscovery: (gene: string, variant: string) => void;
  checkingInteractions: boolean;
  navigateToTab: (id: string) => void;
}) {
  const unresolved = profile.alerts.filter((a) => !a.resolved);
  return (
    <div className="space-y-6 p-6">
      {/* Metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <MetricCard value={profile.variants.length} label="Variants" />
        <MetricCard value={profile.medications.length} label="Medications" />
        <MetricCard
          value={unresolved.length}
          label="Active Alerts"
          accent={unresolved.length > 0}
        />
        <MetricCard value={profile.documents?.length ?? 0} label="Documents" />
      </div>

      {/* Quick actions */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={onCheckInteractions}
          disabled={checkingInteractions}
          className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-amber-900/40 hover:bg-amber-900/60 border border-amber-800/50 text-amber-300 rounded-lg transition-colors disabled:opacity-50"
        >
          {checkingInteractions ? <SpinnerIcon /> : (
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
            </svg>
          )}
          Check Drug Interactions
        </button>
        <button
          onClick={() => navigateToTab('genetics')}
          className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 rounded-lg transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          Add Variant
        </button>
        <button
          onClick={() => navigateToTab('medications')}
          className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 rounded-lg transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          Add Medication
        </button>
        <button
          onClick={() => navigateToTab('documents')}
          className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 rounded-lg transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
          </svg>
          Upload Document
        </button>
      </div>

      {/* Alerts */}
      {unresolved.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-medium text-gray-400">Active Alerts</h3>
          {unresolved.map((alert) => (
            <AlertCard key={alert.id} alert={alert} onResolve={onResolveAlert} />
          ))}
        </div>
      )}

      {unresolved.length === 0 && (
        <div className="flex items-center gap-3 bg-emerald-50 border border-emerald-200 rounded-xl p-4">
          <svg className="w-5 h-5 text-emerald-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <p className="text-sm text-emerald-300">No active drug interaction alerts</p>
        </div>
      )}

      {/* Drug Discovery for pathogenic variants */}
      {(() => {
        const discoverable = profile.variants.filter(
          (v) => v.confirmed && v.variant && (v.variant.startsWith('p.') || v.variant.startsWith('c.'))
        );
        if (discoverable.length === 0) return null;
        return (
          <div className="space-y-3">
            <h3 className="text-sm font-medium text-gray-400">Drug Discovery</h3>
            <div className="bg-purple-50 border border-purple-200 rounded-xl p-4 space-y-3">
              <p className="text-sm text-gray-700">
                This patient has <span className="text-purple-300 font-medium">{discoverable.length} structural variant{discoverable.length > 1 ? 's' : ''}</span> that
                may benefit from computational drug discovery.
              </p>
              <div className="flex flex-wrap gap-2">
                {discoverable.map((v) => (
                  <button
                    key={v.id}
                    onClick={() => onRunDiscovery(v.gene, v.variant)}
                    className="flex items-center gap-2 px-3 py-2 text-sm bg-purple-900/40 hover:bg-purple-900/60 border border-purple-800/50 text-purple-200 rounded-lg transition-colors"
                  >
                    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M9.75 3.104v5.714a2.25 2.25 0 01-.659 1.591L5 14.5M9.75 3.104c-.251.023-.501.05-.75.082m.75-.082a24.301 24.301 0 014.5 0m0 0v5.714c0 .597.237 1.17.659 1.591L19.8 15.3M14.25 3.104c.251.023.501.05.75.082M19.8 15.3l-1.57.393A9.065 9.065 0 0112 15a9.065 9.065 0 00-6.23.693L5 14.5m14.8.8l1.402 1.402c1.232 1.232.65 3.318-1.067 3.611A48.309 48.309 0 0112 21c-2.773 0-5.491-.235-8.135-.687-1.718-.293-2.3-2.379-1.067-3.61L5 14.5" />
                    </svg>
                    <span className="font-mono">{v.gene} {v.variant}</span>
                    <span className="text-xs text-purple-400">Generate candidates →</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        );
      })()}
    </div>
  );
}

// ─── Genetics Tab ─────────────────────────────────────────────────────────────

function GeneticsTab({
  variants,
  onAdd,
  onConfirm,
  onRunDiscovery,
}: {
  variants: Variant[];
  onAdd: (data: { gene: string; variant: string; phenotype?: string }) => Promise<void>;
  onConfirm: (variantId: number) => Promise<void>;
  onRunDiscovery: (gene: string, variant: string) => void;
}) {
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ gene: '', variant: '', phenotype: '' });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.gene || !form.variant) return;
    setSaving(true);
    setError(null);
    try {
      await onAdd({ gene: form.gene, variant: form.variant, phenotype: form.phenotype || undefined });
      setForm({ gene: '', variant: '', phenotype: '' });
      setShowForm(false);
    } catch (err) {
      setError(String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-gray-400">{variants.length} variant{variants.length !== 1 ? 's' : ''}</h3>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 rounded-lg transition-colors"
        >
          <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          Add Variant
        </button>
      </div>

      {showForm && (
        <form onSubmit={handleSubmit} className="bg-white border border-gray-200 rounded-xl p-4 space-y-3">
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs text-gray-500 mb-1">Gene *</label>
              <input
                type="text"
                value={form.gene}
                onChange={(e) => setForm((f) => ({ ...f, gene: e.target.value }))}
                placeholder="CYP2D6"
                required
                className="w-full bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500 font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Variant *</label>
              <input
                type="text"
                value={form.variant}
                onChange={(e) => setForm((f) => ({ ...f, variant: e.target.value }))}
                placeholder="*2/*4"
                required
                className="w-full bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500 font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Phenotype</label>
              <input
                type="text"
                value={form.phenotype}
                onChange={(e) => setForm((f) => ({ ...f, phenotype: e.target.value }))}
                placeholder="Poor Metabolizer"
                className="w-full bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500"
              />
            </div>
          </div>
          {error && <p className="text-xs text-red-400">{error}</p>}
          <div className="flex gap-2 justify-end">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="px-3 py-1.5 text-xs text-gray-400 hover:text-gray-700 rounded-lg hover:bg-gray-100 transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving || !form.gene || !form.variant}
              className="px-4 py-1.5 text-xs font-medium bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 text-white rounded-lg transition-colors"
            >
              {saving ? 'Saving...' : 'Add Variant'}
            </button>
          </div>
        </form>
      )}

      {variants.length === 0 ? (
        <div className="text-center py-12 text-sm text-gray-600">No variants recorded yet.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Gene</th>
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Variant</th>
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Phenotype</th>
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Source</th>
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Status</th>
                <th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody>
              {variants.map((v) => (
                <tr key={v.id} className="border-b border-gray-100 hover:bg-gray-50 transition-colors">
                  <td className="px-4 py-3 font-mono font-semibold text-gray-900">{v.gene}</td>
                  <td className="px-4 py-3 font-mono text-gray-700">{v.variant}</td>
                  <td className="px-4 py-3 text-gray-400">{v.phenotype ?? '—'}</td>
                  <td className="px-4 py-3 text-gray-500 text-xs">{v.source ?? '—'}</td>
                  <td className="px-4 py-3">
                    {v.confirmed ? (
                      <span className="text-xs font-medium text-emerald-400">Confirmed</span>
                    ) : (
                      <span className="text-xs font-medium text-amber-400">Pending</span>
                    )}
                  </td>
                  <td className="px-4 py-3 flex gap-2">
                    {!v.confirmed && (
                      <button
                        onClick={() => onConfirm(v.id)}
                        className="text-xs text-emerald-500 hover:text-emerald-300 transition-colors"
                      >
                        Confirm
                      </button>
                    )}
                    {v.confirmed && v.variant && (v.variant.startsWith('p.') || v.variant.startsWith('c.')) && (
                      <button
                        onClick={() => onRunDiscovery(v.gene, v.variant)}
                        className="text-xs px-2 py-0.5 bg-purple-900/40 hover:bg-purple-900/60 border border-purple-800/50 text-purple-300 rounded transition-colors"
                      >
                        Run Discovery
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ─── Conditions Tab ──────────────────────────────────────────────────────────

function ConditionsTab({
  conditions,
  onAdd,
  onConfirm,
  onDelete,
}: {
  conditions: Condition[];
  onAdd: (data: { name: string; notes?: string }) => Promise<void>;
  onConfirm: (id: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}) {
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState('');
  const [notes, setNotes] = useState('');
  const [adding, setAdding] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setAdding(true);
    try {
      await onAdd({ name: name.trim(), notes: notes.trim() || undefined });
      setName('');
      setNotes('');
      setShowAdd(false);
    } finally {
      setAdding(false);
    }
  }

  const pending = conditions.filter((c) => !c.confirmed);
  const confirmed = conditions.filter((c) => c.confirmed);

  return (
    <div className="px-6 py-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-base font-semibold text-gray-900">Conditions & Diagnoses</h2>
          <p className="text-xs text-gray-500 mt-0.5">Diseases, syndromes, and chronic conditions on the patient's record</p>
        </div>
        <button
          onClick={() => setShowAdd(!showAdd)}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          Add Condition
        </button>
      </div>

      {/* Add form */}
      {showAdd && (
        <form onSubmit={handleSubmit} className="border border-gray-200 rounded-xl p-4 mb-6 bg-white">
          <div className="space-y-3">
            <div>
              <label className="text-xs font-medium text-gray-600 block mb-1">Condition name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Ehlers-Danlos syndrome, Marfan syndrome, Long QT"
                className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:border-emerald-500"
                autoFocus
              />
            </div>
            <div>
              <label className="text-xs font-medium text-gray-600 block mb-1">Notes (optional)</label>
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Diagnosed when, severity, etc."
                rows={2}
                className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:border-emerald-500 resize-none"
              />
            </div>
            <div className="flex gap-2 justify-end">
              <button
                type="button"
                onClick={() => { setShowAdd(false); setName(''); setNotes(''); }}
                className="px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!name.trim() || adding}
                className="px-4 py-1.5 text-sm bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white rounded-lg"
              >
                {adding ? 'Adding...' : 'Add'}
              </button>
            </div>
          </div>
        </form>
      )}

      {/* Pending (chat-detected, awaiting confirmation) */}
      {pending.length > 0 && (
        <div className="mb-6">
          <h3 className="text-xs font-medium text-amber-700 uppercase tracking-wider mb-2">
            Pending confirmation ({pending.length})
          </h3>
          <div className="space-y-2">
            {pending.map((c) => (
              <div key={c.id} className="border border-amber-200 bg-amber-50 rounded-xl p-4 flex items-center gap-3">
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-900">{c.name}</p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    Detected from {c.source === 'chat' ? 'chat conversation' : c.source} · {new Date(c.created_at).toLocaleDateString()}
                  </p>
                  {c.notes && <p className="text-xs text-gray-600 mt-1">{c.notes}</p>}
                </div>
                <button
                  onClick={() => onConfirm(c.id)}
                  className="px-3 py-1.5 text-xs bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-medium"
                >
                  Confirm
                </button>
                <button
                  onClick={() => onDelete(c.id)}
                  className="p-1.5 text-gray-400 hover:text-red-500"
                  title="Reject"
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Confirmed */}
      {confirmed.length > 0 && (
        <div>
          <h3 className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">
            Confirmed conditions ({confirmed.length})
          </h3>
          <div className="space-y-2">
            {confirmed.map((c) => (
              <div key={c.id} className="border border-gray-200 bg-white rounded-xl p-4 flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-emerald-500 shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-900">{c.name}</p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    Added {c.source === 'chat' ? 'via chat' : 'manually'} · {new Date(c.created_at).toLocaleDateString()}
                  </p>
                  {c.notes && <p className="text-xs text-gray-600 mt-1">{c.notes}</p>}
                </div>
                <button
                  onClick={() => onDelete(c.id)}
                  className="p-1.5 text-gray-400 hover:text-red-500 opacity-0 group-hover:opacity-100"
                  title="Delete"
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {conditions.length === 0 && !showAdd && (
        <div className="border border-dashed border-gray-300 rounded-xl p-12 text-center">
          <p className="text-sm text-gray-500">No conditions recorded yet.</p>
          <p className="text-xs text-gray-400 mt-1">Add manually, or mention in chat ("I have Ehlers-Danlos") and they'll be auto-saved here.</p>
        </div>
      )}
    </div>
  );
}


// ─── Medications Tab ──────────────────────────────────────────────────────────

function MedicationsTab({
  medications,
  variants,
  onAdd,
}: {
  medications: Medication[];
  variants: Variant[];
  onAdd: (data: { drug_name: string; dose?: string; frequency?: string }) => Promise<void>;
}) {
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ drug_name: '', dose: '', frequency: '' });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Build a set of genes that interact with known drugs (simplified: just check if variant exists)
  const confirmedGenes = new Set(variants.filter((v) => v.confirmed).map((v) => v.gene));

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.drug_name) return;
    setSaving(true);
    setError(null);
    try {
      await onAdd({ drug_name: form.drug_name, dose: form.dose || undefined, frequency: form.frequency || undefined });
      setForm({ drug_name: '', dose: '', frequency: '' });
      setShowForm(false);
    } catch (err) {
      setError(String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-gray-400">{medications.length} medication{medications.length !== 1 ? 's' : ''}</h3>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 rounded-lg transition-colors"
        >
          <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          Add Medication
        </button>
      </div>

      {showForm && (
        <form onSubmit={handleSubmit} className="bg-white border border-gray-200 rounded-xl p-4 space-y-3">
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs text-gray-500 mb-1">Drug Name *</label>
              <input
                type="text"
                value={form.drug_name}
                onChange={(e) => setForm((f) => ({ ...f, drug_name: e.target.value }))}
                placeholder="Codeine"
                required
                className="w-full bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500"
              />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Dose</label>
              <input
                type="text"
                value={form.dose}
                onChange={(e) => setForm((f) => ({ ...f, dose: e.target.value }))}
                placeholder="30mg"
                className="w-full bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500"
              />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Frequency</label>
              <input
                type="text"
                value={form.frequency}
                onChange={(e) => setForm((f) => ({ ...f, frequency: e.target.value }))}
                placeholder="Once daily"
                className="w-full bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500"
              />
            </div>
          </div>
          {error && <p className="text-xs text-red-400">{error}</p>}
          <div className="flex gap-2 justify-end">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="px-3 py-1.5 text-xs text-gray-400 hover:text-gray-700 rounded-lg hover:bg-gray-100 transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving || !form.drug_name}
              className="px-4 py-1.5 text-xs font-medium bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 text-white rounded-lg transition-colors"
            >
              {saving ? 'Saving...' : 'Add Medication'}
            </button>
          </div>
        </form>
      )}

      {medications.length === 0 ? (
        <div className="text-center py-12 text-sm text-gray-600">No medications recorded yet.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Drug</th>
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Dose</th>
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Frequency</th>
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">PGx Status</th>
                <th className="text-left text-xs text-gray-600 font-medium px-4 py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {medications.map((med) => {
                const hasPgx = confirmedGenes.size > 0;
                return (
                  <tr key={med.id} className="border-b border-gray-100 hover:bg-gray-50 transition-colors">
                    <td className="px-4 py-3 font-medium text-gray-900">{med.drug_name}</td>
                    <td className="px-4 py-3 text-gray-400 font-mono text-xs">{med.dose ?? '—'}</td>
                    <td className="px-4 py-3 text-gray-400 text-xs">{med.frequency ?? '—'}</td>
                    <td className="px-4 py-3">
                      {hasPgx ? (
                        <Badge variant="caution" size="xs">PGx Variants Present</Badge>
                      ) : (
                        <Badge variant="neutral" size="xs">No PGx Data</Badge>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`text-xs font-medium ${
                        med.status === 'active' ? 'text-emerald-400' :
                        med.status === 'discontinued' ? 'text-gray-600' : 'text-gray-400'
                      }`}>
                        {med.status ?? 'active'}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ─── Documents Tab ────────────────────────────────────────────────────────────

function DocumentsTab({
  patientId,
  documents,
  onUpload,
  onParse,
  onConfirmVariant,
  onAddVariant,
}: {
  patientId: string;
  documents: Document[];
  onUpload: (file: File) => Promise<{ id: number; filename: string; original_name: string }>;
  onParse: (docId: string) => Promise<{ proposed_variants: Variant[] }>;
  onConfirmVariant: (variantId: string) => Promise<void>;
  onAddVariant: (data: { gene: string; variant: string; phenotype?: string }) => Promise<void>;
}) {
  return (
    <div className="p-6 space-y-6">
      <div>
        <h3 className="text-sm font-medium text-gray-400 mb-4">Upload Document</h3>
        <DocumentUpload
          patientId={patientId}
          onUpload={onUpload}
          onParse={onParse}
          onConfirmVariant={onConfirmVariant}
          onAddVariant={onAddVariant}
        />
      </div>

      {documents.length > 0 && (
        <div>
          <h3 className="text-sm font-medium text-gray-400 mb-3">Uploaded Documents</h3>
          <div className="space-y-2">
            {documents.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center gap-3 bg-white border border-gray-200 rounded-xl px-4 py-3"
              >
                <svg className="w-4 h-4 text-gray-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
                </svg>
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-gray-900 truncate">{doc.original_name}</p>
                  {doc.doc_type && (
                    <p className="text-xs text-gray-500 capitalize">{doc.doc_type}</p>
                  )}
                </div>
                {doc.created_at && (
                  <span className="text-xs text-gray-600 shrink-0">
                    {new Date(doc.created_at).toLocaleDateString()}
                  </span>
                )}
                <a
                  href={`/api/patients/${patientId}/documents/${doc.id}/download`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="shrink-0 p-1.5 text-gray-400 hover:text-gray-600 transition-colors"
                  title="Download"
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5M16.5 12L12 16.5m0 0L7.5 12m4.5 4.5V3" />
                  </svg>
                </a>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ─── PatientPage ──────────────────────────────────────────────────────────────

export function PatientPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [profile, setProfile] = useState<PatientProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState('overview');
  const [checkingInteractions, setCheckingInteractions] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    try {
      const data = await getPatient(id);
      setProfile(data);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  async function handleCheckInteractions() {
    if (!id) return;
    setCheckingInteractions(true);
    try {
      await checkInteractions(id);
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setCheckingInteractions(false);
    }
  }

  async function handleResolveAlert(alertId: number) {
    if (!id) return;
    try {
      await resolveAlert(id, String(alertId));
      await load();
    } catch (e) {
      setError(String(e));
    }
  }

  async function handleAddVariant(data: { gene: string; variant: string; phenotype?: string }) {
    if (!id) return;
    await addVariant(id, data);
    await load();
  }

  async function handleConfirmVariant(variantId: number) {
    if (!id) return;
    await confirmVariant(id, variantId);
    await load();
  }

  function handleRunDiscovery(gene: string, variant: string) {
    startPipeline(gene, variant).then((res) => {
      navigate(`/analysis/${res.job_id}`);
    }).catch((err) => {
      console.error('Failed to start discovery:', err);
    });
  }

  async function handleAddMedication(data: { drug_name: string; dose?: string; frequency?: string }) {
    if (!id) return;
    await addMedication(id, data);
    await load();
  }

  async function handleAddCondition(data: { name: string; notes?: string }) {
    if (!id) return;
    await addCondition(id, data);
    await load();
  }

  async function handleConfirmCondition(conditionId: string) {
    if (!id) return;
    await confirmCondition(id, conditionId);
    await load();
  }

  async function handleDeleteCondition(conditionId: string) {
    if (!id) return;
    await deleteCondition(id, conditionId);
    await load();
  }

  async function handleUploadDocument(file: File) {
    if (!id) throw new Error('No patient ID');
    return uploadDocument(id, file);
  }

  async function handleParseDocument(docId: string) {
    if (!id) throw new Error('No patient ID');
    return parseDocument(id, Number(docId));
  }

  async function handleConfirmExtractedVariant(variantId: string) {
    if (!id) return;
    await confirmVariant(id, Number(variantId));
    await load();
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full text-gray-600 gap-3">
        <SpinnerIcon />
        <span className="text-sm">Loading patient...</span>
      </div>
    );
  }

  if (error || !profile) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-4">
        <p className="text-sm text-red-400">{error ?? 'Patient not found'}</p>
        <button
          onClick={() => navigate('/patients')}
          className="px-4 py-2 text-sm text-gray-400 hover:text-gray-700 rounded-lg hover:bg-gray-100 transition-colors"
        >
          Back to Patients
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full bg-white">
      {/* Header */}
      <div className="border-b border-gray-200 px-6 py-4">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate('/patients')}
              className="p-1 text-gray-400 hover:text-gray-600 transition-colors"
            >
              <BackIcon />
            </button>
            <div>
              <h1 className="text-lg font-semibold text-gray-900">{profile.name}</h1>
              <div className="flex items-center gap-3 mt-0.5">
                {profile.mrn && (
                  <span className="text-xs text-gray-500 font-mono">{profile.mrn}</span>
                )}
                {profile.dob && (
                  <span className="text-xs text-gray-600">DOB: {profile.dob}</span>
                )}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
          <button
            onClick={() => openPatientReportWindow(profile)}
            className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 rounded-lg transition-colors shrink-0"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5M16.5 12L12 16.5m0 0L7.5 12m4.5 4.5V3" />
            </svg>
            Export Summary
          </button>
          <button
            onClick={() => navigate(`/chat?patientId=${id}`)}
            className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 rounded-lg transition-colors shrink-0"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M8.625 9.75a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0H8.25m4.125 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0H12m4.125 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0h-.375m-13.5 3.01c0 1.6 1.123 2.994 2.707 3.227 1.087.16 2.185.283 3.293.369V21l4.184-4.183a1.14 1.14 0 01.778-.332 48.294 48.294 0 005.83-.498c1.585-.233 2.708-1.626 2.708-3.228V6.741c0-1.602-1.123-2.995-2.707-3.228A48.394 48.394 0 0012 3c-2.392 0-4.744.175-7.043.513C3.373 3.746 2.25 5.14 2.25 6.741v6.018z" />
            </svg>
            Chat about this patient
          </button>
          </div>
        </div>
        {error && <p className="mt-2 text-xs text-red-400">{error}</p>}
      </div>

      {/* Tabs */}
      <Tabs tabs={TABS} active={activeTab} onChange={setActiveTab} />

      {/* Tab content */}
      <div className="flex-1 overflow-y-auto">
        {activeTab === 'overview' && (
          <OverviewTab
            profile={profile}
            onCheckInteractions={handleCheckInteractions}
            onResolveAlert={handleResolveAlert}
            onRunDiscovery={handleRunDiscovery}
            checkingInteractions={checkingInteractions}
            navigateToTab={setActiveTab}
          />
        )}
        {activeTab === 'conditions' && (
          <ConditionsTab
            conditions={profile.conditions ?? []}
            onAdd={handleAddCondition}
            onConfirm={handleConfirmCondition}
            onDelete={handleDeleteCondition}
          />
        )}
        {activeTab === 'genetics' && (
          <GeneticsTab
            variants={profile.variants}
            onAdd={handleAddVariant}
            onConfirm={handleConfirmVariant}
            onRunDiscovery={handleRunDiscovery}
          />
        )}
        {activeTab === 'medications' && (
          <MedicationsTab
            medications={profile.medications}
            variants={profile.variants}
            onAdd={handleAddMedication}
          />
        )}
        {activeTab === 'documents' && (
          <DocumentsTab
            patientId={id!}
            documents={profile.documents ?? []}
            onUpload={handleUploadDocument}
            onParse={handleParseDocument}
            onConfirmVariant={handleConfirmExtractedVariant}
            onAddVariant={handleAddVariant}
          />
        )}
      </div>
    </div>
  );
}
