import { useRef, useState, useEffect } from 'react';
import type { KeyboardEvent, DragEvent } from 'react';
import { chatAutocomplete } from '../../api/client';

function SendIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M6 12L3.269 3.126A59.768 59.768 0 0121.485 12 59.77 59.77 0 013.27 20.876L5.999 12zm0 0h7.5" />
    </svg>
  );
}

function LoadingIcon() {
  return (
    <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  );
}

function AttachIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M18.375 12.739l-7.693 7.693a4.5 4.5 0 01-6.364-6.364l10.94-10.94A3 3 0 1119.5 7.372L8.552 18.32m.009-.01l-.01.01m5.699-9.941l-7.81 7.81a1.5 1.5 0 002.112 2.13" />
    </svg>
  );
}

const SKILL_SUGGESTIONS = [
  { label: '/check', query: '/check ' },
  { label: '/discover', query: '/discover COL5A1 p.Gly874Glu' },
  { label: '/alternatives', query: '/alternatives codeine' },
  { label: '/explain CYP2D6', query: '/explain CYP2D6' },
];

interface ACItem {
  label: string;
  value: string;
  kind: 'skill' | 'gene' | 'drug';
  description?: string;
}

export interface ChatInputProps {
  onSend: (message: string) => void;
  onUpload?: (file: File) => void;
  loading: boolean;
  showSkills?: boolean;
}

