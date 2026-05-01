import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useSSE } from '../hooks/useSSE';
import { getMolecules, getVariants, getProteinPdbUrl } from '../api/client';
import { useRuns } from '../hooks/useRuns';
import { PipelineStatus } from '../components/PipelineStatus';
import { ProteinViewer } from '../components/ProteinViewer';
import { ClinicalReport } from '../components/ClinicalReport';
import { ResearcherView } from '../components/ResearcherView';
import type { Role, Molecule, VariantAnalysis } from '../types';

interface Props {
  role: Role;
}

export function PipelinePage({ role }: Props) {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { getRun, completeRun, failRun } = useRuns();

  const run = id ? getRun(id) : null;
  const jobId = run?.jobId ?? null;

  const { events, latestEvent, isComplete } = useSSE(jobId);
  const [molecules, setMolecules] = useState<Molecule[]>([]);
  const [variantData, setVariantData] = useState<VariantAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dataLoaded, setDataLoaded] = useState(false);

  const showProtein = (latestEvent?.layer ?? 0) >= 2;

  useEffect(() => {
    if (!isComplete || !jobId || !id) return;
    Promise.all([
      getMolecules(jobId).then((d) => d.molecules || []),
      getVariants(jobId).catch(() => null),
    ]).then(([mols, variant]) => {
      setMolecules(mols);
      setVariantData(variant);
      completeRun(id, mols);
      setDataLoaded(true);
    }).catch((e) => {
      setError(e.message);
      if (id) failRun(id);
    });
  }, [isComplete, jobId, id, completeRun, failRun]);

  if (!run) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <p className="text-gray-400 mb-4">Run not found.</p>
          <button onClick={() => navigate('/pipeline/new')} className="text-sm text-blue-400 hover:underline">
            Start a new analysis
          </button>
        </div>
      </div>
    );
  }

  // Show results when complete and data loaded
  if (isComplete && dataLoaded) {
    if (role === 'clinician') {
      return (
        <ClinicalReport
          molecules={molecules}
          variantData={variantData}
          jobId={jobId!}
          showProtein={showProtein}
        />
      );
    }
    return (
      <ResearcherView
        molecules={molecules}
        variantData={variantData}
        jobId={jobId!}
        showProtein={showProtein}
        role={role}
      />
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-bold text-white">
          {run.gene} <span className="text-gray-400 font-normal">{run.variant}</span>
        </h1>
        <p className="text-xs text-gray-600 font-mono mt-1">job: {jobId?.slice(0, 8)}…</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <PipelineStatus events={events} latestEvent={latestEvent} />
        <ProteinViewer pdbUrl={jobId ? getProteinPdbUrl(jobId) : null} show={showProtein} />
      </div>

      {error && (
        <div className="bg-red-950/50 border border-red-800 rounded-xl px-4 py-3 text-red-400 font-mono text-sm">
          Error: {error}
        </div>
      )}

      {!isComplete && !error && (
        <div className="flex items-center justify-center py-8">
          <div className="text-center">
            <div className="inline-block w-8 h-8 border-2 border-blue-500/30 border-t-blue-400 rounded-full animate-spin mb-3" />
            <p className="text-gray-500 font-mono text-sm">
              {latestEvent?.message ?? 'Initializing pipeline...'}
            </p>
          </div>
        </div>
      )}

      {isComplete && !dataLoaded && (
        <div className="flex items-center justify-center py-8">
          <div className="text-center">
            <div className="inline-block w-8 h-8 border-2 border-emerald-500/30 border-t-emerald-400 rounded-full animate-spin mb-3" />
            <p className="text-gray-500 font-mono text-sm">Loading results...</p>
          </div>
        </div>
      )}
    </div>
  );
}
