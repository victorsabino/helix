import { useState, useEffect, useRef } from 'react';
import { getPipelineStatus, getMolecules } from '../../../api/client';

const LAYERS = [
  { id: 1, label: 'Variant Analysis', icon: '🧬' },
  { id: 2, label: 'Protein Structure', icon: '🔬' },
  { id: 3, label: 'Molecule Generation', icon: '⚗️' },
  { id: 4, label: 'Scoring & Safety', icon: '📊' },
];

interface PipelineProgressData {
  type: 'pipeline_progress';
  job_id: string;
  gene: string;
  variant: string;
  onComplete?: (results: unknown) => void;
}

export function PipelineProgressBlock({ block, onComplete }: { block: PipelineProgressData; onComplete?: (data: unknown) => void }) {
  const [status, setStatus] = useState('running');
  const [layer, setLayer] = useState(0);
  const [step, setStep] = useState('');
  const [elapsed, setElapsed] = useState(0);
  const startTime = useRef(Date.now());
  const intervalRef = useRef<ReturnType<typeof setInterval> | undefined>(undefined);

  useEffect(() => {
    if (!block.job_id) return;

    const poll = async () => {
      try {
        const d = await getPipelineStatus(block.job_id);
        setStatus(d.status);
        setLayer(d.current_layer || 0);
        setStep(d.current_step || '');
        setElapsed(Math.round((Date.now() - startTime.current) / 1000));

        if (d.status === 'completed') {
          clearInterval(intervalRef.current);
          // Fetch results
          try {
            const mols = await getMolecules(block.job_id);
            onComplete?.({
              type: 'discovery_results',
              gene: block.gene,
              variant: block.variant,
              total: mols.total,
              molecules: mols.molecules,
              pipeline_time: (Date.now() - startTime.current) / 1000,
            });
          } catch {}
        } else if (d.status === 'failed') {
          clearInterval(intervalRef.current);
        }
      } catch {}
    };

    poll();
    intervalRef.current = setInterval(poll, 3000);
    return () => clearInterval(intervalRef.current);
  }, [block.job_id]); // eslint-disable-line

  const pct = status === 'completed' ? 100 : Math.round((layer / 4) * 100);

  return (
    <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm my-3">
      <div className="px-5 py-4">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h4 className="text-sm font-semibold text-gray-900">
              {status === 'completed' ? '✅ Discovery Complete' : status === 'failed' ? '❌ Discovery Failed' : '⚗️ Running Drug Discovery...'}
            </h4>
            <p className="text-xs text-gray-500 mt-0.5">
              <span className="font-mono">{block.gene}</span> {block.variant} · {elapsed}s elapsed
            </p>
          </div>
          <span className="text-xs font-mono text-gray-400">{pct}%</span>
        </div>

        {/* Progress bar */}
        <div className="w-full h-1.5 bg-gray-100 rounded-full overflow-hidden mb-4">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              status === 'completed' ? 'bg-emerald-500' :
              status === 'failed' ? 'bg-red-500' :
              'bg-blue-500 animate-pulse'
            }`}
            style={{ width: `${pct}%` }}
          />
        </div>

        {/* Layer steps */}
        <div className="space-y-1.5">
          {LAYERS.map((l) => {
            const done = layer > l.id || status === 'completed';
            const active = layer === l.id && status === 'running';
            return (
              <div key={l.id} className="flex items-center gap-2.5">
                <span className="text-sm w-5 text-center">
                  {done ? '✓' : active ? l.icon : '○'}
                </span>
                <span className={`text-xs ${
                  done ? 'text-gray-500' :
                  active ? 'text-gray-900 font-medium' :
                  'text-gray-400'
                }`}>
                  {l.label}
                  {active && step && <span className="text-gray-400 ml-1">— {step}</span>}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
