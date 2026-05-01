import { useState } from 'react';
import type { DesignGoal, StartFrom, GoalCheck } from '../../types/designer';
import { EFFECT_PRESETS, AVOID_PRESETS, PREFER_PRESETS } from '../../utils/designer';
import { GoalChipPicker } from './GoalChipPicker';
import { fetchConditionDefaults, type DrugStarter } from '../../api/designer';
import { StarterCarousel } from './StarterCarousel';

interface Props {
  goal: DesignGoal;
  onChange: (goal: DesignGoal) => void;
  goalCheck: GoalCheck | null;
  collapsed: boolean;
  onToggleCollapse: () => void;
  onPickStarter?: (starter: DrugStarter) => void;
}

type PickerType = 'condition' | 'target' | 'effect' | 'avoid' | 'prefer' | null;

export function GoalBuilder({ goal, onChange, goalCheck, collapsed, onToggleCollapse, onPickStarter }: Props) {
  const [openPicker, setOpenPicker] = useState<PickerType>(null);
  const [autoLoading, setAutoLoading] = useState(false);

  // When user adds a condition, auto-suggest avoid/prefer
  async function addCondition(condition: string) {
    setOpenPicker(null);
    const newGoal = { ...goal, conditions: [...new Set([...goal.conditions, condition])] };
    onChange(newGoal);

    setAutoLoading(true);
    try {
      const defaults = await fetchConditionDefaults(condition);
      // Merge auto-suggested avoid/prefer (don't duplicate existing)
      const mergedAvoid = [...new Set([...newGoal.avoid, ...(defaults.avoid || [])])];
      const mergedPrefer = [...new Set([...newGoal.prefer, ...(defaults.prefer || [])])];
      onChange({ ...newGoal, avoid: mergedAvoid, prefer: mergedPrefer });
    } finally {
      setAutoLoading(false);
    }
  }

  function addItem(field: 'targets' | 'effects' | 'avoid' | 'prefer', value: string) {
    setOpenPicker(null);
    const list = goal[field];
    if (list.includes(value)) return;
    onChange({ ...goal, [field]: [...list, value] });
  }

  function removeItem(field: 'conditions' | 'targets' | 'effects' | 'avoid' | 'prefer', value: string) {
    onChange({ ...goal, [field]: goal[field].filter((v) => v !== value) });
  }

  function setStartFrom(s: StartFrom) {
    onChange({ ...goal, startFrom: s });
  }

  // Goal status icons row
  const statusIcons = goalCheck && goalCheck.total > 0 ? (
    <span className="flex items-center gap-0.5 text-[10px] font-mono">
      {goalCheck.items.filter(i => i.status !== 'indeterminate').map((item, i) => (
        <span
          key={i}
          title={`${item.label}: ${item.status}`}
          className={item.status === 'pass' ? 'text-blue-600' : 'text-orange-500'}
        >
          {item.status === 'pass' ? '\u2713' : '\u2717'}
        </span>
      ))}
    </span>
  ) : null;

  if (collapsed) {
    return (
      <div className="border-b border-gray-200 bg-gray-50 px-4 py-2 flex items-center gap-3">
        <button
          onClick={onToggleCollapse}
          className="flex items-center gap-2 text-xs font-medium text-gray-600 hover:text-gray-900"
          aria-label="Expand goal builder"
        >
          <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 8.25l-7.5 7.5-7.5-7.5" />
          </svg>
          Goal {goalCheck ? `· ${goalCheck.satisfied}/${goalCheck.total}` : ''}
        </button>
        {statusIcons}
        <span className="text-xs text-gray-400 truncate flex-1">
          {[
            ...goal.conditions.slice(0, 2),
            ...goal.targets.slice(0, 1),
            ...goal.effects.slice(0, 1),
          ].join(' · ') || 'No goal set'}
        </span>
      </div>
    );
  }

  const ChipRow = ({
    label,
    items,
    field,
    pickerType,
    presets,
    color = 'gray',
  }: {
    label: string;
    items: string[];
    field: 'conditions' | 'targets' | 'effects' | 'avoid' | 'prefer';
    pickerType: PickerType;
    presets: string[];
    color?: 'gray' | 'blue' | 'orange' | 'amber';
  }) => {
    const colorClasses = {
      gray: 'bg-gray-100 text-gray-700 border-gray-200',
      blue: 'bg-blue-50 text-blue-700 border-blue-200',
      orange: 'bg-orange-50 text-orange-700 border-orange-200',
      amber: 'bg-amber-50 text-amber-700 border-amber-200',
    }[color];
    return (
      <div className="flex items-start gap-2 py-1">
        <span className="text-[10px] font-mono uppercase tracking-wider text-gray-400 w-16 mt-1.5 shrink-0">
          {label}
        </span>
        <div className="flex flex-wrap gap-1.5 flex-1 relative">
          {items.map((item) => (
            <span
              key={item}
              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs border ${colorClasses}`}
            >
              {item}
              <button
                onClick={() => removeItem(field, item)}
                className="hover:text-red-500 -mr-0.5"
                aria-label={`Remove ${item}`}
              >
                <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </span>
          ))}
          <button
            onClick={() => setOpenPicker(openPicker === pickerType ? null : pickerType)}
            className="text-xs text-gray-400 hover:text-gray-700 px-1.5 py-0.5 rounded border border-dashed border-gray-300 hover:border-gray-400"
          >
            + Add
          </button>
          {openPicker === pickerType && (
            <GoalChipPicker
              presets={presets}
              onPick={(value) => {
                if (field === 'conditions') addCondition(value);
                else addItem(field, value);
              }}
              onClose={() => setOpenPicker(null)}
            />
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="border-b border-gray-200 bg-gray-50 px-4 py-3">
      {/* Header */}
      <div className="flex items-center justify-between mb-2">
        <button
          onClick={onToggleCollapse}
          className="flex items-center gap-2 text-xs font-medium text-gray-700 hover:text-gray-900"
          aria-label="Collapse goal builder"
        >
          <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 15.75l7.5-7.5 7.5 7.5" />
          </svg>
          <span className="font-semibold">Design Goal</span>
          {goalCheck && goalCheck.total > 0 && (
            <span className="text-gray-500">· {goalCheck.satisfied}/{goalCheck.total} satisfied</span>
          )}
        </button>
        {statusIcons}
        {autoLoading && (
          <span className="text-[10px] text-gray-400 italic">Loading defaults...</span>
        )}
      </div>

      {/* Patient context */}
      {goal.patientId && (
        <div className="mb-2 text-xs text-blue-700 bg-blue-50 border border-blue-200 rounded-md px-2 py-1 inline-flex items-center gap-1.5">
          <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0z" />
          </svg>
          {goal.patientName || 'Patient context'}
        </div>
      )}

      {/* Chip rows */}
      <ChipRow label="Condition" items={goal.conditions} field="conditions" pickerType="condition" presets={[]} color="amber" />
      <ChipRow label="Target" items={goal.targets} field="targets" pickerType="target" presets={['TP53', 'BRCA1', 'BRCA2', 'EGFR', 'KRAS', 'BRAF']} color="blue" />
      <ChipRow label="Effect" items={goal.effects} field="effects" pickerType="effect" presets={EFFECT_PRESETS} />
      <ChipRow label="Avoid" items={goal.avoid} field="avoid" pickerType="avoid" presets={AVOID_PRESETS} color="orange" />
      <ChipRow label="Prefer" items={goal.prefer} field="prefer" pickerType="prefer" presets={PREFER_PRESETS} color="blue" />

      {/* Start from radio */}
      <div className="flex items-center gap-2 mt-2 pt-2 border-t border-gray-200">
        <span className="text-[10px] font-mono uppercase tracking-wider text-gray-400 w-16">Start</span>
        <div className="flex gap-1">
          {(['sketch', 'known_drug', 'generate'] as StartFrom[]).map((s) => (
            <button
              key={s}
              onClick={() => setStartFrom(s)}
              className={`px-2 py-0.5 rounded text-xs ${
                goal.startFrom === s
                  ? 'bg-blue-100 text-blue-700 border border-blue-300'
                  : 'border border-gray-200 text-gray-500 hover:bg-gray-100'
              }`}
            >
              {s === 'known_drug' ? 'Known drug' : s.charAt(0).toUpperCase() + s.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {/* Drug starter carousel — only when user chose 'Known drug' */}
      {goal.startFrom === 'known_drug' && onPickStarter && (
        <StarterCarousel goal={goal} onPick={onPickStarter} />
      )}
    </div>
  );
}
