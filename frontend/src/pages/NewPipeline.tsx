import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { VariantInput } from '../components/VariantInput';
import { startPipeline } from '../api/client';
import { useRuns } from '../hooks/useRuns';
import type { Role } from '../types';

interface Props {
  role: Role;
}

const HEADINGS: Record<Role, { title: string; sub: string }> = {
  clinician: {
    title: 'Start New Analysis',
    sub: 'Enter the gene and mutation you want to analyze. We\'ll handle the science and give you a clear report.',
  },
  researcher: {
    title: 'New Pipeline Run',
    sub: 'Launch a full multi-layer drug discovery pipeline on a gene variant.',
  },
  biotech: {
    title: 'New Project',
    sub: 'Start a new drug discovery project. Results will appear in your project dashboard.',
  },
};

export function NewPipeline({ role }: Props) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();
  const { addRun } = useRuns();
  const heading = HEADINGS[role];

  const handleSubmit = async (gene: string, variant: string) => {
    setLoading(true);
    setError(null);
    try {
      const { job_id } = await startPipeline(gene, variant);
      const runId = addRun(job_id, gene, variant);
      navigate(`/pipeline/${runId}`);
    } catch (e: any) {
      setError(e.message);
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col items-center justify-center min-h-[60vh] px-4">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <h1 className="text-2xl font-bold text-white mb-2">{heading.title}</h1>
          <p className="text-gray-400 text-sm">{heading.sub}</p>
        </div>
        <VariantInput onSubmit={handleSubmit} loading={loading} />
        {error && (
          <div className="mt-4 bg-red-950/50 border border-red-800 rounded-xl px-4 py-3 text-red-400 font-mono text-sm">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
