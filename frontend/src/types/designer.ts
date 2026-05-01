// Designer IDE — shared types

export type StartFrom = 'sketch' | 'known_drug' | 'generate';

export interface DesignGoal {
  patientId?: string;
  patientName?: string;
  conditions: string[];
  targets: string[];
  effects: string[];
  avoid: string[];
  prefer: string[];
  startFrom: StartFrom;
}

export const EMPTY_GOAL: DesignGoal = {
  conditions: [],
  targets: [],
  effects: [],
  avoid: [],
  prefer: [],
  startFrom: 'sketch',
};

export interface IterationScores {
  composite: number;
  qed: number;
  sa: number;
  mol_weight: number;
  logp: number;
  lipinski: boolean;
  binding_affinity?: number;
  herg?: number;
  ames?: number;
  dili?: number;
  bioavailability?: number;
  bbb_penetration?: number;
}

export type IterationSource = 'start' | 'mol2mol' | 'user' | 'generate' | 'paste' | 'revert';

export interface Iteration {
  id: string;
  parent_id: string | null;
  smiles: string;
  canonical_smiles?: string;
  source: IterationSource;
  change_description: string;
  scores: IterationScores;
  goal_check?: GoalCheck;
  starred: boolean;
  timestamp: string;
}

export type GoalCheckStatus = 'pass' | 'fail' | 'indeterminate';

export interface GoalCheckItem {
  key: string;
  label: string;
  status: GoalCheckStatus;
}

export interface GoalCheck {
  satisfied: number;
  total: number;     // total = pass + fail (excludes indeterminate)
  items: GoalCheckItem[];
}
