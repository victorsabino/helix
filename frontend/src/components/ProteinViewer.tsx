import { useEffect, useRef, useState } from 'react';
// molstar.css is imported in index.css inside a @layer to prevent global style conflicts

function MoleculeIcon() {
  return (
    <svg width="40" height="40" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg">
      <circle cx="20" cy="20" r="5" fill="#d1d5db" />
      <circle cx="7" cy="12" r="4" fill="#d1d5db" />
      <circle cx="33" cy="12" r="4" fill="#d1d5db" />
      <circle cx="7" cy="28" r="4" fill="#d1d5db" />
      <circle cx="33" cy="28" r="4" fill="#d1d5db" />
      <line x1="20" y1="20" x2="7" y2="12" stroke="#e5e7eb" strokeWidth="2" />
      <line x1="20" y1="20" x2="33" y2="12" stroke="#e5e7eb" strokeWidth="2" />
      <line x1="20" y1="20" x2="7" y2="28" stroke="#e5e7eb" strokeWidth="2" />
      <line x1="20" y1="20" x2="33" y2="28" stroke="#e5e7eb" strokeWidth="2" />
    </svg>
  );
}

interface Props {
  pdbUrl: string | null;
  show: boolean;
}

export function ProteinViewer({ pdbUrl, show }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const viewerRef = useRef<{ plugin: { dispose: () => void }; handleResize?: () => void } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!show || !pdbUrl || !containerRef.current) return;

    let disposed = false;
    const url = pdbUrl; // capture for async safety
    setLoading(true);
    setError(null);

    async function init() {
      if (!containerRef.current || disposed) return;

      const { Viewer } = await import('molstar/lib/apps/viewer/app');

      if (disposed || !containerRef.current) return;

      const viewer = await Viewer.create(containerRef.current, {
        layoutIsExpanded: false,
        layoutShowControls: false,
        layoutShowRemoteState: false,
        layoutShowSequence: true,
        layoutShowLog: false,
        viewportShowExpand: false,
        viewportShowSelectionMode: false,
        collapseLeftPanel: true,
        collapseRightPanel: true,
      });

      if (disposed) {
        viewer.plugin.dispose();
        return;
      }

      viewerRef.current = viewer;

      // Resize observer — Mol* doesn't auto-handle container resizes
      const ro = new ResizeObserver(() => {
        viewer.handleResize?.();
      });
      if (containerRef.current) ro.observe(containerRef.current);

      try {
        await viewer.loadStructureFromUrl(url, 'pdb', false);
        if (!disposed) { setError(null); setLoading(false); }
      } catch (err) {
        console.warn('Failed to load PDB in Mol*:', err);
        if (!disposed) { setError('Could not load protein structure'); setLoading(false); }
      }

      // Cleanup resize observer on dispose
      return () => ro.disconnect();
    }

    const cleanupPromise = init();

    return () => {
      disposed = true;
      cleanupPromise?.then((cleanup) => cleanup?.());
      if (viewerRef.current) {
        viewerRef.current.plugin.dispose();
        viewerRef.current = null;
      }
    };
  }, [pdbUrl, show]);

  if (!show) {
    return (
      <div className="bg-gray-50 border border-gray-200 rounded-xl flex items-center justify-center h-64">
        <p className="text-gray-400 text-sm font-mono">Waiting for protein structure...</p>
      </div>
    );
  }

  return (
    <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
      <div className="px-4 py-3 border-b border-gray-200">
        <h3 className="text-xs font-mono text-gray-500 uppercase tracking-widest">Protein Structure</h3>
      </div>
      {/* Scoped container — molstar.css applies globally but viewer renders inside this div */}
      <div className="relative w-full h-[400px]">
        <div ref={containerRef} className="w-full h-full molstar-viewer" />
        {loading && !error && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/80 z-10">
            <div className="flex flex-col items-center gap-3 text-gray-400">
              <div className="w-8 h-8 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin" />
              <span className="text-xs font-mono">Loading structure...</span>
            </div>
          </div>
        )}
        {error && (
          <div className="absolute inset-0 flex items-center justify-center bg-white z-10">
            <div className="flex flex-col items-center gap-3 text-center px-6">
              <MoleculeIcon />
              <p className="text-sm font-medium text-gray-500">Could not load protein structure</p>
              <p className="text-xs text-gray-400">The PDB file may not be available for this analysis</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
