import { useState, useCallback, useEffect } from 'react';
import { getMolSvgUrl } from '../../api/client';

// Lazy-load JSME to avoid bundle bloat
let Jsme: any = null;

interface MoleculeEditorProps {
  initialSmiles?: string;
  onSave?: (smiles: string) => void;
  onClose?: () => void;
}

export function MoleculeEditor({ initialSmiles, onSave, onClose }: MoleculeEditorProps) {
  const [smiles, setSmiles] = useState(initialSmiles || '');
  const [jsmeLoaded, setJsmeLoaded] = useState(false);
  const [mode, setMode] = useState<'sketch' | 'text' | 'ai'>('sketch');
  const [aiPrompt, setAiPrompt] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [previewSmiles, setPreviewSmiles] = useState(initialSmiles || '');

  // Load JSME dynamically
  useEffect(() => {
    import('jsme-react').then((mod) => {
      Jsme = mod.default || mod.Jsme || mod;
      setJsmeLoaded(true);
    }).catch(() => {
      // JSME failed to load — fall back to text mode
      setMode('text');
    });
  }, []);

  const handleJsmeChange = useCallback((newSmiles: string) => {
    setSmiles(newSmiles);
    setPreviewSmiles(newSmiles);
  }, []);

  const handleTextChange = useCallback((value: string) => {
    setSmiles(value);
    setPreviewSmiles(value);
  }, []);

  // AI molecule modifier — "add a fluorine to the phenyl ring"
  const handleAiModify = useCallback(async () => {
    if (!aiPrompt.trim() || !smiles) return;
    setAiLoading(true);
    try {
      const res = await fetch('/api/mol/modify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ smiles, instruction: aiPrompt }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.new_smiles) {
          setSmiles(data.new_smiles);
          setPreviewSmiles(data.new_smiles);
          setAiPrompt('');
        }
      }
    } catch {}
    setAiLoading(false);
  }, [smiles, aiPrompt]);

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-lg overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 bg-gray-50">
        <h3 className="text-sm font-semibold text-gray-900">Molecule Editor</h3>
        <div className="flex items-center gap-1">
          {['sketch', 'text', 'ai'].map((m) => (
            <button
              key={m}
              onClick={() => setMode(m as typeof mode)}
              className={`px-3 py-1 text-xs rounded-md transition-colors ${
                mode === m ? 'bg-white text-gray-900 shadow-sm border border-gray-200' : 'text-gray-500 hover:text-gray-700'
              }`}
            >
              {m === 'sketch' ? '✏️ Draw' : m === 'text' ? '⌨️ SMILES' : '🤖 AI Modify'}
            </button>
          ))}
          {onClose && (
            <button onClick={onClose} className="ml-2 p-1 text-gray-400 hover:text-gray-600">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          )}
        </div>
      </div>

      <div className="flex">
        {/* Editor area */}
        <div className="flex-1 min-w-0">
          {mode === 'sketch' && (
            <div className="h-[350px]">
              {jsmeLoaded && Jsme ? (
                <Jsme
                  height="350px"
                  width="100%"
                  smiles={smiles}
                  onChange={handleJsmeChange}
                  options="query,hydrogens,stereo"
                />
              ) : (
                <div className="flex items-center justify-center h-full text-sm text-gray-400">
                  Loading molecule editor...
                </div>
              )}
            </div>
          )}

          {mode === 'text' && (
            <div className="p-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">SMILES</label>
                <textarea
                  value={smiles}
                  onChange={(e) => handleTextChange(e.target.value)}
                  placeholder="Enter SMILES string, e.g. CC(=O)Oc1ccccc1C(=O)O"
                  className="w-full bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm font-mono text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500 h-20 resize-none"
                />
              </div>
              <p className="text-[10px] text-gray-400">
                Paste or type a SMILES string. The structure will preview on the right.
              </p>
            </div>
          )}

          {mode === 'ai' && (
            <div className="p-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Current molecule</label>
                <code className="block bg-gray-50 border border-gray-200 rounded px-2 py-1.5 text-xs font-mono text-gray-600 truncate">
                  {smiles || 'No molecule loaded — draw or paste one first'}
                </code>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Modification instruction</label>
                <div className="flex gap-2">
                  <input
                    value={aiPrompt}
                    onChange={(e) => setAiPrompt(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleAiModify()}
                    placeholder="e.g. Add a fluorine to the phenyl ring"
                    className="flex-1 bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500"
                    disabled={!smiles || aiLoading}
                  />
                  <button
                    onClick={handleAiModify}
                    disabled={!smiles || !aiPrompt.trim() || aiLoading}
                    className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors shrink-0"
                  >
                    {aiLoading ? '...' : 'Modify'}
                  </button>
                </div>
              </div>
              <div className="text-[10px] text-gray-400 space-y-0.5">
                <p>Try: "Add a fluorine at position 4" • "Replace the methyl with ethyl" • "Make it more water soluble"</p>
              </div>
            </div>
          )}
        </div>

        {/* Preview */}
        <div className="w-52 border-l border-gray-200 bg-gray-50 flex flex-col items-center justify-center p-3">
          {previewSmiles ? (
            <>
              <img
                src={getMolSvgUrl(previewSmiles, 180, 180)}
                alt="Preview"
                className="w-44 h-44 object-contain bg-white rounded-lg border border-gray-200"
              />
              <p className="text-[10px] text-gray-400 mt-2 text-center font-mono truncate max-w-full">
                {previewSmiles.slice(0, 30)}{previewSmiles.length > 30 ? '...' : ''}
              </p>
            </>
          ) : (
            <p className="text-xs text-gray-400 text-center">Draw or type a molecule to preview</p>
          )}
        </div>
      </div>

      {/* Footer */}
      <div className="flex items-center justify-between px-4 py-3 border-t border-gray-200 bg-gray-50">
        <button
          onClick={() => { setSmiles(''); setPreviewSmiles(''); }}
          className="text-xs text-gray-500 hover:text-gray-700"
        >
          Clear
        </button>
        <div className="flex gap-2">
          <button
            onClick={() => navigator.clipboard.writeText(smiles)}
            disabled={!smiles}
            className="px-3 py-1.5 text-xs text-gray-600 bg-white border border-gray-200 rounded-lg hover:bg-gray-50 disabled:opacity-50"
          >
            Copy SMILES
          </button>
          {onSave && (
            <button
              onClick={() => onSave(smiles)}
              disabled={!smiles}
              className="px-4 py-1.5 text-xs font-medium bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-lg transition-colors"
            >
              Save Molecule
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
