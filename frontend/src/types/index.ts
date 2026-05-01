export interface PipelineJob {
  job_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  current_layer: number;
  current_step: string;
  gene: string;
  variant: string;
  error: string | null;
  created_at: string;
}

export interface SSEEvent {
  layer: number;
  step: string;
  message: string;
  data: Record<string, any> | null;
}

export interface MutationImpact {
  position: number;
  wt_residue: string;
  mutant_residue: string;
  severity: 'conservative' | 'non-conservative' | 'radical';
  nearby_residues: Array<{
    chain: string;
    position: number;
    residue: string;
    distance_angstrom: number;
  }>;
  solvent_accessible?: boolean;
  secondary_structure?: string;
}

export interface PocketData {
  pocket_id: number;
  center: [number, number, number];
  radius: number;
  druggability: number;
  distance_to_mutation: number;
}

export interface ADMETProfile {
  bioavailability: number;
  caco2_permeability: number;
  hia: number;
  pgp_substrate: number;
  bbb_penetration: number;
  ppbr: number;
  vdss: number;
  cyp2d6_inhibitor: number;
  cyp3a4_inhibitor: number;
  cyp2c9_inhibitor: number;
  clearance_hepatocyte: number;
  half_life: number;
  herg_inhibitor: number;
  ames_mutagenicity: number;
  dili_risk: number;
  ld50: number;
  clinical_toxicity: number;
  skin_reaction: number;
  carcinogenicity: number;
  solubility: number;
  lipophilicity: number;
}

export interface Selectivity {
  wt_affinity: number | null;
  mutant_affinity: number | null;
  selectivity: number | null;
  delta_g: number | null;
}

export interface VariantAnalysis {
  gene: string;
  variant: string;
  uniprot_id: string | null;
  pathogenicity_score: number | null;
  clinical_significance: string | null;
  population_frequency: number | null;
  details: Record<string, any> | null;
  mutation_impact?: MutationImpact;
  pocket?: PocketData;
}

export interface Molecule {
  id?: string;
  smiles: string;
  name: string;
  mol_weight: number;
  logp: number;
  hbd: number;
  hba: number;
  qed_score: number;
  sa_score: number;
  lipinski_pass: boolean;
  binding_affinity: number;
  admet_profile?: ADMETProfile | null;
  selectivity?: Selectivity;
  tpsa?: number;
  rotatable_bonds?: number;
  rank: number;
  sdf_data?: string | null;
  composite_score?: number;
  safety?: Record<string, number>;
  mechanism_hypothesis?: string;
}

export type Role = 'clinician' | 'researcher' | 'biotech';

export interface StoredRun {
  id: string;
  jobId: string;
  gene: string;
  variant: string;
  createdAt: string;
  status: 'running' | 'completed' | 'failed';
  notes?: string;
  tags?: string[];
  molecules?: Molecule[];
}
