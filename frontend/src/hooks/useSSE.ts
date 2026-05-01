import { useEffect, useRef, useState } from 'react';
import type { SSEEvent } from '../types';
import { subscribeToPipeline } from '../api/client';

export function useSSE(jobId: string | null) {
  const [events, setEvents] = useState<SSEEvent[]>([]);
  const [isComplete, setIsComplete] = useState(false);
  const esRef = useRef<EventSource | null>(null);
  const isCompleteRef = useRef(false);

  useEffect(() => {
    if (!jobId) return;
    setEvents([]);
    setIsComplete(false);
    isCompleteRef.current = false;

    const es = subscribeToPipeline(jobId, (event) => {
      setEvents((prev) => [...prev, event]);
      if (event.step === 'done') {
        isCompleteRef.current = true;
        setIsComplete(true);
        es.close();
      }
    });
    esRef.current = es;

    es.onerror = () => {
      if (isCompleteRef.current) es.close();
    };

    return () => { es.close(); };
  }, [jobId]);

  const latestEvent = events[events.length - 1] || null;
  return { events, latestEvent, isComplete };
}
