import { useEffect, useRef, useState } from 'react';
import { fetchChemistryFacts, type ChemistryFacts } from '../../api/designer';

interface Props {
  smiles: string;
}

// Deterministic RDKit-grounded facts panel. Renders alongside the working
// molecule card so users can sanity-check whatever the LLM said about
// scaffold class / functional groups against the ground truth.
export function ChemFactsPanel({ smiles }: Props) {
  const [facts, setFacts] = useState<ChemistryFacts | null>(null);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(true);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!smiles) {
      setFacts(null);
      return;
    }
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setLoading(true);
    fetchChemistryFacts(smiles, ctrl.signal)
      .then((res) => {
        if (ctrl.signal.aborted) return;
        setFacts(res.facts);
      })
      .catch((e) => {
        if ((e as { name?: string }).name !== 'AbortError') setFacts(null);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => {
      ctrl.abort();
    };
  }, [smiles]);

  if (!smiles) return null;

  return (
    <div
      className="border border-gray-200 rounded-md bg-white text-xs"
      role="region"
      aria-label="Chemistry facts"
    >
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between px-3 py-2 hover:bg-gray-50"
        aria-expanded={open}
      >
        <span className="font-semibold uppercase tracking-wider text-[10px] text-gray-600">
          Chemistry facts
          {loading && (
            <span className="ml-2 italic text-gray-400">computing…</span>
          )}
        </span>
        <svg
          className={`w-3.5 h-3.5 text-gray-400 transition-transform ${
            open ? 'rotate-180' : ''
          }`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M19.5 8.25l-7.5 7.5-7.5-7.5"
          />
        </svg>
      </button>
      {open && facts && facts.valid && (
        <div className="px-3 py-2 border-t border-gray-100 space-y-1.5">
          <div>
            <span className="text-[10px] font-mono uppercase tracking-wider text-gray-400">
              Scaffold
            </span>
            <div className="text-gray-900">{facts.scaffold_class || '—'}</div>
          </div>
          {facts.ring_systems.length > 0 && (
            <div>
              <span className="text-[10px] font-mono uppercase tracking-wider text-gray-400">
                Rings
              </span>
              <div className="flex flex-wrap gap-1 mt-0.5">
                {facts.ring_systems.map((r, i) => (
                  <span
                    key={`${r}-${i}`}
                    className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-100 text-[10px]"
                  >
                    {r}
                  </span>
                ))}
              </div>
            </div>
          )}
          {facts.functional_groups.length > 0 && (
            <div>
              <span className="text-[10px] font-mono uppercase tracking-wider text-gray-400">
                Functional groups
              </span>
              <div className="flex flex-wrap gap-1 mt-0.5">
                {facts.functional_groups.map((g, i) => {
                  const isWarhead = g.includes('warhead');
                  return (
                    <span
                      key={`${g}-${i}`}
                      className={`px-1.5 py-0.5 rounded border text-[10px] ${
                        isWarhead
                          ? 'bg-amber-50 text-amber-800 border-amber-200'
                          : 'bg-gray-50 text-gray-700 border-gray-200'
                      }`}
                    >
                      {g}
                    </span>
                  );
                })}
              </div>
            </div>
          )}
          <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 pt-1 text-[10px] font-mono text-gray-600">
            <div>Formula: {facts.formula}</div>
            <div>MW: {facts.mw}</div>
            <div>logP: {facts.logp}</div>
            <div>QED: {facts.qed.toFixed(2)}</div>
            <div>HBD/HBA: {facts.hbd}/{facts.hba}</div>
            <div>TPSA: {facts.tpsa}</div>
            <div>Rotatable: {facts.rotatable}</div>
            <div>Lipinski: {facts.lipinski_pass ? '✓' : '✗'}</div>
          </div>
        </div>
      )}
      {open && facts && !facts.valid && (
        <div className="px-3 py-2 border-t border-gray-100 text-orange-600">
          {facts.error || 'Could not analyze this molecule'}
        </div>
      )}
    </div>
  );
}
