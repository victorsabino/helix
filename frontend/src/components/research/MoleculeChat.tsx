import { useState, useCallback, useRef, useEffect } from 'react';
import { getMolSvgUrl } from '../../api/client';

interface Block {
  type: string;
  [key: string]: unknown;
}

interface MoleculeChatProps {
  initialSmiles?: string;
  gene?: string;
  variant?: string;
  onSaveMolecule?: (smiles: string) => void;
  onMoleculeChange?: (smiles: string) => void;
}

function ToolCallBlock({ block }: { block: Block }) {
  if (block.type === 'tool_result') {
    return (
      <div className="flex items-start gap-2 py-0.5 pl-4 border-l border-gray-200">
        <svg className="w-3 h-3 mt-0.5 shrink-0 text-emerald-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
        </svg>
        <span className="text-xs text-gray-500">{String(block.summary || '')}</span>
      </div>
    );
  }
  return (
    <div className="flex items-center gap-2 py-0.5">
      <div className="w-2 h-2 rounded-full bg-blue-500 animate-pulse" />
      <span className="text-xs font-mono text-gray-400">{String(block.name || '')} {String(block.args || '')}</span>
    </div>
  );
}

function MoleculeBlock({ block }: { block: Block }) {
  const smiles = String(block.smiles || '');
  const props = block.properties as Record<string, number> | null;
  const label = String(block.label || '');
  if (!smiles) return null;

  return (
    <div className="flex items-start gap-3 bg-gray-50 border border-gray-200 rounded-lg p-3 my-1">
      <img src={getMolSvgUrl(smiles, 120, 120)} alt="Molecule" className="w-20 h-20 rounded bg-white border border-gray-100 shrink-0" />
      <div className="flex-1 min-w-0 space-y-1">
        {label && <p className="text-[10px] text-emerald-600 font-medium uppercase">{label}</p>}
        <code className="text-[10px] font-mono text-gray-500 block truncate">{smiles}</code>
        {props && (
          <div className="flex flex-wrap gap-x-3 gap-y-0.5">
            {Object.entries(props).map(([k, v]) => (
              <span key={k} className="text-[10px] font-mono">
                <span className="text-gray-400">{k}:</span>{' '}
                <span className={
                  k === 'qed' ? (v > 0.5 ? 'text-emerald-600' : 'text-amber-600') :
                  k === 'lipinski' ? (v ? 'text-emerald-600' : 'text-red-600') :
                  'text-gray-600'
                }>
                  {typeof v === 'boolean' ? (v ? 'PASS' : 'FAIL') : typeof v === 'number' ? (k === 'qed' ? v.toFixed(3) : v.toFixed(1)) : String(v)}
                </span>
              </span>
            ))}
          </div>
        )}
        <button onClick={() => navigator.clipboard.writeText(smiles)} className="text-[10px] text-emerald-600 hover:text-emerald-700">Copy SMILES</button>
      </div>
    </div>
  );
}

interface ChatMsg {
  role: 'user' | 'assistant';
  content?: string;
  blocks?: Block[];
}

