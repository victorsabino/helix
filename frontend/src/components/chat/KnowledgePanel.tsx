interface KnowledgePanelProps {
  entities?: { genes: string[]; drugs: string[] };
  tier?: string;
  confidence?: number;
  knowledgePanel?: {
    gene?: string;
    drug?: string;
    phenotype?: string;
    recommendation?: string;
    alternatives?: string[];
    activity_score?: number | string;
  };
}

const TIER_LABELS: Record<string, { label: string; color: string }> = {
  cpic_guideline: { label: 'CPIC Level A', color: 'text-emerald-600' },
  cpic_level_b: { label: 'CPIC Level B', color: 'text-amber-600' },
  dpwg_guideline: { label: 'DPWG Guideline', color: 'text-blue-600' },
  no_data: { label: 'No Data', color: 'text-gray-500' },
};

function PillBadge({ label, variant = 'gene' }: { label: string; variant?: 'gene' | 'drug' }) {
  return (
    <span
      className={`inline-block font-mono text-xs px-2 py-1 rounded ${
        variant === 'gene'
          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
          : 'bg-violet-50 text-violet-700 border border-violet-200'
      }`}
    >
      {label}
    </span>
  );
}

export function KnowledgePanel({ entities, tier, confidence, knowledgePanel }: KnowledgePanelProps) {
  const hasContent = entities?.genes.length || entities?.drugs.length || knowledgePanel;
  const tierConf = tier ? (TIER_LABELS[tier] || { label: tier, color: 'text-gray-400' }) : null;

  return (
    <aside className="w-80 shrink-0 border-l border-gray-200 bg-white overflow-y-auto p-4 flex flex-col gap-4">
      <div>
        <h2 className="text-xs font-medium text-gray-500 uppercase tracking-widest mb-3">Knowledge Panel</h2>

        {!hasContent && (
          <div className="text-gray-400 text-xs text-center py-8">
            Ask a question to see gene & drug context here.
          </div>
        )}

        {tierConf && (
          <div className="bg-white rounded-xl p-3 border border-gray-200 mb-3">
            <p className="text-xs text-gray-500 mb-1 font-medium">Evidence Level</p>
            <p className={`text-sm font-semibold ${tierConf.color}`}>{tierConf.label}</p>
            {confidence !== undefined && (
              <div className="mt-2">
                <div className="flex justify-between text-xs text-gray-500 mb-1">
                  <span>Confidence</span>
                  <span>{Math.round(confidence * 100)}%</span>
                </div>
                <div className="w-full bg-gray-100 rounded-full h-1.5">
                  <div
                    className="h-1.5 rounded-full bg-emerald-500"
                    style={{ width: `${confidence * 100}%` }}
                  />
                </div>
              </div>
            )}
          </div>
        )}

        {entities?.genes && entities.genes.length > 0 && (
          <div className="bg-white rounded-xl p-3 border border-gray-200 mb-3">
            <p className="text-xs text-gray-500 font-medium mb-2">Detected Genes</p>
            <div className="flex flex-wrap gap-1.5">
              {entities.genes.map((g) => <PillBadge key={g} label={g} variant="gene" />)}
            </div>
          </div>
        )}

        {entities?.drugs && entities.drugs.length > 0 && (
          <div className="bg-white rounded-xl p-3 border border-gray-200 mb-3">
            <p className="text-xs text-gray-500 font-medium mb-2">Detected Drugs</p>
            <div className="flex flex-wrap gap-1.5">
              {entities.drugs.map((d) => <PillBadge key={d} label={d} variant="drug" />)}
            </div>
          </div>
        )}

        {knowledgePanel && (
          <div className="bg-white rounded-xl p-3 border border-gray-200 flex flex-col gap-3">
            {knowledgePanel.phenotype && (
              <div>
                <p className="text-xs text-gray-500 mb-1">Phenotype</p>
                <p className="text-sm text-gray-900">{knowledgePanel.phenotype}</p>
              </div>
            )}
            {knowledgePanel.recommendation && (
              <div>
                <p className="text-xs text-gray-500 mb-1">Recommendation</p>
                <p className="text-xs text-gray-700 leading-relaxed">{knowledgePanel.recommendation}</p>
              </div>
            )}
            {knowledgePanel.alternatives && knowledgePanel.alternatives.length > 0 && (
              <div>
                <p className="text-xs text-gray-500 mb-1.5">Alternatives</p>
                <div className="flex flex-wrap gap-1">
                  {knowledgePanel.alternatives.map((alt) => (
                    <span key={alt} className="font-mono text-xs px-2 py-0.5 rounded bg-gray-100 text-gray-700 border border-gray-200">
                      {alt}
                    </span>
                  ))}
                </div>
              </div>
            )}
            {knowledgePanel.activity_score !== undefined && (
              <div>
                <p className="text-xs text-gray-500 mb-1">Activity Score</p>
                <p className="font-mono text-sm text-gray-900">{knowledgePanel.activity_score}</p>
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
