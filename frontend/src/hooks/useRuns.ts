import { useState, useCallback } from 'react';
import type { StoredRun, Molecule } from '../types';

const STORAGE_KEY = 'helix_runs';

function loadRuns(): StoredRun[] {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
  } catch {
    return [];
  }
}

function saveRuns(runs: StoredRun[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(runs));
}

export function useRuns() {
  const [runs, setRunsState] = useState<StoredRun[]>(loadRuns);

  const refresh = useCallback(() => {
    setRunsState(loadRuns());
  }, []);

  const addRun = useCallback((jobId: string, gene: string, variant: string): string => {
    const id = crypto.randomUUID();
    const run: StoredRun = {
      id,
      jobId,
      gene,
      variant,
      createdAt: new Date().toISOString(),
      status: 'running',
    };
    const updated = [run, ...loadRuns()];
    saveRuns(updated);
    setRunsState(updated);
    return id;
  }, []);

  const updateRun = useCallback((id: string, patch: Partial<StoredRun>) => {
    const current = loadRuns();
    const updated = current.map((r) => (r.id === id ? { ...r, ...patch } : r));
    saveRuns(updated);
    setRunsState(updated);
  }, []);

  const completeRun = useCallback((id: string, molecules: Molecule[]) => {
    updateRun(id, { status: 'completed', molecules });
  }, [updateRun]);

  const failRun = useCallback((id: string) => {
    updateRun(id, { status: 'failed' });
  }, [updateRun]);

  const getRun = useCallback((id: string) => {
    return loadRuns().find((r) => r.id === id) ?? null;
  }, []);

  return { runs, refresh, addRun, updateRun, completeRun, failRun, getRun };
}
