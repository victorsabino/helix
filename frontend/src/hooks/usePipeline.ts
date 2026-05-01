import { useState, useCallback, useEffect } from 'react';
import { startPipeline, getMolecules, getVariants } from '../api/client';
import { useSSE } from './useSSE';
import type { Molecule, VariantAnalysis } from '../types';

export function usePipeline() {
  const [jobId, setJobId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [molecules, setMolecules] = useState<Molecule[]>([]);
  const [variantData, setVariantData] = useState<VariantAnalysis | null>(null);
  const { events, latestEvent, isComplete } = useSSE(jobId);

  const start = useCallback(async (gene: string, variant: string) => {
    setLoading(true);
    setError(null);
    setMolecules([]);
    setVariantData(null);
    try {
      const { job_id } = await startPipeline(gene, variant);
      setJobId(job_id);
    } catch (e: any) {
      setError(e.message);
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isComplete || !jobId) return;

    getMolecules(jobId)
      .then((data) => {
        setMolecules(data.molecules || []);
        setLoading(false);
      })
      .catch(() => setLoading(false));

    getVariants(jobId)
      .then((data) => setVariantData(data))
      .catch(() => {});
  }, [isComplete, jobId]);

  return { start, jobId, loading, error, events, latestEvent, isComplete, molecules, variantData };
}
