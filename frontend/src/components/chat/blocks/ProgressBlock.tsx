import { useEffect, useState } from 'react';
import { getPipelineStatus } from '../../../api/client';

interface ProgressBlockData {
  type: 'progress';
  pipeline_id: string;
  status: string;
  message?: string;
}

const STATUS_LABELS: Record<string, string> = {
  queued: 'Queued',
  running: 'Running',
  complete: 'Complete',
  failed: 'Failed',
};

export function ProgressBlock({ block }: { block: ProgressBlockData }) {
  const [status, setStatus] = useState(block.status);
  const [message, setMessage] = useState(block.message ?? '');
  const [layers, setLayers] = useState<{ name: string; status: string }[]>([]);

  useEffect(() => {
    if (status === 'complete' || status === 'failed') return;
    const interval = setInterval(async () => {
      try {
        const data = await getPipelineStatus(block.pipeline_id);
        setStatus(data.status ?? status);
        if (data.message) setMessage(data.message);
        if (data.layers) setLayers(data.layers);
        if (data.status === 'complete' || data.status === 'failed') {
          clearInterval(interval);
        }
      } catch {
        // ignore polling errors
      }
    }, 3000);
    return () => clearInterval(interval);
  }, [block.pipeline_id, status]);

  const isRunning = status !== 'complete' && status !== 'failed';
  const progressPercent = status === 'complete' ? 100 : status === 'failed' ? 100 : 50;

  return (
    <div className="rounded-xl border border-gray-200 bg-white p-4">
      <div className="flex items-center gap-3 mb-3">
        {isRunning ? (
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse shrink-0" />
        ) : status === 'complete' ? (
          <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" />
        ) : (
          <span className="w-2 h-2 rounded-full bg-red-500 shrink-0" />
        )}
        <p className="text-sm font-semibold text-gray-900">
          Pipeline {STATUS_LABELS[status] ?? status}
        </p>
      </div>
      {message && <p className="text-xs text-gray-500 mb-3">{message}</p>}
      <div className="w-full bg-gray-100 rounded-full h-1.5 mb-3">
        <div
          className={`h-1.5 rounded-full transition-all duration-500 ${
            status === 'failed' ? 'bg-red-500' : 'bg-emerald-500'
          } ${isRunning ? 'animate-pulse' : ''}`}
          style={{ width: `${progressPercent}%` }}
        />
      </div>
      {layers.length > 0 && (
        <ul className="flex flex-col gap-1">
          {layers.map((layer, i) => (
            <li key={i} className="flex items-center gap-2 text-xs text-gray-500">
              <span
                className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                  layer.status === 'complete' ? 'bg-emerald-500' :
                  layer.status === 'running' ? 'bg-emerald-400 animate-pulse' :
                  layer.status === 'failed' ? 'bg-red-500' : 'bg-gray-200'
                }`}
              />
              {layer.name}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
