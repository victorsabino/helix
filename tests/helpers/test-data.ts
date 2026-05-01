/**
 * Helix Precision Medicine Platform — Comprehensive Test Data
 *
 * All SMILES are valid RDKit-parseable strings.
 * All pharmacogenomic data aligns with CPIC guidelines.
 * All ClinVar entries use real classifications and accessions.
 */

// ─────────────────────────────────────────────────────────────────────────────
// 1. PHARMACOGENOMIC INTERACTIONS (CPIC guideline-backed)
// ─────────────────────────────────────────────────────────────────────────────

export interface PGxTestCase {
  gene: string;
  drug: string;
  drugSmiles: string;
  cpicLevel: 'A' | 'A/B' | 'B' | 'B/C' | 'C' | 'C/D';
  phenotype: string;
  recommendation: string;
  actionCategory: 'contraindication' | 'dose_adjustment' | 'alternative_therapy' | 'no_action';
  query: string;
  expectedKeywords: string[];
  description: string;
}

export const PGX_INTERACTIONS: PGxTestCase[] = [
  {
    gene: 'CYP2D6',
    drug: 'Codeine',
    drugSmiles: 'COc1ccc2C[C@@H]3[C@@H]4CC=C[C@H]5Oc1c2[C@@]45CCN3C',
    cpicLevel: 'A',
    phenotype: 'CYP2D6 Poor Metabolizer',
    recommendation: 'Avoid codeine. Use alternative analgesic (not tramadol or hydrocodone). Codeine is a prodrug requiring CYP2D6 for conversion to morphine — PMs get no analgesic effect and risk toxicity.',
    actionCategory: 'contraindication',
    query: 'CYP2D6 + codeine',
    expectedKeywords: ['CYP2D6', 'codeine', 'metabolizer', 'avoid'],
    description: 'Poor metabolizers cannot convert codeine to morphine — use alternative analgesic',
  },
  {
    gene: 'CYP2C19',
    drug: 'Clopidogrel',
    drugSmiles: 'COC(=O)[C@H](c1ccccc1Cl)N1CCc2sccc2C1',
    cpicLevel: 'A',
    phenotype: 'CYP2C19 Poor Metabolizer',
    recommendation: 'Avoid clopidogrel. Use prasugrel or ticagrelor instead. CYP2C19 PMs cannot form the active thiol metabolite, resulting in inadequate platelet inhibition and increased cardiovascular event risk.',
    actionCategory: 'alternative_therapy',
    query: 'CYP2C19 + clopidogrel',
    expectedKeywords: ['CYP2C19', 'clopidogrel', 'prasugrel', 'ticagrelor'],
    description: 'Poor metabolizers have reduced antiplatelet effect — use prasugrel or ticagrelor',
  },
  {
    gene: 'HLA-B',
    drug: 'Abacavir',
    drugSmiles: 'Nc1nc(NC2CC2)c2ncn([C@@H]3C=C[C@@H](CO)O3)c2n1',
    cpicLevel: 'A',
    phenotype: 'HLA-B*57:01 positive',
    recommendation: 'Do NOT prescribe abacavir. HLA-B*57:01 carriers have ~50% risk of hypersensitivity reaction (fever, rash, GI, respiratory) which can be fatal on rechallenge.',
    actionCategory: 'contraindication',
    query: 'HLA-B + abacavir',
    expectedKeywords: ['HLA-B', 'abacavir', '57:01', 'hypersensitivity'],
    description: 'HLA-B*57:01 carriers at high risk of hypersensitivity — contraindicated',
  },
  {
    gene: 'TPMT',
    drug: 'Azathioprine',
    drugSmiles: 'Cn1cnc([N+](=O)[O-])c1Sc1ncnc2[nH]cnc12',
    cpicLevel: 'A',
    phenotype: 'TPMT Poor Metabolizer',
    recommendation: 'Reduce dose to 10% of standard. Consider alternative agent. TPMT PMs accumulate thioguanine nucleotides causing severe myelosuppression.',
    actionCategory: 'dose_adjustment',
    query: 'TPMT + azathioprine',
    expectedKeywords: ['TPMT', 'azathioprine', 'myelosuppression', 'dose'],
    description: 'Poor metabolizers at risk of fatal myelosuppression — reduce dose or use alternative',
  },
  {
    gene: 'CYP2C9',
    drug: 'Warfarin',
    drugSmiles: 'CC(=O)CC(c1ccccc1)c1c(O)c2ccccc2oc1=O',
    cpicLevel: 'A',
    phenotype: 'CYP2C9 Poor Metabolizer (*3/*3)',
    recommendation: 'Reduce initial dose by 50-80% based on CPIC/DPWG algorithm. CYP2C9 PMs have greatly reduced S-warfarin clearance — use pharmacogenomic dosing calculator with VKORC1 genotype.',
    actionCategory: 'dose_adjustment',
    query: 'CYP2C9 + warfarin',
    expectedKeywords: ['CYP2C9', 'warfarin', 'dose'],
    description: 'Dose reduction needed for CYP2C9 poor metabolizers',
  },
  {
    gene: 'DPYD',
    drug: 'Fluorouracil',
    drugSmiles: 'O=c1[nH]cc(F)c(=O)[nH]1',
    cpicLevel: 'A',
    phenotype: 'DPYD Poor Metabolizer (DPYD*2A homozygous)',
    recommendation: 'Avoid fluorouracil and capecitabine. DPYD deficiency causes life-threatening toxicity (severe mucositis, myelosuppression, neurotoxicity). Use alternative chemotherapy.',
    actionCategory: 'contraindication',
    query: 'DPYD + fluorouracil',
    expectedKeywords: ['DPYD', 'fluorouracil', 'avoid', 'toxicity'],
    description: 'DPYD-deficient patients face life-threatening toxicity — contraindicated',
  },
  {
    gene: 'SLCO1B1',
    drug: 'Simvastatin',
    drugSmiles: 'CCC(C)(C)C(=O)O[C@H]1C[C@@H](O)C=C2C=C[C@H](C)[C@H](CC[C@@H](O)CC(O)CC(=O)O)[C@@H]21',
    cpicLevel: 'A',
    phenotype: 'SLCO1B1 521TC or 521CC (rs4149056)',
    recommendation: 'For 521CC: avoid simvastatin, use alternative statin. For 521TC: limit to 20 mg/day. Reduced hepatic uptake leads to elevated systemic statin exposure and myopathy risk.',
    actionCategory: 'dose_adjustment',
    query: 'SLCO1B1 + simvastatin',
    expectedKeywords: ['SLCO1B1', 'simvastatin', 'myopathy'],
    description: 'Increased myopathy risk with decreased function — lower dose or alternative statin',
  },
  {
    gene: 'CYP2D6',
    drug: 'Tamoxifen',
    drugSmiles: 'CCC(=C(c1ccccc1)c1ccc(OCCN(C)C)cc1)c1ccccc1',
    cpicLevel: 'A',
    phenotype: 'CYP2D6 Ultrarapid Metabolizer',
    recommendation: 'Standard dosing is appropriate. Ultrarapid metabolizers may have increased endoxifen formation. No dose change needed per CPIC — normal-to-increased efficacy expected.',
    actionCategory: 'no_action',
    query: 'CYP2D6 + tamoxifen ultrarapid',
    expectedKeywords: ['CYP2D6', 'tamoxifen', 'endoxifen'],
    description: 'Ultrarapid metabolizers — no action needed, standard dosing appropriate',
  },
  {
    gene: 'HLA-A',
    drug: 'Carbamazepine',
    drugSmiles: 'NC(=O)N1c2ccccc2C=Cc2ccccc21',
    cpicLevel: 'A',
    phenotype: 'HLA-A*31:01 positive',
    recommendation: 'Avoid carbamazepine if alternative agents available. HLA-A*31:01 carriers have elevated risk of SJS/TEN, DRESS, and maculopapular exanthema.',
    actionCategory: 'alternative_therapy',
    query: 'HLA-A + carbamazepine',
    expectedKeywords: ['HLA-A', 'carbamazepine', 'SJS', 'alternative'],
    description: 'HLA-A*31:01 carriers at risk of severe cutaneous reactions — use alternative',
  },
  {
    gene: 'CYP3A5',
    drug: 'Tacrolimus',
    drugSmiles: 'C=CC[C@@H]1C[C@H](OC)C(=O)[C@H](CC=O)[C@@H](O)CC(=O)[C@H](C)/C=C(\\C)[C@@H](OC)[C@H](OC(=O)[C@@H](C)CC(=O)/C=C/[C@@H]1OC)C(C)C',
    cpicLevel: 'A',
    phenotype: 'CYP3A5 Extensive Metabolizer (*1/*1)',
    recommendation: 'Increase starting dose by 1.5-2x (0.3 mg/kg/day). CYP3A5 expressers rapidly metabolize tacrolimus and are at risk of subtherapeutic trough levels and transplant rejection.',
    actionCategory: 'dose_adjustment',
    query: 'CYP3A5 + tacrolimus',
    expectedKeywords: ['CYP3A5', 'tacrolimus', 'dose', 'increase'],
    description: 'CYP3A5 expressers need higher starting dose to reach therapeutic levels',
  },
];

