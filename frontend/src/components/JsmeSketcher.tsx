import { useEffect, useRef, useState } from 'react';

declare global {
  interface Window {
    JSApplet?: any;
    jsmeOnLoad?: () => void;
  }
}

const JSME_CDN = 'https://jsme-editor.github.io/dist/jsme/jsme.nocache.js';
let scriptLoading = false;
let scriptLoaded = false;
const onLoadCallbacks: Array<() => void> = [];

function loadJsmeScript(): Promise<void> {
  return new Promise((resolve, reject) => {
    if (scriptLoaded && window.JSApplet) {
      resolve();
      return;
    }
    onLoadCallbacks.push(resolve);

    if (scriptLoading) return;
    scriptLoading = true;

    window.jsmeOnLoad = () => {
      scriptLoaded = true;
      onLoadCallbacks.forEach((cb) => cb());
      onLoadCallbacks.length = 0;
    };

    const script = document.createElement('script');
    script.src = JSME_CDN;
    script.async = true;
    script.onerror = () => {
      scriptLoading = false;
      reject(new Error('Failed to load JSME'));
    };
    document.head.appendChild(script);
  });
}

interface Props {
  smiles: string;
  onChange: (smiles: string) => void;
  width?: string;
  height?: string;
}

export function JsmeSketcher({ smiles, onChange, width = '100%', height = '100%' }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const appletRef = useRef<any>(null);
  const idRef = useRef(`jsme-${Math.random().toString(36).slice(2, 9)}`);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const lastSmilesRef = useRef(smiles);

  useEffect(() => {
    let disposed = false;

    loadJsmeScript()
      .then(() => {
        if (disposed || !containerRef.current || !window.JSApplet) return;

        try {
          // Create JSME applet on the container
          const applet = new window.JSApplet.JSME(
            idRef.current,
            width,
            height,
            { options: 'query,hydrogens,stereo,newLook' }
          );

          appletRef.current = applet;

          // Set initial structure
          if (smiles) {
            applet.readGenericMolecularInput(smiles);
            lastSmilesRef.current = smiles;
          }

          // Wire up change callback
          applet.setCallBack('AfterStructureModified', () => {
            try {
              const newSmiles = applet.smiles();
              if (newSmiles !== lastSmilesRef.current) {
                lastSmilesRef.current = newSmiles;
                onChange(newSmiles);
              }
            } catch {}
          });

          setLoading(false);
        } catch (e) {
          setError(e instanceof Error ? e.message : 'JSME init failed');
          setLoading(false);
        }
      })
      .catch((e) => {
        if (!disposed) {
          setError(e.message);
          setLoading(false);
        }
      });

    return () => {
      disposed = true;
      // JSME doesn't have a proper destroy method; container cleanup is enough
      if (containerRef.current) {
        containerRef.current.innerHTML = '';
      }
      appletRef.current = null;
    };
  }, []); // intentionally only run once on mount

  // Update structure when external SMILES changes
  useEffect(() => {
    if (appletRef.current && smiles && smiles !== lastSmilesRef.current) {
      try {
        appletRef.current.readGenericMolecularInput(smiles);
        lastSmilesRef.current = smiles;
      } catch {}
    }
  }, [smiles]);

  if (error) {
    return (
      <div className="flex items-center justify-center h-full p-4">
        <div className="text-center max-w-xs">
          <svg className="w-10 h-10 mx-auto text-amber-500 mb-2" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
          </svg>
          <p className="text-sm text-gray-700 font-medium">Sketcher unavailable</p>
          <p className="text-xs text-gray-500 mt-1">{error}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="relative w-full h-full">
      {loading && (
        <div className="absolute inset-0 flex items-center justify-center bg-white z-10">
          <div className="text-center space-y-2">
            <div className="w-8 h-8 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin mx-auto" />
            <p className="text-xs text-gray-500">Loading sketcher...</p>
          </div>
        </div>
      )}
      <div ref={containerRef} id={idRef.current} className="w-full h-full" />
    </div>
  );
}
