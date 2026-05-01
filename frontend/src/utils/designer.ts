// Designer IDE — pure helper functions (no side effects, fully testable)

import type { DesignGoal, Iteration, IterationScores, GoalCheck, GoalCheckItem, GoalCheckStatus } from '../types/designer';

// ─── Preset chip options for the Goal Builder ──────────────────────────────────

export const EFFECT_PRESETS: string[] = [
  'Pain relief',
  'Anti-inflammatory',
  'Antidepressant',
  'Anxiolytic',
  'Antibiotic',
  'Antiviral',
  'Antifungal',
  'Anticancer',
  'Antihypertensive',
  'Anticoagulant',
  'Antihistamine',
  'Bronchodilator',
  'Sedative',
  'Stimulant',
];

export const AVOID_PRESETS: string[] = [
  'hERG inhibition',
  'AMES mutagenicity',
  'DILI risk',
  'Carcinogenicity',
  'BBB penetration',
  'CYP3A4 inhibition',
  'CYP2D6 inhibition',
  'NSAIDs',
  'Fluoroquinolones',
  'Sulfonamides',
  'Barbiturates',
];

export const PREFER_PRESETS: string[] = [
  'Lipinski compliance',
  'Oral bioavailability',
  'BBB penetrant',
  'BBB non-penetrant',
  'MW < 500',
  'High solubility',
  'Long half-life',
  'Once-daily dosing',
];

// ─── Composite score (mirrors backend formula in mol_designer.py) ──────────────

export function computeComposite(scores: Partial<IterationScores>): number {
  const ba = scores.binding_affinity ?? -6.0;
  const bindingNorm = Math.max(0, Math.min(1, (ba - -4) / (-12 - -4)));
  const qedNorm = scores.qed ?? 0;
  const herg = scores.herg ?? 1;
  const ames = scores.ames ?? 1;
  const dili = scores.dili ?? 1;
  const tox = [
    herg < 0.5 ? 1 : 0,
    ames < 0.5 ? 1 : 0,
    dili < 0.5 ? 1 : 0,
  ];
  const safetyNorm = tox.reduce((a, b) => a + b, 0) / tox.length;
  return Math.round((0.4 * bindingNorm + 0.3 * qedNorm + 0.3 * safetyNorm) * 10000) / 10000;
}

// ─── Goal satisfaction rules ───────────────────────────────────────────────────

interface GoalRule {
  key: string;
  label: string;
  check: (scores: IterationScores) => GoalCheckStatus;
}

const AVOID_RULES: Record<string, GoalRule> = {
  'hERG inhibition': {
    key: 'avoid:herg',
    label: 'No hERG',
    check: (s) => s.herg == null ? 'indeterminate' : s.herg < 0.5 ? 'pass' : 'fail',
  },
  'AMES mutagenicity': {
    key: 'avoid:ames',
    label: 'No AMES',
    check: (s) => s.ames == null ? 'indeterminate' : s.ames < 0.5 ? 'pass' : 'fail',
  },
  'DILI risk': {
    key: 'avoid:dili',
    label: 'No DILI',
    check: (s) => s.dili == null ? 'indeterminate' : s.dili < 0.5 ? 'pass' : 'fail',
  },
  'BBB penetration': {
    key: 'avoid:bbb',
    label: 'BBB-',
    check: (s) => s.bbb_penetration == null ? 'indeterminate' : s.bbb_penetration < 0.3 ? 'pass' : 'fail',
  },
};

const PREFER_RULES: Record<string, GoalRule> = {
  'Lipinski compliance': {
    key: 'prefer:lipinski',
    label: 'Lipinski',
    check: (s) => s.lipinski ? 'pass' : 'fail',
  },
  'Oral bioavailability': {
    key: 'prefer:oral',
    label: 'Oral',
    check: (s) => s.bioavailability == null ? 'indeterminate' : s.bioavailability > 0.5 ? 'pass' : 'fail',
  },
  'BBB penetrant': {
    key: 'prefer:bbb+',
    label: 'BBB+',
    check: (s) => s.bbb_penetration == null ? 'indeterminate' : s.bbb_penetration > 0.5 ? 'pass' : 'fail',
  },
  'BBB non-penetrant': {
    key: 'prefer:bbb-',
    label: 'BBB-',
    check: (s) => s.bbb_penetration == null ? 'indeterminate' : s.bbb_penetration < 0.3 ? 'pass' : 'fail',
  },
  'MW < 500': {
    key: 'prefer:mw',
    label: 'MW<500',
    check: (s) => s.mol_weight < 500 ? 'pass' : 'fail',
  },
};