// ─────────────────────────────────────────────────────────────────────────────
// 2. PATHOGENIC GENETIC VARIANTS (ClinVar-validated)
// ─────────────────────────────────────────────────────────────────────────────

export interface VariantTestCase {
  gene: string;
  variant: string;
  hgvsCoding: string;
  rsId: string | null;
  uniprotId: string;
  hasPDB: boolean;
  pdbId: string | null;
  alphafoldId: string;
  clinvarClassification: 'Pathogenic' | 'Likely pathogenic' | 'Pathogenic/Likely pathogenic';
  condition: string;
  description: string;
}

export const PATHOGENIC_VARIANTS: VariantTestCase[] = [
  {
    gene: 'BRCA1',
    variant: 'p.Cys61Gly',
    hgvsCoding: 'NM_007294.4:c.181T>G',
    rsId: 'rs28897672',
    uniprotId: 'P38398',
    hasPDB: true,
    pdbId: '1JM7',
    alphafoldId: 'AF-P38398-F1',
    clinvarClassification: 'Pathogenic',
    condition: 'Hereditary breast and ovarian cancer syndrome',
    description: 'RING domain mutation disrupting BARD1 interaction. Well-characterized loss-of-function variant in the zinc-binding RING finger.',
  },
  {
    gene: 'TP53',
    variant: 'p.Arg175His',
    hgvsCoding: 'NM_000546.6:c.524G>A',
    rsId: 'rs28934578',
    uniprotId: 'P04637',
    hasPDB: true,
    pdbId: '2XWR',
    alphafoldId: 'AF-P04637-F1',
    clinvarClassification: 'Pathogenic',
    condition: 'Li-Fraumeni syndrome; Somatic driver in >30 cancer types',
    description: 'Most frequent TP53 hotspot mutation. Structural mutant — disrupts zinc coordination in the DNA-binding domain, causing global misfolding and gain-of-function oncogenic activity.',
  },
  {
    gene: 'CFTR',
    variant: 'p.Phe508del',
    hgvsCoding: 'NM_000492.4:c.1521_1523del',
    rsId: 'rs113993960',
    uniprotId: 'P13569',
    hasPDB: true,
    pdbId: '5UAK',
    alphafoldId: 'AF-P13569-F1',
    clinvarClassification: 'Pathogenic',
    condition: 'Cystic fibrosis',
    description: 'Most common CF mutation (~70% of alleles worldwide). Causes NBD1 misfolding, ER retention, and proteasomal degradation. Target of elexacaftor/tezacaftor/ivacaftor (Trikafta).',
  },
  {
    gene: 'EGFR',
    variant: 'p.Leu858Arg',
    hgvsCoding: 'NM_005228.5:c.2573T>G',
    rsId: 'rs121434568',
    uniprotId: 'P00533',
    hasPDB: true,
    pdbId: '2ITY',
    alphafoldId: 'AF-P00533-F1',
    clinvarClassification: 'Pathogenic',
    condition: 'Non-small cell lung cancer (somatic driver)',
    description: 'Activating kinase domain mutation. Sensitizes to erlotinib/gefitinib/osimertinib. Stabilizes the active conformation of the kinase.',
  },
  {
    gene: 'BRAF',
    variant: 'p.Val600Glu',
    hgvsCoding: 'NM_004333.6:c.1799T>A',
    rsId: 'rs113488022',
    uniprotId: 'P15056',
    hasPDB: true,
    pdbId: '4MNE',
    alphafoldId: 'AF-P15056-F1',
    clinvarClassification: 'Pathogenic',
    condition: 'Melanoma, colorectal cancer, thyroid carcinoma (somatic driver)',
    description: 'Most common BRAF mutation (~90% of BRAF-mutant melanomas). Constitutively activates the MAPK/ERK pathway. Target of vemurafenib, dabrafenib, encorafenib.',
  },
];

