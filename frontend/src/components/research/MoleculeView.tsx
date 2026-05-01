import { useState } from 'react';

interface MoleculeViewProps {
  smiles: string;
  name?: string;
  size?: number;
}

export function MoleculeView({ smiles, name, size }: MoleculeViewProps) {
  const s = size || 250;
  const svgUrl = `/api/mol/svg?smiles=${encodeURIComponent(smiles)}&width=${s}&height=${s}`;
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);

  function handleCopy() {
    navigator.clipboard.writeText(smiles);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <>
      <div className="bg-white border border-gray-200 rounded-xl p-3 inline-flex flex-col items-center gap-2">
        <button onClick={() => setExpanded(true)} className="hover:opacity-80 transition-opacity" title="Click to expand">
          <img
            src={svgUrl}
            alt={name || smiles}
            width={s}
            height={s}
            className="block rounded"
          />
        </button>
        {name && (
          <p className="text-xs text-center text-gray-500 font-mono">{name}</p>
        )}
        <button
          onClick={handleCopy}
          className="w-full text-xs px-3 py-1.5 rounded-lg bg-gray-50 hover:bg-gray-100 border border-gray-200 text-gray-600 hover:text-gray-900 transition font-mono"
        >
          {copied ? 'Copied!' : 'Copy SMILES'}
        </button>
      </div>

      {expanded && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60"
          onClick={() => setExpanded(false)}
        >
          <div
            className="bg-white border border-gray-200 rounded-2xl p-6 shadow-2xl flex flex-col items-center gap-4 max-w-xl w-full mx-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between w-full">
              <h3 className="text-sm font-semibold text-gray-800 font-mono">{name || 'Structure'}</h3>
              <button
                onClick={() => setExpanded(false)}
                className="text-gray-400 hover:text-gray-700 transition"
              >
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <img
              src={`/api/mol/svg?smiles=${encodeURIComponent(smiles)}&width=480&height=480`}
              alt={name || smiles}
              width={480}
              height={480}
              className="block rounded"
            />
            <div className="w-full bg-gray-50 border border-gray-200 rounded-lg p-3">
              <p className="text-xs text-gray-400 font-mono uppercase tracking-widest mb-1">SMILES</p>
              <p className="text-xs font-mono text-gray-700 break-all">{smiles}</p>
            </div>
            <button
              onClick={handleCopy}
              className="text-sm px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white transition font-mono"
            >
              {copied ? 'Copied!' : 'Copy SMILES'}
            </button>
          </div>
        </div>
      )}
    </>
  );
}
