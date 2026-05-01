import { useState } from 'react';
import { renderMarkdown } from '../../../utils/markdown';

interface Citation {
  source: string;
  title: string;
  url?: string;
}

interface TextBlockData {
  type: 'text';
  content: string;
  citations?: Citation[];
}

function SpeakButton({ text }: { text: string }) {
  const [playing, setPlaying] = useState(false);

  async function handleSpeak() {
    if (playing) return;
    setPlaying(true);
    try {
      // Strip markdown for clean TTS
      const clean = text.replace(/\*\*/g, '').replace(/\*/g, '').replace(/#{1,3}\s/g, '').replace(/`/g, '').replace(/---/g, '').trim();
      if (!clean || clean.length < 5) return;

      const res = await fetch('/api/voice/speak', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: clean.slice(0, 500) }),
      });
      if (!res.ok) throw new Error('TTS failed');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.onended = () => { setPlaying(false); URL.revokeObjectURL(url); };
      audio.onerror = () => setPlaying(false);
      await audio.play();
    } catch {
      setPlaying(false);
    }
  }

  if (text.length < 10) return null;

  return (
    <button
      onClick={handleSpeak}
      disabled={playing}
      className="inline-flex items-center gap-1 text-[10px] text-gray-400 hover:text-gray-600 transition-colors mt-1"
      title="Listen"
    >
      {playing ? (
        <svg className="w-3 h-3 animate-pulse" fill="currentColor" viewBox="0 0 24 24">
          <path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02z" />
        </svg>
      ) : (
        <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M19.114 5.636a9 9 0 010 12.728M16.463 8.288a5.25 5.25 0 010 7.424M6.75 8.25l4.72-4.72a.75.75 0 011.28.53v15.88a.75.75 0 01-1.28.53l-4.72-4.72H4.51c-.88 0-1.704-.507-1.938-1.354A9.01 9.01 0 012.25 12c0-.83.112-1.633.322-2.396C2.806 8.756 3.63 8.25 4.51 8.25H6.75z" />
        </svg>
      )}
      {playing ? 'Playing...' : 'Listen'}
    </button>
  );
}

export function TextBlock({ block }: { block: TextBlockData }) {
  return (
    <div>
      <div
        className="text-gray-700 text-sm leading-relaxed"
        dangerouslySetInnerHTML={{ __html: renderMarkdown(block.content) }}
      />
      <SpeakButton text={block.content} />
      {block.citations && block.citations.length > 0 && (
        <div className="mt-3 pt-3 border-t border-gray-200 flex flex-wrap gap-2">
          {block.citations.map((c, i) => {
            const source = typeof c.source === 'string' ? c.source : String(c.source || '');
            const title = typeof c.title === 'string' ? c.title : String(c.title || '');
            const url = typeof c.url === 'string' ? c.url : '';
            return url ? (
              <a
                key={i}
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs text-emerald-600 hover:text-emerald-700 underline underline-offset-2"
              >
                {source}: {title}
              </a>
            ) : (
              <span key={i} className="text-xs text-gray-500">
                {source}: {title}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}