// Targets are checked via binding affinity (single threshold)
function checkTarget(_target: string, scores: IterationScores): GoalCheckStatus {
  if (scores.binding_affinity == null) return 'indeterminate';
  return scores.binding_affinity < -7.0 ? 'pass' : 'fail';
}

export function computeGoalCheck(goal: DesignGoal, scores: IterationScores): GoalCheck {
  const items: GoalCheckItem[] = [];

  // Targets
  for (const target of goal.targets) {
    items.push({
      key: `target:${target}`,
      label: target,
      status: checkTarget(target, scores),
    });
  }

  // Avoid
  for (const item of goal.avoid) {
    const rule = AVOID_RULES[item];
    if (rule) {
      items.push({ key: rule.key, label: rule.label, status: rule.check(scores) });
    } else {
      items.push({ key: `avoid:${item}`, label: item, status: 'indeterminate' });
    }
  }

  // Prefer
  for (const item of goal.prefer) {
    const rule = PREFER_RULES[item];
    if (rule) {
      items.push({ key: rule.key, label: rule.label, status: rule.check(scores) });
    } else {
      items.push({ key: `prefer:${item}`, label: item, status: 'indeterminate' });
    }
  }

  const determinate = items.filter(i => i.status !== 'indeterminate');
  const satisfied = determinate.filter(i => i.status === 'pass').length;
  const total = determinate.length;
  return { satisfied, total, items };
}

// ─── Slash command parser ──────────────────────────────────────────────────────

export interface SlashCommand {
  command: string;
  args: string;
}

export function parseSlashCommand(input: string): SlashCommand | null {
  const trimmed = input.trim();
  if (!trimmed.startsWith('/')) return null;
  const space = trimmed.indexOf(' ');
  if (space === -1) {
    return { command: trimmed.slice(1).toLowerCase(), args: '' };
  }
  return {
    command: trimmed.slice(1, space).toLowerCase(),
    args: trimmed.slice(space + 1).trim(),
  };
}

export const KNOWN_COMMANDS = ['score', 'iterate', 'admet', 'dock', 'save', 'generate', 'clear', 'revert', 'explain'] as const;

// ─── Iteration helpers ─────────────────────────────────────────────────────────

export function computeScoreDelta(
  current: Iteration,
  previous: Iteration | null
): { delta: number; direction: 'up' | 'down' | 'flat' } {
  if (!previous) return { delta: 0, direction: 'flat' };
  const delta = current.scores.composite - previous.scores.composite;
  const direction = Math.abs(delta) < 0.005 ? 'flat' : delta > 0 ? 'up' : 'down';
  return { delta: Math.round(delta * 10000) / 10000, direction };
}

export function findBestIteration(iterations: Iteration[]): Iteration | null {
  if (iterations.length === 0) return null;
  return iterations.reduce((best, cur) =>
    cur.scores.composite > best.scores.composite ? cur : best
  );
}

// Apply 100-iteration cap with starred protection
export function evictOldIterations(iterations: Iteration[], cap = 100): Iteration[] {
  if (iterations.length <= cap) return iterations;
  // Keep all starred + most recent unstarred up to cap
  const starred = iterations.filter(i => i.starred);
  const unstarred = iterations.filter(i => !i.starred);
  unstarred.sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
  const keepCount = Math.max(0, cap - starred.length);
  const keptUnstarred = unstarred.slice(0, keepCount);
  // Re-sort by original order
  const allIds = new Set([...starred.map(i => i.id), ...keptUnstarred.map(i => i.id)]);
  return iterations.filter(i => allIds.has(i.id));
}

// Truncate iterations created after a given timestamp (used when editing messages)
export function truncateIterationsAfter(iterations: Iteration[], timestamp: string): Iteration[] {
  const cutoff = new Date(timestamp).getTime();
  return iterations.filter(i => new Date(i.timestamp).getTime() <= cutoff);
}