// ─────────────────────────────────────────────────────────────────────────────
// 3. DRUG MOLECULES WITH PROPERTIES
// ─────────────────────────────────────────────────────────────────────────────

export interface DrugTestCase {
  name: string;
  smiles: string;
  expectedMW: [number, number];
  expectedLogP: [number, number];
  expectedHBD: number;
  expectedHBA: number;
  lipinski: boolean;
  safetyFlags: {
    hERG: 'safe' | 'caution' | 'blocker';
    ames: 'negative' | 'positive' | 'equivocal';
    hepatotoxicity: 'low' | 'moderate' | 'high';
  };
  knownConcerns: string[];
  description: string;
}

export const KNOWN_DRUGS: DrugTestCase[] = [
  {
    name: 'Aspirin',
    smiles: 'CC(=O)Oc1ccccc1C(=O)O',
    expectedMW: [178, 182],
    expectedLogP: [1.0, 1.6],
    expectedHBD: 1,
    expectedHBA: 4,
    lipinski: true,
    safetyFlags: { hERG: 'safe', ames: 'negative', hepatotoxicity: 'low' },
    knownConcerns: ['GI bleeding at chronic high doses'],
    description: 'COX inhibitor — irreversible COX-1 acetylation',
  },
  {
    name: 'Ibuprofen',
    smiles: 'CC(C)Cc1ccc(C(C)C(=O)O)cc1',
    expectedMW: [204, 208],
    expectedLogP: [3.5, 4.2],
    expectedHBD: 1,
    expectedHBA: 2,
    lipinski: true,
    safetyFlags: { hERG: 'safe', ames: 'negative', hepatotoxicity: 'low' },
    knownConcerns: ['cardiovascular risk with chronic use'],
    description: 'Reversible COX inhibitor, propionic acid NSAID',
  },
  {
    name: 'Caffeine',
    smiles: 'Cn1c(=O)c2c(ncn2C)n(C)c1=O',
    expectedMW: [192, 196],
    expectedLogP: [-0.5, 0.2],
    expectedHBD: 0,
    expectedHBA: 6,
    lipinski: true,
    safetyFlags: { hERG: 'safe', ames: 'negative', hepatotoxicity: 'low' },
    knownConcerns: ['CYP1A2 substrate'],
    description: 'Adenosine receptor antagonist, xanthine derivative',
  },
  {
    name: 'Metformin',
    smiles: 'CN(C)C(=N)NC(=N)N',
    expectedMW: [127, 131],
    expectedLogP: [-1.8, -0.5],
    expectedHBD: 3,
    expectedHBA: 5,
    lipinski: true,
    safetyFlags: { hERG: 'safe', ames: 'negative', hepatotoxicity: 'low' },
    knownConcerns: ['lactic acidosis in renal impairment'],
    description: 'Biguanide antidiabetic, AMPK activator',
  },
  {
    name: 'Omeprazole',
    smiles: 'COc1ccc2[nH]c(S(=O)Cc3ncc(C)c(OC)c3C)nc2c1',
    expectedMW: [343, 347],
    expectedLogP: [2.0, 2.8],
    expectedHBD: 1,
    expectedHBA: 6,
    lipinski: true,
    safetyFlags: { hERG: 'safe', ames: 'negative', hepatotoxicity: 'low' },
    knownConcerns: ['CYP2C19 substrate', 'long-term Mg/B12 depletion'],
    description: 'Proton pump inhibitor, benzimidazole sulfinyl',
  },
  {
    name: 'Atorvastatin',
    smiles: 'CC(C)c1n(CC[C@@H](O)C[C@@H](O)CC(=O)O)c(c2ccc(F)cc2)c(c1c1ccccc1)C(=O)Nc1ccccc1',
    expectedMW: [556, 560],
    expectedLogP: [4.5, 5.5],
    expectedHBD: 4,
    expectedHBA: 7,
    lipinski: false,
    safetyFlags: { hERG: 'safe', ames: 'negative', hepatotoxicity: 'moderate' },
    knownConcerns: ['MW >500 Lipinski violation', 'rhabdomyolysis with CYP3A4 inhibitors'],
    description: 'HMG-CoA reductase inhibitor — MW violates Lipinski',
  },
  {
    name: 'Doxorubicin',
    smiles: 'COc1cccc2c1C(=O)c1c(O)c3C[C@](O)(C[C@@H](O[C@H]4C[C@H](N)[C@H](O)[C@H]4O)c3c(O)c1C2=O)C(=O)CO',
    expectedMW: [541, 545],
    expectedLogP: [0.5, 1.8],
    expectedHBD: 7,
    expectedHBA: 12,
    lipinski: false,
    safetyFlags: { hERG: 'caution', ames: 'positive', hepatotoxicity: 'high' },
    knownConcerns: ['cumulative cardiotoxicity', 'AMES positive mutagen', 'multiple Lipinski violations'],
    description: 'DNA intercalator anthracycline — fails Lipinski on HBD, HBA, and MW',
  },
  {
    name: 'Sildenafil',
    smiles: 'CCCc1nn(C)c2c1nc(nc2OCC)-c1cc(ccc1OCC)S(=O)(=O)N1CCN(C)CC1',
    expectedMW: [472, 476],
    expectedLogP: [1.5, 2.8],
    expectedHBD: 1,
    expectedHBA: 8,
    lipinski: true,
    safetyFlags: { hERG: 'caution', ames: 'negative', hepatotoxicity: 'low' },
    knownConcerns: ['moderate hERG (IC50 ~30 uM)', 'contraindicated with nitrates'],
    description: 'PDE5 inhibitor, pyrazolopyrimidinone',
  },
  {
    name: 'Acetaminophen',
    smiles: 'CC(=O)Nc1ccc(O)cc1',
    expectedMW: [149, 153],
    expectedLogP: [0.3, 0.9],
    expectedHBD: 2,
    expectedHBA: 3,
    lipinski: true,
    safetyFlags: { hERG: 'safe', ames: 'negative', hepatotoxicity: 'high' },
    knownConcerns: ['fatal hepatotoxicity in overdose via NAPQI (CYP2E1)'],
    description: 'Analgesic/antipyretic — safe at therapeutic doses, narrow therapeutic-to-toxic ratio',
  },
  {
    name: 'Erlotinib',
    smiles: 'COCCOc1cc2ncnc(Nc3cccc(C#C)c3)c2cc1OCCOC',
    expectedMW: [391, 395],
    expectedLogP: [2.5, 3.5],
    expectedHBD: 1,
    expectedHBA: 7,
    lipinski: true,
    safetyFlags: { hERG: 'caution', ames: 'negative', hepatotoxicity: 'moderate' },
    knownConcerns: ['CYP3A4 substrate', 'interstitial lung disease risk'],
    description: 'EGFR TKI — effective in EGFR L858R mutant NSCLC',
  },
];

