# Helix — Layout Specification

## Design System
- **Aesthetic**: Vercel/Linear/Stripe enterprise dashboard
- **Library**: shadcn/ui component patterns (we'll build with Tailwind, not install shadcn)
- **Typography**: Inter for UI, JetBrains Mono for data/numbers
- **Colors**: Neutral gray scale (gray-950 bg), single accent (emerald-500 for positive states)
- **Density**: Comfortable — not cramped, not wasteful. Data-dense where it matters (tables), spacious where it helps (reports)

## Global Shell

```
┌──────────────────────────────────────────────────────────────┐
│ ┌─────────┐                                    ┌──────────┐ │
│ │ SIDEBAR │              HEADER BAR             │ USER/ORG │ │
│ │  (56px) │  breadcrumb: Analyses > TP53 > ...  │  avatar  │ │
│ ├─────────┤─────────────────────────────────────┴──────────┤ │
│ │         │                                                │ │
│ │  Logo   │                                                │ │
│ │         │                                                │ │
│ │ ─────── │              MAIN CONTENT                      │ │
│ │         │                                                │ │
│ │ Nav     │    (scrollable, max-w-7xl centered)             │ │
│ │ items   │                                                │ │
│ │         │                                                │ │
│ │         │                                                │ │
│ │ ─────── │                                                │ │
│ │         │                                                │ │
│ │ Settings│                                                │ │
│ │         │                                                │ │
│ └─────────┘                                                │ │
└──────────────────────────────────────────────────────────────┘
```

### Sidebar (w-56, collapsible to w-14 icon-only)
- **Logo**: "HX" monogram + "Helix" text (hidden when collapsed)
- **Section: Discover**
  - New Analysis (+ icon) — primary action
  - Analyses — list of all runs
- **Section: Library**
  - Molecules — all candidates across runs, searchable
  - Targets — proteins we've analyzed
- **Section: Tools**
  - Benchmark — run validation against known drugs
  - Batch — bulk variant analysis
  - Compare — side-by-side runs
- **Bottom**
  - Settings (gear icon)
  - Collapse toggle (chevron)

### Header Bar (h-14)
- Breadcrumb navigation (Analyses > TP53 p.Arg175His > Results)
- Right side: notification bell (placeholder), user avatar + org name

## Pages

### 1. New Analysis (`/new`)

Clean form, centered, max-w-lg.

```
┌─────────────────────────────────────────┐
│                                         │
│         New Analysis                    │
│         Find therapeutic candidates     │
│         for a genetic variant           │
│                                         │
│  ┌───────────────────────────────────┐  │
│  │ Gene symbol          [COL5A1   ] │  │
│  └───────────────────────────────────┘  │
│  ┌───────────────────────────────────┐  │
│  │ Variant (HGVS)    [p.Gly874Glu] │  │
│  └───────────────────────────────────┘  │
│                                         │
│  ┌───── Advanced (collapsed) ────────┐  │
│  │ Generation mode: ○ Fast  ○ Deep  │  │
│  │ Molecules to generate: [50     ] │  │
│  └───────────────────────────────────┘  │
│                                         │
│         [ Start Analysis →]             │
│                                         │
│  Recent: TP53 p.Arg175His (2 min ago)  │
│          COL5A1 p.Gly874Glu (1 hr ago) │
│                                         │
└─────────────────────────────────────────┘
```

### 2. Analysis Progress (`/analysis/:id`)

Split layout during processing:

```
┌────────────────────────┬──────────────────────┐
│                        │                      │
│  Pipeline Progress     │  3D Protein Viewer   │
│                        │  (NGL, live)         │
│  ✓ Variant Analysis    │                      │
│  ✓ Protein Structure   │  [rotatable 3D]     │
│  ● Molecule Generation │                      │
│  ○ Scoring & Analysis  │                      │
│                        │                      │
│  Log:                  │                      │
│  > Generating 50       │                      │
│    candidates...       │                      │
│  > REINVENT4 sampling  │                      │
│                        │                      │
├────────────────────────┴──────────────────────┤
│                                               │
│  Variant Summary (appears after layer 1)      │
│  ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐         │
│  │Gene  │ │Sig.  │ │UniProt│ │Impact│         │
│  │COL5A1│ │Patho.│ │P20908 │ │Radical│        │
│  └──────┘ └──────┘ └──────┘ └──────┘         │
│                                               │
└───────────────────────────────────────────────┘
```

### 3. Analysis Results (`/analysis/:id` after completion)

This is the main product page. Tabbed interface:

```
┌───────────────────────────────────────────────────┐
│                                                   │
│  TP53 · p.Arg175His                              │
│  Pathogenic · UniProt P04637 · Pocket from 2VUK  │
│                                                   │
│  [Overview] [Candidates] [Structure] [Report]     │
│                                                   │
├───────────────────────────────────────────────────┤
```

#### Tab: Overview
Summary cards in a grid:

```
┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
│ 49       │ │ -7.05    │ │ 12       │ │ 8        │
│ candidates│ │ best     │ │ pass     │ │ pocket   │
│ generated│ │ binding  │ │ safety   │ │ contacts │
└──────────┘ └──────────┘ └──────────┘ └──────────┘

┌──── Top 3 Candidates ─────────────────────────────┐
│                                                    │
│  #1  HX-TP53-001  ●●●●○ Binding  ●●●○○ Safety    │
│      Vina: -7.05   QED: 0.942   SA: 2.80         │
│      Contacts: LEU145, VAL147, THR150, PRO151     │
│      [View details →]                              │
│                                                    │
│  #2  HX-TP53-002  ●●●○○ Binding  ●●●●○ Safety    │
│      ...                                           │
│                                                    │
│  #3  HX-TP53-003  ●●●●○ Binding  ●●○○○ Safety    │
│      ...                                           │
│                                                    │
└────────────────────────────────────────────────────┘

┌──── Pharmacophore ──────┐ ┌──── Mutation Impact ────┐
│ 10 consensus features   │ │ ARG → HIS (conservative)│
│ 3× Hydrophobic          │ │ Nearby: CYS176, CYS238 │
│ 3× Aromatic             │ │ (zinc-binding partners) │
│ 2× H-bond acceptor      │ │ Pocket: Y220C cavity    │
│ 1× H-bond donor         │ │ Source: PDB 2VUK        │
│ 1× Hydrophobic          │ │                         │
└─────────────────────────┘ └─────────────────────────┘
```

#### Tab: Candidates
Full sortable table with all 49 molecules:

```
┌─── Filter: [All ▾] [Safe only ▾] [QED > 0.5 ▾] ── Export: [CSV] [SDF] [JSON] ─┐
│                                                                                   │
│  # │ Name           │ Vina    │ QED   │ SA   │ hERG  │ AMES │ Safety │ Actions   │
│ ───┼────────────────┼─────────┼───────┼──────┼───────┼──────┼────────┼───────────│
│  1 │ HX-TP53-001    │ -7.05 ↓│ 0.942 │ 2.80 │ 0.728⚠│0.083✓│Caution │ [Detail]  │
│  2 │ HX-TP53-002    │ -6.80   │ 0.747 │ 1.99 │ 0.462✓│0.061✓│Safe    │ [Detail]  │
│  3 │ HX-TP53-003    │ -6.69   │ 0.734 │ 2.23 │ 0.656⚠│0.173✓│Caution │ [Detail]  │
│                                                                                   │
└───────────────────────────────────────────────────────────────────────────────────┘

Selected: HX-TP53-002 ────────────────────────────────────────
┌──── Score Profile ──────┐ ┌──── ADMET Profile ──────────────┐
│      [Radar Chart]      │ │ Absorption                      │
│                         │ │   Bioavailability  0.838  ●●●●○ │
│   QED        ●●●●○     │ │   HIA              0.998  ●●●●● │
│   Binding    ●●●○○     │ │ Toxicity                        │
│   SA         ●●●●○     │ │   hERG             0.462  ●●●○○ │
│   Safety     ●●●●○     │ │   AMES             0.061  ●●●●● │
│   Bioavail   ●●●●○     │ │   DILI             0.942  ●○○○○ │
│                         │ │   ...                           │
└─────────────────────────┘ └─────────────────────────────────┘

┌──── Protein Interactions ─────────────────────────┐
│                                                    │
│  VAL147 ──── Hydrophobic                          │
│  THR150 ──── Contact                              │
│  PRO151 ──── Hydrophobic                          │
│  CYS220 ──── Contact  ← mutation site             │
│                                                    │
└────────────────────────────────────────────────────┘

┌──── SMILES ───────────────────────────────────────┐
│  Fc1ccc(CN=c2nc(-c3ccccn3)[nH][nH]2)cc1F         │
│  [Copy] [View 3D]                                  │
└────────────────────────────────────────────────────┘
```

#### Tab: Structure
Full-width NGL viewer with controls:

```
┌───────────────────────────────────────────────────┐
│                                                   │
│  [Protein surface] [Cartoon] [Ball & Stick]       │
│  [Show pocket] [Show mutation] [Show ligand]      │
│                                                   │
│                                                   │
│              ┌─────────────────────┐              │
│              │                     │              │
│              │    NGL 3D Viewer    │              │
│              │    (full width,     │              │
│              │     500px height)   │              │
│              │                     │              │
│              └─────────────────────┘              │
│                                                   │
│  Pocket residues: CYS220, LEU145, VAL147, ...    │
│  Mutation: ARG175 → HIS (shown in red)           │
│  AlphaFold confidence: 51.25 (low for collagen)  │
│                                                   │
└───────────────────────────────────────────────────┘
```

#### Tab: Report
Clinician-friendly exportable report:

```
┌───────────────────────────────────────────────────┐
│                              [Export PDF] [Print]  │
│                                                   │
│  ══════════════════════════════════════════════    │
│  THERAPEUTIC CANDIDATE REPORT                     │
│  TP53 · p.Arg175His                              │
│  Generated: April 8, 2026                        │
│  ══════════════════════════════════════════════    │
│                                                   │
│  CLINICAL SIGNIFICANCE                           │
│  This variant is classified as Pathogenic by      │
│  ClinVar (expert panel reviewed). The mutation    │
│  ARG→HIS at position 175 is located in the       │
│  DNA-binding domain near zinc-coordinating        │
│  cysteines (CYS176, CYS238).                    │
│                                                   │
│  THERAPEUTIC CANDIDATES                          │
│  We identified 49 candidate molecules through     │
│  AI-guided molecular design. The top candidates   │
│  bind to the Y220C cavity (experimentally         │
│  validated binding site from PDB structure 2VUK). │
│                                                   │
│  ┌─ Candidate 1: HX-TP53-001 ─────────────────┐ │
│  │ Binding strength: ●●●●○ Strong              │ │
│  │ Drug-likeness:    ●●●●● Excellent           │ │
│  │ Safety profile:   ●●●○○ Moderate risk       │ │
│  │                                              │ │
│  │ Key concern: hERG inhibition (cardiac risk)  │ │
│  │ Recommendation: Proceed with optimization    │ │
│  └──────────────────────────────────────────────┘ │
│                                                   │
│  METHODOLOGY                                     │
│  Molecules generated by REINVENT4 (AstraZeneca)  │
│  Docking: AutoDock Vina 1.2.7 vs PDB 2VUK       │
│  Safety: ADMET-AI (21 properties)                │
│  Validation: PhiKan083 benchmark PASSED          │
│                                                   │
└───────────────────────────────────────────────────┘
```

### 4. Analyses List (`/analyses`)

```
┌───────────────────────────────────────────────────────────┐
│  Analyses                              [+ New Analysis]   │
│                                                           │
│  ┌─ Search ──────────────────────────────────────────┐   │
│  │ 🔍 Search by gene, variant, or ID                 │   │
│  └───────────────────────────────────────────────────┘   │
│                                                           │
│  ┌────────────────────────────────────────────────────┐  │
│  │ ● TP53 p.Arg175His                    2 min ago   │  │
│  │   49 candidates · Best: -7.05 kcal/mol · ✓ Safe   │  │
│  ├────────────────────────────────────────────────────┤  │
│  │ ● COL5A1 p.Gly874Glu                  1 hour ago  │  │
│  │   50 candidates · Best: -7.82 kcal/mol · ⚠ Review │  │
│  ├────────────────────────────────────────────────────┤  │
│  │ ○ BRCA1 p.Arg1699Trp                  Running...  │  │
│  │   Layer 3: Generating molecules                    │  │
│  └────────────────────────────────────────────────────┘  │
│                                                           │
└───────────────────────────────────────────────────────────┘
```

## Component Architecture

```
App
├── Layout (sidebar + header + main)
│   ├── Sidebar
│   │   ├── Logo
│   │   ├── NavSection "Discover"
│   │   │   ├── NavItem "New Analysis"
│   │   │   └── NavItem "Analyses"
│   │   ├── NavSection "Library"
│   │   │   ├── NavItem "Molecules"
│   │   │   └── NavItem "Targets"
│   │   ├── NavSection "Tools"
│   │   │   ├── NavItem "Benchmark"
│   │   │   ├── NavItem "Batch"
│   │   │   └── NavItem "Compare"
│   │   └── NavItem "Settings" (bottom)
│   │
│   └── Routes
│       ├── /new → NewAnalysis
│       ├── /analyses → AnalysesList
│       ├── /analysis/:id → AnalysisPage
│       │   ├── Tab: Overview → OverviewTab
│       │   ├── Tab: Candidates → CandidatesTab
│       │   ├── Tab: Structure → StructureTab
│       │   └── Tab: Report → ReportTab
│       ├── /molecules → MoleculeLibrary
│       ├── /targets → TargetLibrary
│       ├── /batch → BatchAnalysis
│       └── /compare → CompareAnalyses
```

## State Management
- Pipeline runs stored in localStorage (key: "pq_runs")
- Current analysis streamed via SSE
- Role stored in localStorage (set by admin, not visible to user)
- No auth for MVP — role is just a config flag

## Typography Scale
- Page title: text-2xl font-semibold tracking-tight
- Section title: text-sm font-medium uppercase tracking-widest text-gray-500
- Data labels: text-xs font-mono text-gray-500
- Data values: text-sm font-mono text-white
- Body text: text-sm text-gray-300
- Small: text-xs text-gray-500