export function MoleculeChat({ initialSmiles, gene, variant, onSaveMolecule, onMoleculeChange }: MoleculeChatProps) {
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [currentSmiles, setCurrentSmiles] = useState(initialSmiles || '');
  const bottomRef = useRef<HTMLDivElement>(null);

  // Sync when sketcher changes the molecule externally
  useEffect(() => {
    if (initialSmiles && initialSmiles !== currentSmiles) {
      setCurrentSmiles(initialSmiles);
    }
  }, [initialSmiles]); // eslint-disable-line

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const sendMessage = useCallback(async (text: string) => {
    if (!text.trim() || loading) return;
    setMessages((prev) => [...prev, { role: 'user', content: text }]);
    setInput('');
    setLoading(true);

    const assistantMsg: ChatMsg = { role: 'assistant', blocks: [] };
    setMessages((prev) => [...prev, assistantMsg]);
    const msgIdx = messages.length + 1; // index of assistant msg

    const history = messages.map((m) => ({ role: m.role, content: m.content || '' }));

    try {
      const res = await fetch('/api/designer/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, smiles: currentSmiles, gene, variant, history }),
      });

      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let textBuffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const block = JSON.parse(line.slice(6)) as Block;

            if (block.type === 'text_delta') {
              textBuffer += String(block.content || '');
              // Update the last text block or add one
              setMessages((prev) => {
                const msgs = [...prev];
                const last = msgs[msgIdx];
                if (!last) return prev;
                const blocks = [...(last.blocks || [])];
                const lastBlock = blocks[blocks.length - 1];
                if (lastBlock?.type === 'text') {
                  blocks[blocks.length - 1] = { type: 'text', content: textBuffer };
                } else {
                  blocks.push({ type: 'text', content: textBuffer });
                }
                msgs[msgIdx] = { ...last, blocks };
                return msgs;
              });
            } else if (block.type === 'text_end') {
              textBuffer = '';
            } else if (block.type === 'state') {
              if (block.smiles) {
                const s = String(block.smiles);
                setCurrentSmiles(s);
                onMoleculeChange?.(s);
              }
            } else if (block.type === 'done') {
              // done
            } else {
              // tool_call, tool_result, molecule
              setMessages((prev) => {
                const msgs = [...prev];
                const last = msgs[msgIdx];
                if (!last) return prev;
                msgs[msgIdx] = { ...last, blocks: [...(last.blocks || []), block] };
                return msgs;
              });
            }
          } catch {}
        }
      }
    } catch (err) {
      setMessages((prev) => {
        const msgs = [...prev];
        if (msgs[msgIdx]) {
          msgs[msgIdx] = { ...msgs[msgIdx], blocks: [{ type: 'text', content: `Error: ${err}` }] };
        }
        return msgs;
      });
    } finally {
      setLoading(false);
    }
  }, [currentSmiles, gene, variant, messages, loading]);

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden flex flex-col" style={{ height: '550px' }}>
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 bg-gray-50 shrink-0">
        <div>
          <h3 className="text-sm font-semibold text-gray-900">⚗️ Molecule Designer</h3>
          <p className="text-[10px] text-gray-500">
            {gene && variant ? `${gene} ${variant} · ` : ''}Design molecules through conversation
          </p>
        </div>
        {currentSmiles && onSaveMolecule && (
          <button onClick={() => onSaveMolecule(currentSmiles)} className="px-3 py-1.5 text-xs font-medium bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg">
            Save to Project
          </button>
        )}
      </div>

      {/* Working molecule */}
      {currentSmiles && (
        <div className="flex items-center gap-3 px-4 py-2 bg-blue-50/50 border-b border-gray-100 shrink-0">
          <img src={getMolSvgUrl(currentSmiles, 48, 48)} alt="Current" className="w-10 h-10 rounded bg-white border border-gray-200" />
          <div className="flex-1 min-w-0">
            <p className="text-[10px] text-gray-400">Working molecule</p>
            <code className="text-[10px] font-mono text-gray-500 truncate block">{currentSmiles.slice(0, 50)}</code>
          </div>
        </div>
      )}

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3 min-h-0">
        {messages.length === 0 && (
          <div className="text-center py-6 space-y-3">
            <p className="text-sm text-gray-500">Describe what you need. I'll design, score, and iterate.</p>
            <div className="flex flex-wrap justify-center gap-1.5">
              {[
                initialSmiles ? 'Score this molecule' : `Design a molecule for ${gene || 'TP53'}`,
                initialSmiles ? 'Make it more drug-like' : 'Create a kinase inhibitor with good oral bioavailability',
                initialSmiles ? 'Check safety profile' : 'Start with a simple scaffold',
                initialSmiles ? 'Generate 3 variants and pick the best' : 'Something that crosses the blood-brain barrier',
              ].map((s) => (
                <button key={s} onClick={() => sendMessage(s)} className="text-[11px] px-2.5 py-1 rounded-full bg-gray-100 hover:bg-gray-200 text-gray-600 transition-colors">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i}>
            {msg.role === 'user' && (
              <div className="flex justify-end">
                <div className="bg-gray-900 text-white rounded-2xl rounded-br-sm px-3 py-2 max-w-[80%]">
                  <p className="text-sm">{msg.content}</p>
                </div>
              </div>
            )}
            {msg.role === 'assistant' && msg.blocks && (
              <div className="space-y-1">
                {msg.blocks.map((block, j) => {
                  if (block.type === 'tool_call' || block.type === 'tool_result') return <ToolCallBlock key={j} block={block} />;
                  if (block.type === 'molecule') return <MoleculeBlock key={j} block={block} />;
                  if (block.type === 'text') return <p key={j} className="text-sm text-gray-700 leading-relaxed">{String(block.content || '')}</p>;
                  return null;
                })}
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="flex gap-1 items-center text-xs text-gray-400">
            <span className="w-1.5 h-1.5 bg-gray-300 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
            <span className="w-1.5 h-1.5 bg-gray-300 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
            <span className="w-1.5 h-1.5 bg-gray-300 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="px-3 py-2 border-t border-gray-200 bg-gray-50 shrink-0">
        <div className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && sendMessage(input)}
            placeholder={currentSmiles ? 'Modify, score, dock, or iterate...' : 'Describe what you need...'}
            className="flex-1 bg-white border border-gray-200 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500"
            disabled={loading}
          />
          <button
            onClick={() => sendMessage(input)}
            disabled={loading || !input.trim()}
            className="px-3 py-2 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-lg"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 12L3.269 3.126A59.768 59.768 0 0121.485 12 59.77 59.77 0 013.27 20.876L5.999 12zm0 0h7.5" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
}
