import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useRuns } from '../hooks/useRuns';
import { useSSE } from '../hooks/useSSE';
import { getMolecules, getVariants, getProteinPdbUrl } from '../api/client';
import { PipelineStatus } from '../components/PipelineStatus';
import { ProteinViewer } from '../components/ProteinViewer';
import { VariantSummary } from '../components/VariantSummary';
import { Tabs } from '../components/ui/Tabs';
import { Badge } from '../components/ui/Badge';
import { OverviewTab } from '../components/tabs/OverviewTab';
import { CandidatesTab } from '../components/tabs/CandidatesTab';
import { StructureTab } from '../components/tabs/StructureTab';
import { ReportTab } from '../components/tabs/ReportTab';
import { SARTab } from '../components/tabs/SARTab';
import { SynthesisTab } from '../components/tabs/SynthesisTab';
import { ChemSpaceTab } from '../components/tabs/ChemSpaceTab';
import { ParetoTab } from '../components/tabs/ParetoTab';
import type { Molecule, VariantAnalysis } from '../types';

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'candidates', label: 'Candidates' },
  { id: 'sar', label: 'SAR' },
  { id: 'chemspace', label: 'Chem Space' },
  { id: 'pareto', label: 'Pareto' },
  { id: 'structure', label: 'Structure' },
  { id: 'synthesis', label: 'Synthesis' },
  { id: 'report', label: 'Report' },
];

export function AnalysisPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { getRun, completeRun, failRun } = useRuns();

  const run = id ? getRun(id) : null;
  const jobId = run?.jobId ?? null;

  const { events, latestEvent, isComplete } = useSSE(run?.status === 'running' ? jobId : null);
  const [molecules, setMolecules] = useState<Molecule[]>(run?.molecules ?? []);
  const [variantData, setVariantData] = useState<VariantAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dataLoaded, setDataLoaded] = useState(run?.status === 'completed' && !!run.molecules?.length);
  const [activeTab, setActiveTab] = useState('overview');

  const showProtein = (latestEvent?.layer ?? 0) >= 2;

  // Load data when SSE signals completion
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

  // Load variant data for already-completed runs
  useEffect(() => {
    if (run?.status === 'completed' && jobId && !variantData) {
      getVariants(jobId).then(setVariantData).catch(() => {});
    }
  }, [run?.status, jobId]);

  if (!run) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <p className="text-gray-400 mb-4 text-sm">Run not found.</p>
          <button onClick={() => navigate('/new')} className="text-sm text-emerald-500 hover:underline">
            Start a new analysis →
          </button>
        </div>
      </div>
    );
  }

  // Running state
  if (run.status === 'running' && !dataLoaded) {
    return (
      <div className="flex flex-col gap-6">
        {/* Page title */}
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight text-gray-900">
              {run.gene} <span className="text-gray-500 font-normal">· {run.variant}</span>
            </h1>
            <Badge variant="neutral">Running</Badge>
          </div>
          <p className="text-xs text-gray-600 font-mono mt-1">job: {jobId?.slice(0, 8)}…</p>
        </div>

        {/* Progress + viewer */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <PipelineStatus events={events} latestEvent={latestEvent} />
          <ProteinViewer pdbUrl={jobId ? getProteinPdbUrl(jobId) : null} show={showProtein} />
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 rounded-xl px-4 py-3 text-red-600 font-mono text-sm">
            {error}
          </div>
        )}

        {/* Variant summary as it becomes available */}
        {variantData && (
          <VariantSummary data={variantData} />
        )}
      </div>
    );
  }

  // Results state
  const currentMolecules = molecules.length > 0 ? molecules : (run.molecules ?? []);
  const clinical = variantData?.clinical_significance?.toLowerCase() ?? '';
  const clinicalVariant = clinical.includes('pathogenic') ? 'pathogenic' as const : clinical.includes('benign') ? 'benign' as const : 'neutral' as const;

  return (
    <div className="flex flex-col gap-0">
      {/* Page header */}
      <div className="pb-6">
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl font-semibold tracking-tight text-gray-900">
                {run.gene} <span className="text-gray-500 font-normal">· {run.variant}</span>
              </h1>
              {variantData?.clinical_significance && (
                <Badge variant={clinicalVariant}>{variantData.clinical_significance}</Badge>
              )}
              {run.status === 'failed' && <Badge variant="concern">Failed</Badge>}
            </div>
            <div className="flex items-center gap-3 mt-1 text-xs font-mono text-gray-600">
              {variantData?.uniprot_id && <span>UniProt {variantData.uniprot_id}</span>}
              {variantData?.details?.pdb_id && <span>· PDB {variantData.details.pdb_id}</span>}
              {currentMolecules.length > 0 && <span>· {currentMolecules.length} candidates</span>}
            </div>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <Tabs tabs={TABS} active={activeTab} onChange={setActiveTab} />

      {/* Tab content */}
      {activeTab === 'overview' && (
        <OverviewTab
          molecules={currentMolecules}
          variantData={variantData}
          onSelectTab={setActiveTab}
        />
      )}
      {activeTab === 'candidates' && (
        <CandidatesTab molecules={currentMolecules} jobId={jobId ?? ''} />
      )}
      {activeTab === 'sar' && (
        <SARTab molecules={currentMolecules} />
      )}
      {activeTab === 'chemspace' && (
        <ChemSpaceTab molecules={currentMolecules} />
      )}
      {activeTab === 'pareto' && (
        <ParetoTab molecules={currentMolecules} />
      )}
      {activeTab === 'structure' && (
        <StructureTab jobId={jobId ?? ''} variantData={variantData} />
      )}
      {activeTab === 'synthesis' && (
        <SynthesisTab molecules={currentMolecules} />
      )}
      {activeTab === 'report' && (
        <ReportTab molecules={currentMolecules} variantData={variantData} jobId={jobId ?? ''} />
      )}
    </div>
  );
}
