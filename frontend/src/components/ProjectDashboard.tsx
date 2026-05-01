import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useRuns } from '../hooks/useRuns';
import type { StoredRun } from '../types';

function StatusBadge({ status }: { status: StoredRun['status'] }) {
  const styles = {
    running: 'bg-blue-900/40 text-blue-300 border-blue-800',
    completed: 'bg-emerald-900/40 text-emerald-300 border-emerald-800',
    failed: 'bg-red-900/40 text-red-300 border-red-800',
  };
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full border font-mono ${styles[status]}`}>
      {status}
    </span>
  );
}

export function ProjectDashboard() {
  const { runs, updateRun } = useRuns();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [noteText, setNoteText] = useState('');
  const [tagInput, setTagInput] = useState('');

  const startEdit = (run: StoredRun) => {
    setEditingId(run.id);
    setNoteText(run.notes ?? '');
    setTagInput((run.tags ?? []).join(', '));
  };

  const saveEdit = (id: string) => {
    const tags = tagInput.split(',').map((t) => t.trim()).filter(Boolean);
    updateRun(id, { notes: noteText, tags });
    setEditingId(null);
  };

  if (runs.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] text-center">
        <p className="text-gray-500 mb-4">No projects yet.</p>
        <Link
          to="/pipeline/new"
          className="bg-purple-700 hover:bg-purple-600 text-white font-medium px-4 py-2 rounded-lg transition text-sm"
        >
          Start your first analysis
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold text-white">Projects</h1>
        <Link
          to="/pipeline/new"
          className="bg-purple-700 hover:bg-purple-600 text-white font-medium px-4 py-2 rounded-lg transition text-sm"
        >
          + New Project
        </Link>
      </div>

      <div className="flex flex-col gap-3">
        {runs.map((run) => (
          <div key={run.id} className="bg-gray-900 border border-gray-800 rounded-xl p-5">
            <div className="flex items-start justify-between gap-4 flex-wrap">
              <div>
                <div className="flex items-center gap-3 mb-1">
                  <Link
                    to={`/pipeline/${run.id}`}
                    className="font-bold text-white hover:text-purple-300 transition"
                  >
                    {run.gene} {run.variant}
                  </Link>
                  <StatusBadge status={run.status} />
                </div>
                <p className="text-xs text-gray-600 font-mono">
                  {new Date(run.createdAt).toLocaleString()} &middot; job: {run.jobId.slice(0, 8)}…
                </p>
                {run.tags && run.tags.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-2">
                    {run.tags.map((tag) => (
                      <span key={tag} className="text-xs bg-purple-900/30 text-purple-400 border border-purple-900 px-2 py-0.5 rounded-full">
                        {tag}
                      </span>
                    ))}
                  </div>
                )}
                {run.molecules && (
                  <p className="text-xs text-gray-500 mt-1">
                    {run.molecules.length} candidate{run.molecules.length !== 1 ? 's' : ''} found
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <Link
                  to={`/pipeline/${run.id}`}
                  className="text-xs px-3 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-300 border border-gray-700 transition"
                >
                  View Results
                </Link>
                <button
                  onClick={() => (editingId === run.id ? setEditingId(null) : startEdit(run))}
                  className="text-xs px-3 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-300 border border-gray-700 transition"
                >
                  {editingId === run.id ? 'Cancel' : 'Edit'}
                </button>
              </div>
            </div>

            {editingId === run.id && (
              <div className="mt-4 flex flex-col gap-3 border-t border-gray-800 pt-4">
                <div>
                  <label className="text-xs font-mono text-gray-500 uppercase mb-1 block">Notes</label>
                  <textarea
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                    rows={3}
                    className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm resize-none focus:outline-none focus:border-purple-500"
                    placeholder="Add notes about this project…"
                  />
                </div>
                <div>
                  <label className="text-xs font-mono text-gray-500 uppercase mb-1 block">Tags (comma-separated)</label>
                  <input
                    value={tagInput}
                    onChange={(e) => setTagInput(e.target.value)}
                    className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-purple-500"
                    placeholder="cancer, collagen, priority"
                  />
                </div>
                <div className="flex justify-end">
                  <button
                    onClick={() => saveEdit(run.id)}
                    className="bg-purple-700 hover:bg-purple-600 text-white text-sm font-medium px-4 py-1.5 rounded-lg transition"
                  >
                    Save
                  </button>
                </div>
              </div>
            )}

            {run.notes && editingId !== run.id && (
              <p className="text-sm text-gray-400 mt-3 border-t border-gray-800 pt-3">{run.notes}</p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