export function ChatInput({ onSend, onUpload, loading, showSkills }: ChatInputProps) {
  const [value, setValue] = useState('');
  const [dragging, setDragging] = useState(false);
  const [acItems, setAcItems] = useState<ACItem[]>([]);
  const [showAC, setShowAC] = useState(false);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Autocomplete logic
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);

    if (!value) {
      setShowAC(false);
      return;
    }

    const delay = value.startsWith('/') ? 100 : 200;

    if (value.startsWith('/')) {
      debounceRef.current = setTimeout(async () => {
        try {
          const data = await chatAutocomplete(value);
          const items: ACItem[] = data.skills.map((s) => ({
            label: s.command,
            value: s.command + ' ',
            kind: 'skill',
            description: s.description,
          }));
          setAcItems(items);
          setShowAC(items.length > 0);
          setSelectedIdx(0);
        } catch {
          setShowAC(false);
        }
      }, delay);
    } else if (value.length >= 2) {
      const lastWord = value.split(/\s+/).pop() || '';
      if (lastWord.length >= 2) {
        debounceRef.current = setTimeout(async () => {
          try {
            const data = await chatAutocomplete(lastWord);
            const items: ACItem[] = [
              ...data.genes.map((g) => ({ label: g, value: g, kind: 'gene' as const })),
              ...data.drugs.map((d) => ({ label: d, value: d, kind: 'drug' as const })),
            ];
            setAcItems(items);
            setShowAC(items.length > 0);
            setSelectedIdx(0);
          } catch {
            setShowAC(false);
          }
        }, delay);
      } else {
        setShowAC(false);
      }
    } else {
      setShowAC(false);
    }

    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [value]);

  function selectItem(item: ACItem) {
    if (value.startsWith('/')) {
      setValue(item.value);
    } else {
      // Replace last word
      const parts = value.split(/\s+/);
      parts[parts.length - 1] = item.value;
      setValue(parts.join(' '));
    }
    setShowAC(false);
    textareaRef.current?.focus();
  }

  function handleSend() {
    const msg = value.trim();
    if (!msg || loading) return;
    onSend(msg);
    setValue('');
    setShowAC(false);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (showAC && acItems.length > 0) {
      if (e.key === 'ArrowDown') {
        setSelectedIdx((i) => Math.min(i + 1, acItems.length - 1));
        e.preventDefault();
        return;
      }
      if (e.key === 'ArrowUp') {
        setSelectedIdx((i) => Math.max(i - 1, 0));
        e.preventDefault();
        return;
      }
      if (e.key === 'Tab' || e.key === 'Enter') {
        if (e.key === 'Tab' || acItems.length > 0) {
          selectItem(acItems[selectedIdx]);
          e.preventDefault();
          return;
        }
      }
      if (e.key === 'Escape') {
        setShowAC(false);
        return;
      }
    }

    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  function handleInput() {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 96) + 'px';
  }

  function handleDragOver(e: DragEvent) {
    e.preventDefault();
    setDragging(true);
  }

  function handleDragLeave() {
    setDragging(false);
  }

  function handleDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file && onUpload) onUpload(file);
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file && onUpload) onUpload(file);
    e.target.value = '';
  }

  const kindBadge = (kind: ACItem['kind']) => {
    if (kind === 'skill') return <span className="ml-auto text-xs text-emerald-500 font-mono">cmd</span>;
    if (kind === 'gene') return <span className="ml-auto text-xs text-blue-400 font-mono">gene</span>;
    return <span className="ml-auto text-xs text-amber-400 font-mono">drug</span>;
  };

  return (
    <div className="border-t border-gray-200 bg-white p-4">
      <div className="max-w-3xl mx-auto">
        {/* Skill suggestions */}
        {showSkills && (
          <div className="flex flex-wrap gap-2 mb-3">
            {SKILL_SUGGESTIONS.map((s) => (
              <button
                key={s.label}
                onClick={() => {
                  setValue(s.query);
                  textareaRef.current?.focus();
                }}
                className="text-xs px-3 py-1.5 rounded-full border border-gray-300 text-gray-500 hover:border-emerald-500 hover:text-emerald-600 font-mono transition-colors"
              >
                {s.label}
              </button>
            ))}
          </div>
        )}

        {/* Autocomplete dropdown (above input) */}
        {showAC && acItems.length > 0 && (
          <div className="mb-1 rounded-xl border border-gray-200 bg-white overflow-hidden shadow-xl">
            {acItems.map((item, i) => (
              <button
                key={item.label}
                onMouseDown={(e) => { e.preventDefault(); selectItem(item); }}
                className={`w-full flex items-center gap-3 px-4 py-2.5 text-sm text-left transition-colors ${
                  i === selectedIdx
                    ? 'bg-gray-100 text-gray-900'
                    : 'text-gray-700 hover:bg-gray-50'
                }`}
              >
                <span className="font-mono text-emerald-400">{item.label}</span>
                {item.description && (
                  <span className="text-gray-500 text-xs truncate">{item.description}</span>
                )}
                {kindBadge(item.kind)}
              </button>
            ))}
          </div>
        )}

        {/* Drop zone + input */}
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`flex items-end gap-3 bg-white border rounded-xl px-4 py-3 focus-within:border-emerald-500 focus-within:ring-1 focus-within:ring-emerald-500 transition-colors ${
            dragging ? 'border-emerald-500 bg-emerald-50 border-dashed' : 'border-gray-300'
          }`}
        >
          {dragging ? (
            <div className="flex-1 text-center text-sm text-emerald-400 py-2">
              Drop file to upload
            </div>
          ) : (
            <textarea
              ref={textareaRef}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              onKeyDown={handleKeyDown}
              onInput={handleInput}
              placeholder="Ask about a gene-drug interaction... or type / for commands"
              rows={1}
              disabled={loading}
              className="flex-1 bg-transparent text-gray-900 placeholder-gray-400 resize-none outline-none text-sm leading-relaxed max-h-24 disabled:opacity-50"
            />
          )}

          {/* Attach button */}
          {onUpload && !dragging && (
            <>
              <input
                ref={fileInputRef}
                type="file"
                className="hidden"
                onChange={handleFileChange}
                accept=".pdf,.txt,.vcf,.csv"
              />
              <button
                onClick={() => fileInputRef.current?.click()}
                disabled={loading}
                title="Attach file"
                className="shrink-0 w-8 h-8 rounded-lg border border-gray-300 hover:border-gray-400 text-gray-400 hover:text-gray-600 disabled:opacity-40 flex items-center justify-center transition-colors"
              >
                <AttachIcon />
              </button>
            </>
          )}

          <button
            onClick={handleSend}
            disabled={!value.trim() || loading || dragging}
            className="shrink-0 w-8 h-8 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:bg-gray-200 disabled:opacity-50 flex items-center justify-center text-white transition-colors"
          >
            {loading ? <LoadingIcon /> : <SendIcon />}
          </button>
        </div>
        <p className="text-xs text-gray-400 mt-2 text-center">
          Shift+Enter for newline · Drag &amp; drop files · Type / for commands
        </p>
      </div>
    </div>
  );
}
