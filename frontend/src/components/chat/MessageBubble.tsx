import { renderMarkdown } from '../../utils/markdown';

interface Citation {
  source: string;
  title: string;
  url?: string;
}

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citations?: Citation[];
  tier?: string;
  timestamp: Date;
}

const TIER_CONFIG: Record<string, { label: string; color: string; border: string }> = {
  cpic_guideline: { label: '🟢 CPIC Level A', color: 'bg-emerald-50 text-emerald-700 border-emerald-200', border: 'border-l-emerald-500' },
  cpic_level_b: { label: '🟡 CPIC Level B', color: 'bg-amber-50 text-amber-700 border-amber-200', border: 'border-l-amber-500' },
  dpwg_guideline: { label: '🔵 DPWG Guideline', color: 'bg-blue-50 text-blue-700 border-blue-200', border: 'border-l-blue-500' },
  no_data: { label: '⚪ No Data', color: 'bg-gray-100 text-gray-500 border-gray-200', border: 'border-l-gray-300' },
};

function getTierConfig(tier?: string) {
  if (!tier) return TIER_CONFIG.no_data;
  return TIER_CONFIG[tier] || { label: tier, color: 'bg-gray-100 text-gray-500 border-gray-200', border: 'border-l-gray-300' };
}

export function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === 'user';

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[75%] bg-gray-900 rounded-2xl rounded-br-sm px-4 py-3">
          <p className="text-white text-sm whitespace-pre-wrap leading-relaxed">{message.content}</p>
        </div>
      </div>
    );
  }

  const tierConf = getTierConfig(message.tier);

  return (
    <div className="flex justify-start">
      <div className={`max-w-[80%] rounded-xl border-l-2 ${tierConf.border} overflow-hidden`}>
        <div className="px-4 pt-3 pb-1">
          {message.tier && (
            <span className={`inline-block text-xs px-2 py-0.5 rounded-full border mb-2 ${tierConf.color}`}>
              {tierConf.label}
            </span>
          )}
          <div
            className="text-gray-700 text-sm leading-relaxed"
            dangerouslySetInnerHTML={{ __html: renderMarkdown(message.content) }}
          />
        </div>
        {message.citations && message.citations.length > 0 && (
          <div className="px-4 py-3 border-t border-gray-200 flex flex-wrap gap-2">
            {message.citations.map((c, i) => (
              c.url ? (
                <a
                  key={i}
                  href={c.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-emerald-600 hover:text-emerald-700 underline underline-offset-2"
                >
                  {c.source}: {c.title}
                </a>
              ) : (
                <span key={i} className="text-xs text-gray-500">
                  {c.source}: {c.title}
                </span>
              )
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