// ─────────────────────────────────────────────────────────────────────────────
// 4. RETROSYNTHESIS DISCONNECTIONS
// ─────────────────────────────────────────────────────────────────────────────

export interface RetroTestCase {
  name: string;
  smiles: string;
  disconnectionType: string;
  bondToDisconnect: string;
  expectedReactants: { smiles: string; name: string }[];
  reactionType: string;
  expectedReaction: string;
  expectedMinRoutes: number;
  description: string;
}

export const RETRO_CASES: RetroTestCase[] = [
  {
    name: 'Acetaminophen',
    smiles: 'CC(=O)Nc1ccc(O)cc1',
    disconnectionType: 'Amide C-N bond',
    bondToDisconnect: 'N-C(=O) between 4-aminophenol and acetic acid',
    expectedReactants: [
      { smiles: 'Nc1ccc(O)cc1', name: '4-Aminophenol' },
      { smiles: 'CC(=O)Cl', name: 'Acetyl chloride' },
    ],
    reactionType: 'Acylation (amide formation)',
    expectedReaction: 'amide',
    expectedMinRoutes: 1,
    description: 'Classic acylation. Acetic anhydride (CC(=O)OC(C)=O) also works as acylating agent.',
  },
  {
    name: 'Ibuprofen',
    smiles: 'CC(C)Cc1ccc(C(C)C(=O)O)cc1',
    disconnectionType: 'C-C bond (aryl-alkyl)',
    bondToDisconnect: 'Friedel-Crafts acylation at para position',
    expectedReactants: [
      { smiles: 'CC(C)Cc1ccccc1', name: 'Isobutylbenzene' },
      { smiles: 'CC(Cl)C(=O)Cl', name: '2-Chloropropanoyl chloride' },
    ],
    reactionType: 'Friedel-Crafts acylation (BHC process)',
    expectedReaction: 'friedel-crafts',
    expectedMinRoutes: 1,
    description: 'Industrial BHC (Boots-Hoechst-Celanese) process. Green chemistry showcase — 3 steps vs original 6.',
  },
  {
    name: 'Lidocaine',
    smiles: 'CCN(CC)CC(=O)Nc1c(C)cccc1C',
    disconnectionType: 'Amide C-N bond',
    bondToDisconnect: 'N-C(=O) between 2,6-dimethylaniline and chloroacetyl',
    expectedReactants: [
      { smiles: 'Cc1cccc(C)c1N', name: '2,6-Dimethylaniline' },
      { smiles: 'ClCC(=O)Cl', name: 'Chloroacetyl chloride' },
    ],
    reactionType: 'Acylation then amine alkylation (two-step)',
    expectedReaction: 'amide',
    expectedMinRoutes: 1,
    description: 'Step 1: acylation with chloroacetyl chloride. Step 2: SN2 displacement of Cl with diethylamine.',
  },
  {
    name: 'Aspirin',
    smiles: 'CC(=O)Oc1ccccc1C(=O)O',
    disconnectionType: 'Ester O-C(=O) bond',
    bondToDisconnect: 'Ester bond between salicylic acid phenol and acetyl',
    expectedReactants: [
      { smiles: 'OC(=O)c1ccccc1O', name: 'Salicylic acid' },
      { smiles: 'CC(=O)OC(C)=O', name: 'Acetic anhydride' },
    ],
    reactionType: 'Esterification (acetylation of phenol)',
    expectedReaction: 'ester',
    expectedMinRoutes: 1,
    description: 'Textbook esterification. Phosphoric acid catalyst. One of the most-taught reactions in organic chemistry.',
  },
  {
    name: 'Sulfanilamide',
    smiles: 'Nc1ccc(S(N)(=O)=O)cc1',
    disconnectionType: 'Sulfonamide S-N bond',
    bondToDisconnect: 'S-N bond between arylsulfonyl and amine',
    expectedReactants: [
      { smiles: 'Nc1ccc(S(Cl)(=O)=O)cc1', name: '4-Aminobenzenesulfonyl chloride' },
      { smiles: 'N', name: 'Ammonia' },
    ],
    reactionType: 'Sulfonamide formation',
    expectedReaction: 'sulfonamide',
    expectedMinRoutes: 1,
    description: 'Historically significant — first systemic antibacterial (Prontosil metabolite). Route starts from acetanilide with chlorosulfonation.',
  },
];

