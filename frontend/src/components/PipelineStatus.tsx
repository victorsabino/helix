import type { SSEEvent } from '../types';

interface Props {
  events: SSEEvent[];
  latestEvent: SSEEvent | null;
}

const LAYERS = [
  { id: 1, name: 'Variant Analysis' },
  { id: 2, name: 'Protein Structure' },
  { id: 3, name: 'Molecule Generation' },
  { id: 4, name: 'Scoring & Ranking' },
];

export function PipelineStatus({ events, latestEvent }: Props) {
  const currentLayer = latestEvent?.layer ?? 0;
  const isDone = latestEvent?.step === 'done';

  const getLayerStatus = (layerId: number) => {
    if (isDone || layerId < currentLayer) return 'done';
    if (layerId === currentLayer) return 'active';
    return 'pending';
  };

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 flex flex-col gap-4">
      <h2 className="text-sm font-mono text-gray-400 uppercase tracking-widest">Pipeline Progress</h2>
      <div className="flex flex-col gap-3">
        {LAYERS.map((layer) => {
          const status = getLayerStatus(layer.id);
          return (
            <div key={layer.id} className="flex items-center gap-3">
              <div className="w-7 h-7 flex items-center justify-center shrink-0">
                {status === 'done' && (
                  <div className="w-7 h-7 rounded-full bg-emerald-600 flex items-center justify-center">
                    <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                    </svg>
                  </div>
                )}
                {status === 'active' && (
                  <div className="w-7 h-7 rounded-full border-2 border-blue-400 border-t-transparent animate-spin" />
                )}
                {status === 'pending' && (
                  <div className="w-7 h-7 rounded-full border-2 border-gray-700" />
                )}
              </div>
              <div className="flex flex-col">
                <span className={`text-sm font-medium ${
                  status === 'done' ? 'text-emerald-400' :
                  status === 'active' ? 'text-blue-300' :
                  'text-gray-600'
                }`}>
                  {layer.name}
                </span>
                {status === 'active' && latestEvent && (
                  <span className="text-xs text-gray-500 font-mono mt-0.5">{latestEvent.message}</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
      {events.length > 0 && (
        <div className="mt-2 border-t border-gray-800 pt-3">
          <div className="max-h-32 overflow-y-auto flex flex-col gap-1">
            {events.slice(-8).map((ev, i) => (
              <p key={i} className="text-xs font-mono text-gray-500">
                <span className="text-gray-700">L{ev.layer}</span> {ev.message}
              </p>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