// ─────────────────────────────────────────────────────────────────────────────
// 5. MOLECULE COMPARISON PAIRS
// ─────────────────────────────────────────────────────────────────────────────

export interface ComparisonPair {
  name: string;
  label: string;
  differentiatingProperty: string;
  moleculeA: { name: string; smiles: string; profile: string; safetyNote: string };
  moleculeB: { name: string; smiles: string; profile: string; safetyNote: string };
  structuralDifference: string;
  keyDifference: string;
}

export const COMPARISON_PAIRS: ComparisonPair[] = [
  {
    name: 'Loratadine vs Terfenadine',
    label: 'hERG liability pair',
    differentiatingProperty: 'hERG channel blockade',
    moleculeA: {
      name: 'Loratadine',
      smiles: 'CCOC(=O)N1CCC(=C2c3ccc(Cl)cc3CCc3cccnc32)CC1',
      profile: 'Safe — non-sedating antihistamine, minimal hERG binding (IC50 >100 uM). No QT prolongation.',
      safetyNote: 'Safe — no hERG liability',
    },
    moleculeB: {
      name: 'Terfenadine',
      smiles: 'OC(CCN1CCC(C(O)(c2ccccc2)c2ccccc2)CC1)(c1ccccc1)c1ccccc1',
      profile: 'hERG BLOCKER — withdrawn from market. Potent hERG block (IC50 ~60 nM) causing QT prolongation and torsades de pointes.',
      safetyNote: 'hERG blocker — withdrawn from market',
    },
    structuralDifference: 'Terfenadine has a bis(diphenyl) carbinol that fits the hERG pore. Loratadine constrains the tricyclic scaffold, preventing hERG binding.',
    keyDifference: 'Terfenadine is a potent hERG blocker (withdrawn); loratadine has no hERG liability',
  },
  {
    name: 'Ibuprofen vs Diclofenac',
    label: 'Hepatotoxicity pair',
    differentiatingProperty: 'Drug-induced liver injury (DILI) risk',
    moleculeA: {
      name: 'Ibuprofen',
      smiles: 'CC(C)Cc1ccc(C(C)C(=O)O)cc1',
      profile: 'Low hepatotoxicity risk. No reactive metabolite formation. DILI extremely rare.',
      safetyNote: 'Low hepatotoxicity risk',
    },
    moleculeB: {
      name: 'Diclofenac',
      smiles: 'OC(=O)Cc1ccccc1Nc1c(Cl)cccc1Cl',
      profile: 'Higher DILI risk. CYP-mediated formation of reactive acyl glucuronide and quinone imine metabolites. Black-box warning in some formulations.',
      safetyNote: 'Higher DILI risk — reactive metabolites',
    },
    structuralDifference: 'Diclofenac has a 2,6-dichloroanilino moiety that forms reactive quinone imine intermediates via CYP2C9/3A4 bioactivation — the structural alert absent in ibuprofen.',
    keyDifference: 'Diclofenac forms reactive quinone imine metabolites causing higher DILI risk than ibuprofen',
  },
  {
    name: 'Naproxen vs Celecoxib',
    label: 'COX selectivity pair',
    differentiatingProperty: 'COX isoform selectivity',
    moleculeA: {
      name: 'Naproxen',
      smiles: 'COc1ccc2cc(C(C)C(=O)O)ccc2c1',
      profile: 'Non-selective COX inhibitor. Balanced COX-1/COX-2 inhibition. Moderate GI risk, lower CV risk among NSAIDs.',
      safetyNote: 'Non-selective COX — moderate GI risk, lower CV risk',
    },
    moleculeB: {
      name: 'Celecoxib',
      smiles: 'Cc1ccc(-c2cc(C(F)(F)F)nn2-c2ccc(S(N)(=O)=O)cc2)cc1',
      profile: 'Selective COX-2 inhibitor. Reduced GI toxicity but increased cardiovascular risk. Sulfonamide group enters the COX-2 side pocket (Val523 vs Ile523 in COX-1).',
      safetyNote: 'COX-2 selective — lower GI risk but higher CV risk',
    },
    structuralDifference: 'Celecoxib has a diaryl-pyrazole scaffold with a sulfonamide exploiting the COX-2 side pocket. Naproxen is a simple propionic acid — cannot distinguish COX-1 from COX-2.',
    keyDifference: 'Celecoxib is COX-2 selective (less GI, more CV risk); naproxen is non-selective',
  },
];

// ─────────────────────────────────────────────────────────────────────────────
// CONVENIENCE ACCESSORS
// ─────────────────────────────────────────────────────────────────────────────

/** All unique SMILES in the dataset (for bulk RDKit validation) */
export function getAllSmiles(): string[] {
  const smiles: string[] = [];
  PGX_INTERACTIONS.forEach(i => smiles.push(i.drugSmiles));
  KNOWN_DRUGS.forEach(m => smiles.push(m.smiles));
  RETRO_CASES.forEach(r => {
    smiles.push(r.smiles);
    r.expectedReactants.forEach(rx => smiles.push(rx.smiles));
  });
  COMPARISON_PAIRS.forEach(p => {
    smiles.push(p.moleculeA.smiles);
    smiles.push(p.moleculeB.smiles);
  });
  return [...new Set(smiles)];
}

/** Drugs that should FAIL Lipinski */
export const LIPINSKI_FAILURES = KNOWN_DRUGS.filter(m => !m.lipinski);

/** Drugs that should PASS Lipinski */
export const LIPINSKI_PASSES = KNOWN_DRUGS.filter(m => m.lipinski);

/** Contraindicated gene-drug pairs (strongest signal) */
export const CONTRAINDICATIONS = PGX_INTERACTIONS.filter(
  i => i.actionCategory === 'contraindication'
);

/** Gene-drug pairs requiring dose adjustment */
export const DOSE_ADJUSTMENTS = PGX_INTERACTIONS.filter(
  i => i.actionCategory === 'dose_adjustment'
);

/** Gene-drug pairs where no action is needed */
export const NO_ACTION_PAIRS = PGX_INTERACTIONS.filter(
  i => i.actionCategory === 'no_action'
);
