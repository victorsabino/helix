# From DNA to Drug: Building an Open-Source Drug Discovery Platform

*A technical book for builders who want to understand the science they're engineering.*

---

## Table of Contents

1. [The Problem](#chapter-1-the-problem)
2. [DNA — The Source Code of Life](#chapter-2-dna--the-source-code-of-life)
3. [When the Code Has a Bug — Genetic Variants](#chapter-3-when-the-code-has-a-bug--genetic-variants)
4. [Proteins — The Machines DNA Builds](#chapter-4-proteins--the-machines-dna-builds)
5. [Seeing the Machine — Protein Structure](#chapter-5-seeing-the-machine--protein-structure)
6. [Finding a Fix — Molecular Generation](#chapter-6-finding-a-fix--molecular-generation)
7. [Does the Fix Fit? — Molecular Docking](#chapter-7-does-the-fix-fit--molecular-docking)
8. [Is It Safe? — ADMET and Drug-Likeness](#chapter-8-is-it-safe--admet-and-drug-likeness)
9. [The Loop — Reinforcement Learning for Drug Design](#chapter-9-the-loop--reinforcement-learning-for-drug-design)
10. [The Platform — Wiring It All Together](#chapter-10-the-platform--wiring-it-all-together)
11. [The First Mission — COL5A1 and Hypermobility](#chapter-11-the-first-mission--col5a1-and-hypermobility)
12. [Glossary](#glossary)

---

## Chapter 1: The Problem

### Why drugs take 10 years and $2.6 billion

The pharmaceutical industry has a pipeline problem. On average, it takes **10–15 years** and **$2.6 billion** to bring a single drug from idea to pharmacy shelf. The failure rate is staggering — roughly **90% of drugs that enter clinical trials never make it to market**.

The process looks like this:

```
Target Discovery → Lead Generation → Lead Optimization → Preclinical → Phase I → Phase II → Phase III → Approval
    (2-3 years)      (1-2 years)       (1-2 years)       (1-2 years)  (1yr)     (2yr)      (3yr)      (1yr)
```

Most of the cost and time is front-loaded in the first three stages: figuring out *what* to target, *what* molecule might work, and *how* to make it better. These are fundamentally **search problems** — and they're being solved with manual chemistry and intuition.

### What changed

Three things converged in the 2020s:

1. **AlphaFold** (2020) — DeepMind solved protein structure prediction. Overnight, 200 million protein structures became available for free. Before this, getting a single structure could take a PhD student years of crystallography work.

2. **Generative AI for molecules** (2021–2024) — Reinforcement learning models like REINVENT (AstraZeneca) learned to *design* molecules from scratch, optimizing for properties like binding affinity and drug-likeness. Not searching a library — *inventing*.

3. **AlphaMissense** (2023) — DeepMind trained a model to predict whether any possible human missense mutation is pathogenic. 89 million variants classified. Free.

Each of these is published, open source or free API, and individually powerful. But they exist in separate academic silos. Nobody has connected them into a single pipeline that a non-specialist can run.

**That's what we're building.**

### The vision in one sentence

> Input a genetic mutation. Output ranked drug candidates. Show the work.

---

## Chapter 2: DNA — The Source Code of Life

### The basics you actually need

If you're a software engineer, DNA is surprisingly intuitive. It's a string. A very long string, written in an alphabet of 4 characters:

```
A  T  G  C
```

These are **nucleotides** (or "bases"):
- **A**denine
- **T**hymine
- **G**uanine
- **C**ytosine

The human genome is about **3.2 billion** characters long. That's roughly 3.2 GB of storage — fits on a thumb drive.

### The Central Dogma

Biology has a compilation pipeline:

```
DNA  →  RNA  →  Protein
(source)  (transpiled)  (executable)
```

1. **DNA** is the source code. It lives in the nucleus of every cell.
2. **RNA** is a working copy (think: transpiled JavaScript from TypeScript). A process called **transcription** reads DNA and produces messenger RNA (mRNA).
3. **Protein** is the compiled, running program. A process called **translation** reads mRNA and assembles amino acids into a protein chain.

### Codons — the instruction set

DNA is read in chunks of 3 bases called **codons**. Each codon maps to one of 20 amino acids:

```
ATG → Methionine (start codon — like a main() function)
TAA → Stop (like return/exit)
GCT → Alanine
TGT → Cysteine
...etc
```

There are 64 possible codons (4³) but only 20 amino acids + 3 stop signals. So the mapping is redundant — multiple codons can encode the same amino acid. This is called **degeneracy** (not a judgment, just a property).

```
Leucine can be encoded by: TTA, TTG, CTT, CTC, CTA, CTG
```

This redundancy matters. It means some DNA mutations are **silent** — they change the code but not the output. Like renaming a variable in a compiled language.

### Genes — the functions

A **gene** is a stretch of DNA that encodes one protein (roughly). Humans have about **20,000 genes**. The rest of the genome (~98%) is non-coding — regulatory elements, structural DNA, and sequences whose function we're still figuring out.

```
Genome (3.2 billion bases)
├── Gene: COL5A1 (collagen type V alpha 1)
│   ├── Exon 1 (coding region)
│   ├── Intron 1 (non-coding, spliced out)
│   ├── Exon 2
│   └── ...66 exons total
├── Gene: BRCA1 (breast cancer susceptibility)
├── Gene: CFTR (cystic fibrosis)
└── ...~20,000 genes
```

### What you need to remember

| Concept | Software analogy |
|---------|-----------------|
| Genome | Full codebase |
| Gene | Function |
| Codon | Instruction (3-byte opcode) |
| Amino acid | Output of instruction |
| Protein | Running program |
| Mutation | Bug in source code |

---

## Chapter 3: When the Code Has a Bug — Genetic Variants

### What is a variant?

A **variant** is any position in your DNA that differs from the "reference" human genome. You have about **4–5 million variants** compared to the reference. Most are harmless. Some are beneficial. A few are catastrophic.

### Types of variants

```
Reference:  ...ATG GCT TGT GAA...
                    ↓
Missense:   ...ATG GCT TGC GAA...   (T→C, Cysteine→Cysteine... wait, same amino acid? No:)
                        ↑
            ...ATG GCT AGT GAA...   (T→A, Cysteine→Serine — DIFFERENT amino acid)
```

| Type | What happens | Severity |
|------|-------------|----------|
| **Silent/Synonymous** | Codon changes but amino acid stays the same | Usually benign |
| **Missense** | One amino acid swapped for another | Variable — benign to lethal |
| **Nonsense** | Creates a premature stop codon | Usually severe — truncated protein |
| **Frameshift** | Insertion/deletion shifts the reading frame | Usually severe — garbled protein |
| **Splice site** | Disrupts intron/exon boundary | Usually severe — wrong protein assembly |

### Missense variants are our focus

Missense variants are the most interesting for drug discovery because:

1. **The protein still gets made** — it's just slightly wrong
2. **The effect is subtle** — one amino acid changed, protein partially functional
3. **They're targetable** — you can potentially design a molecule that compensates

This is exactly the COL5A1 scenario: a missense variant produces collagen that *mostly* works but is structurally fragile.

### VCF files — the variant data format

When someone gets their genome sequenced, the variants are stored in a **VCF (Variant Call Format)** file:

```vcf
#CHROM  POS       ID          REF  ALT  QUAL  FILTER  INFO
chr9    137425038 rs1800012   G    A    99    PASS    AF=0.15;Gene=COL5A1
chr7    117559590 rs75527207  C    T    99    PASS    AF=0.02;Gene=CFTR
```

Each line is one variant:
- **CHROM** — which chromosome
- **POS** — exact position in the genome
- **REF** — what the reference genome has
- **ALT** — what this person has instead
- **QUAL** — confidence in the call
- **INFO** — metadata (allele frequency, gene, etc.)

This is our **input format**. The pipeline starts here.

### How we assess variants

Not all missense variants are harmful. We need to score them:

**AlphaMissense** (Google DeepMind, 2023):
- Trained on primate and human population data
- Classifies all 71 million possible human missense variants
- Output: pathogenic / benign / ambiguous with a confidence score
- Free API — we just query it

**ClinVar** (NCBI):
- Curated database of clinically reported variants
- "This variant in BRCA1 has been seen in 47 breast cancer patients"
- Gold standard for known pathogenic variants
- Free REST API

**gnomAD** (Broad Institute):
- Population frequency database
- If a variant appears in 30% of healthy people → probably benign
- If it appears in 0.001% → more likely pathogenic
- Free data download

Our pipeline runs all three and combines the scores:

```python
variant_assessment = {
    "alphamissense": 0.92,           # 92% likely pathogenic
    "clinvar": "Pathogenic",          # clinically confirmed
    "gnomad_frequency": 0.00003,      # very rare in population
    "combined_confidence": "HIGH"
}
```

---

## Chapter 4: Proteins — The Machines DNA Builds

### From string to machine

A protein starts as a linear chain of amino acids (the **primary structure**). Think of it as a string of beads, each bead being one of 20 types.

But proteins don't stay linear. They fold.

### The four levels of structure

```
Primary    →  MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH...
               (the string — amino acid sequence)

Secondary  →  ~~~αααααααα~~~~βββββ~~~~αααααααα~~~~
               (local patterns — alpha helices and beta sheets)

Tertiary   →  [Complex 3D fold]
               (the full 3D shape of one protein chain)

Quaternary →  [Multiple chains assembled together]
               (the final functional machine)
```

### Why shape matters for drug design

A protein's function is determined by its **shape**. Specifically:

- **Active sites** — pockets where chemical reactions happen
- **Binding sites** — surfaces where other molecules attach
- **Structural regions** — parts that provide mechanical strength

When a missense variant swaps one amino acid, it can:

```
Normal protein:          Mutant protein:
┌──────────┐            ┌──────────┐
│  ┌────┐  │            │  ┌────┐  │
│  │bind│  │  molecule  │  │bind│  │  molecule doesn't fit
│  │site│◄─┼──  fits    │  │sit◄┼──┼──  ✗
│  └────┘  │            │  └──X─┘  │
└──────────┘            └──────────┘
                        (amino acid change distorted the pocket)
```

Or in the case of collagen (COL5A1):

```
Normal collagen:         Mutant collagen:
═══════════════         ═══════════════
═══════════════         ═════════╗
═══════════════         ═════════╝═════
(tight triple helix)    (kink → structural weakness)
```

### Amino acid properties

The 20 amino acids have different chemical properties. Swapping one for another matters based on how different they are:

```
Conservative substitution (mild):
  Leucine → Isoleucine  (both hydrophobic, similar size)

Non-conservative (severe):
  Glycine → Glutamate   (tiny neutral → large charged)
```

In collagen, **glycine** appears at every third position in the chain (Gly-X-Y repeat pattern). It's the smallest amino acid and must be at that position for the triple helix to pack tightly. A glycine → anything substitution in collagen is almost always pathogenic.

### What we need from this chapter

For our pipeline:
1. **Know the protein sequence** → fetch from UniProt by gene name
2. **Know the 3D structure** → fetch from AlphaFold or PDB
3. **Know where the mutation lands** → map variant position to protein position
4. **Know the binding sites** → identify where a drug molecule could attach

---

## Chapter 5: Seeing the Machine — Protein Structure

### The AlphaFold revolution

Before 2020, determining a protein's 3D structure required **X-ray crystallography** or **cryo-electron microscopy** — expensive, slow (months to years), and not always possible. Only ~170,000 structures were known.

Then DeepMind released **AlphaFold2** and solved the protein folding problem. They predicted structures for **200+ million proteins** — essentially every known protein in nature.

### How we use AlphaFold

AlphaFold structures are hosted by EMBL-EBI with a free REST API:

```python
# Fetch the predicted structure for COL5A1
import requests

uniprot_id = "P20908"  # COL5A1
url = f"https://alphafold.ebi.ac.uk/api/prediction/{uniprot_id}"
response = requests.get(url)
structure_url = response.json()[0]["pdbUrl"]

# Download the PDB file
pdb_data = requests.get(structure_url).text
```

The response includes:
- **PDB file** — 3D coordinates of every atom
- **pLDDT scores** — per-residue confidence (0–100)
  - \>90: Very high confidence
  - 70–90: Confident
  - 50–70: Low confidence
  - <50: Should be treated with caution

### PDB format — the 3D coordinate system

A PDB file is a text file listing every atom's position in 3D space:

```
ATOM      1  N   MET A   1      27.340  24.430   2.614  1.00  9.67           N
ATOM      2  CA  MET A   1      26.266  25.413   2.842  1.00 10.38           C
ATOM      3  C   MET A   1      26.913  26.639   3.531  1.00  9.62           C
```

Each line: atom type, amino acid, chain, residue number, X/Y/Z coordinates, confidence.

For our pipeline, we need to:
1. Parse PDB files to find mutation sites
2. Identify binding pockets near the mutation
3. Extract the pocket coordinates for docking simulations

### Visualizing with NGL Viewer

**NGL Viewer** is an open-source JavaScript library for rendering molecular structures in the browser:

```jsx
import { Stage } from 'ngl';

// Load structure
const stage = new Stage('viewport');
stage.loadFile('rcsb://1CRP').then(component => {
  component.addRepresentation('cartoon', { colorScheme: 'bfactor' });
  component.autoView();
});
```

This gives us interactive 3D visualization — rotate, zoom, highlight the mutation site, show where drug candidates bind. This is what makes the platform tangible to clinicians.

### AlphaFold 3 — the next level

AlphaFold 3 (2024) goes beyond single proteins. It predicts the structure of **complexes** — protein + small molecule, protein + DNA, protein + protein. This means we can predict how our generated drug candidates will physically interact with the target protein *before* running expensive docking simulations.

---

## Chapter 6: Finding a Fix — Molecular Generation

### The search space problem

There are an estimated **10⁶⁰** possible drug-like molecules. For reference, there are about 10⁸⁰ atoms in the observable universe. You cannot search this space by brute force. You cannot even enumerate a meaningful fraction of it.

Traditional drug discovery handles this by:
1. Screening existing chemical libraries (~1–10 million compounds)
2. Medicinal chemists manually designing modifications
3. Iterating for years

### Generative molecular design

Instead of searching, we **generate**. We train a model to understand the grammar of chemistry, then ask it to write new molecules that optimize specific properties.

This is where **REINVENT4** comes in.

### REINVENT4 — AstraZeneca's molecular generator

REINVENT4 is AstraZeneca's open-source platform for de novo molecular design. It uses a **recurrent neural network (RNN)** trained on millions of known molecules to learn the "language" of chemistry.

Molecules are represented as **SMILES strings** — a text encoding of molecular structure:

```
Aspirin:     CC(=O)Oc1ccccc1C(=O)O
Caffeine:    Cn1c(=O)c2c(ncn2C)n(C)c1=O
Ibuprofen:   CC(C)Cc1ccc(cc1)C(C)C(=O)O
```

SMILES is like a serialization format for molecules. The model learns to generate valid SMILES strings the same way a language model learns to generate valid sentences.

### How REINVENT4 works

```
┌─────────────────────────────────────────────┐
│                REINVENT4                      │
│                                               │
│  Prior Network (pretrained on ~1.8M molecules)│
│       ↓                                       │
│  Agent Network (fine-tuned copy)              │
│       ↓                                       │
│  Generate SMILES batch (n=128)                │
│       ↓                                       │
│  Score each molecule (external scoring)       │
│       ↓                                       │
│  Reinforcement Learning update                │
│  (reward good molecules, penalize bad ones)   │
│       ↓                                       │
│  Agent gets better → generate again           │
└─────────────────────────────────────────────┘
```

The key insight: REINVENT4 doesn't know chemistry. It knows **patterns in strings**. But because SMILES encodes real chemical properties, learning string patterns = learning chemistry.

### Modes of generation

REINVENT4 supports several strategies:

1. **De novo** — generate completely new molecules from scratch
2. **Scaffold hopping** — keep the core structure, vary the periphery
3. **R-group exploration** — fix most of the molecule, explore variations at specific positions
4. **Linker design** — connect two molecular fragments

For our pipeline, we primarily use **de novo** (explore broadly) and **scaffold hopping** (optimize once we find something promising).

### MoleGuLAR — the RL + docking loop

**MoleGuLAR** adds AutoDock Vina directly into the RL loop:

```
Generate molecule → Dock against protein → Get binding score → Feed back to generator
```

This is powerful because the generator learns not just chemical rules but **what actually binds to your specific target**. Each iteration produces molecules that are better at binding.

### BindGPT — 3D-aware generation

**BindGPT** takes this further by generating molecules in 3D space, directly inside the protein's binding pocket. Instead of generating a SMILES string and then figuring out where it binds, BindGPT generates the molecule *already positioned* in the pocket.

### What our pipeline uses

For v1, we focus on REINVENT4:
- Most mature and well-documented
- AstraZeneca actively maintains it
- Supports all the scoring integration we need
- Clear Python API

Later iterations can swap in MoleGuLAR or BindGPT for specific use cases.

---

## Chapter 7: Does the Fix Fit? — Molecular Docking

### What is docking?

Molecular docking simulates how a small molecule (the drug candidate) physically fits into a protein's binding pocket. Think of it as testing whether a key fits a lock — but in 3D, with flexibility, and considering chemical interactions.

```
Protein surface:
    ╔════════════╗
    ║   ┌─────┐  ║
    ║   │pocket│  ║  ← Where the molecule needs to fit
    ║   │     ◇│  ║  ← ◇ = best binding position
    ║   └─────┘  ║
    ╚════════════╝

Docking tries millions of:
- Positions (where in the pocket)
- Orientations (which way it faces)
- Conformations (how flexible bonds rotate)
```

### AutoDock Vina

**AutoDock Vina** is the most widely used open-source docking program. It:

1. Takes a protein structure (PDB) and a molecule (PDBQT format)
2. Defines a search box around the binding site
3. Runs a scoring function + optimization algorithm
4. Returns the best binding poses ranked by **binding affinity** (kcal/mol)

```python
from vina import Vina

v = Vina(sf_name='vina')
v.set_receptor('protein.pdbqt')
v.set_ligand_from_file('molecule.pdbqt')
v.compute_vina_maps(center=[15.19, 53.90, 16.92], box_size=[20, 20, 20])
v.dock(exhaustiveness=32, n_poses=10)

# Results
energy = v.score()  # kcal/mol — more negative = stronger binding
# -7.5 kcal/mol → decent hit
# -9.0 kcal/mol → strong hit
# -12.0 kcal/mol → exceptional (rare)
```

### Interpreting binding affinity

| Score (kcal/mol) | Meaning |
|-------------------|---------|
| -5 to -6 | Weak binding — probably not useful |
| -7 to -8 | Moderate — worth investigating |
| -9 to -10 | Strong — promising lead |
| < -10 | Very strong — unusual, verify carefully |

**Important caveat:** Docking scores are estimates. They're useful for *ranking* candidates against each other, not for predicting exact real-world binding. A molecule scoring -9.5 is probably better than one scoring -7.2, but the absolute numbers don't translate directly to lab results.

### Meeko — the bridge

**Meeko** handles format conversion between RDKit molecules and AutoDock's PDBQT format:

```python
from meeko import MoleculePreparation, PDBQTWriterLegacy
from rdkit import Chem

mol = Chem.MolFromSmiles('CC(=O)Oc1ccccc1C(=O)O')  # Aspirin
preparator = MoleculePreparation()
mol_setups = preparator.prepare(mol)
pdbqt_string, is_ok, error_msg = PDBQTWriterLegacy.write_string(mol_setups[0])
```

### In our pipeline

```
REINVENT4 generates SMILES
    → RDKit converts to 3D mol
    → Meeko converts to PDBQT
    → AutoDock Vina docks
    → Binding score feeds back to REINVENT4
```

This loop runs for each batch of ~128 molecules per RL iteration. After 100 iterations, you've evaluated ~12,800 molecules and the generator has learned what binds well to your specific target.

---

## Chapter 8: Is It Safe? — ADMET and Drug-Likeness

### The drug-likeness problem

A molecule that binds perfectly to your target protein is useless if it:
- Can't be absorbed by the body
- Gets destroyed by the liver before reaching the target
- Is toxic
- Can't be synthesized in a lab

This is why most drug candidates fail in clinical trials — they work in a test tube but not in a human.

### ADMET — the five gates

Every drug must pass through **ADMET**:

| Gate | Question | Why it matters |
|------|----------|----------------|
| **A**bsorption | Can the body take it in? | Pills need to survive stomach acid and cross the intestinal wall |
| **D**istribution | Does it reach the target? | Needs to travel through blood to the right tissue |
| **M**etabolism | Does the liver destroy it? | Liver enzymes break down foreign molecules |
| **E**xcretion | Can the body get rid of it? | Must be eliminated — otherwise it accumulates toxically |
| **T**oxicity | Does it cause harm? | Cardiotoxicity, liver damage, mutagenicity |

### Lipinski's Rule of Five

In 1997, Christopher Lipinski analyzed all known oral drugs and found that most successful ones follow these rules:

```
Molecular weight     ≤ 500 Da
LogP (lipophilicity) ≤ 5
H-bond donors        ≤ 5
H-bond acceptors     ≤ 10
```

If a molecule violates more than one of these rules, it's **unlikely** to be orally bioavailable. Not impossible — just unlikely.

```python
from rdkit import Chem
from rdkit.Chem import Descriptors

mol = Chem.MolFromSmiles('CC(=O)Oc1ccccc1C(=O)O')  # Aspirin

mw = Descriptors.MolWt(mol)              # 180.16 ✓
logp = Descriptors.MolLogP(mol)           # 1.31 ✓
hbd = Descriptors.NumHDonors(mol)         # 1 ✓
hba = Descriptors.NumHAcceptors(mol)      # 4 ✓
# Aspirin passes all four — which is why it's been a drug for 125 years
```

### Beyond Lipinski — QED and SA scores

**QED (Quantitative Estimate of Drug-likeness):**
A more nuanced score (0–1) that weighs multiple properties:

```python
from rdkit.Chem.QED import qed
score = qed(mol)  # 0.0 = not drug-like, 1.0 = very drug-like
# Most approved drugs: 0.3–0.9
```

**SA Score (Synthetic Accessibility):**
Can a chemist actually make this molecule? Scored 1–10:

```python
from rdkit.Chem import RDConfig
from rdkit.Contrib.SA_Score import sascorer
sa = sascorer.calculateScore(mol)  # 1 = easy to make, 10 = nearly impossible
# Target: < 4 for practical synthesis
```

### ADMETlab 3.0

For full ADMET profiling, we use **ADMETlab 3.0** — a free web API that predicts 50+ ADMET properties:

```python
# Submit molecule for ADMET prediction
response = requests.post('https://admetlab3.scbdd.com/api/predict', 
    json={'smiles': 'CC(=O)Oc1ccccc1C(=O)O'})

results = response.json()
# Returns: Caco-2 permeability, CYP inhibition, hERG toxicity,
# blood-brain barrier penetration, plasma protein binding, etc.
```

### Our scoring composite

Each candidate molecule gets a **multi-dimensional score**:

```python
candidate_score = {
    "binding_affinity": -8.7,      # AutoDock Vina (kcal/mol)
    "qed": 0.72,                    # Drug-likeness (0-1)
    "sa_score": 2.8,                # Synthetic accessibility (1-10)
    "lipinski_violations": 0,       # Rule of Five (0-4)
    "admet": {
        "absorption": "high",
        "metabolism_risk": "low",
        "cardiotoxicity": "negative",
        "hepatotoxicity": "negative"
    },
    "novelty": 0.85,                # How different from known drugs (0-1)
    "overall_rank": 3                # Composite ranking
}
```

---

## Chapter 9: The Loop — Reinforcement Learning for Drug Design

### Why this chapter is the most important

Everything before this chapter describes individual tools. This chapter describes how they **talk to each other**. The feedback loop is the product. Without it, you have a collection of scripts. With it, you have a drug discovery engine.

### Reinforcement Learning in 60 seconds

RL is a learning paradigm where an **agent** takes **actions** in an **environment** and receives **rewards**:

```
Traditional ML:  data → model → prediction
RL:              action → environment → reward → better action → ...
```

In our context:

| RL concept | Drug discovery equivalent |
|------------|--------------------------|
| Agent | REINVENT4's neural network |
| Action | Generate a molecule (SMILES string) |
| Environment | The scoring pipeline (docking + ADMET + drug-likeness) |
| Reward | Composite score of the generated molecule |
| Policy | The probability distribution over possible SMILES tokens |

### The feedback loop — step by step

```
ITERATION 1:
┌──────────┐     ┌──────────┐     ┌──────────┐     ┌──────────┐
│ REINVENT4│────▶│  128 new │────▶│  Score   │────▶│  Reward  │
│ generates│     │ molecules│     │  each    │     │  signal  │──┐
└──────────┘     └──────────┘     └──────────┘     └──────────┘  │
      ▲                                                           │
      └───────────────────────────────────────────────────────────┘
                        (update neural network weights)

ITERATION 2:
  → REINVENT4 generates molecules BIASED toward what scored well
  → Scores improve
  → Repeat

ITERATION 100:
  → Generator has learned: "for THIS protein, molecules with
     [aromatic ring here, H-bond donor there, this shape] score best"
  → Top molecules are genuine drug candidates
```

### The scoring function — our secret sauce

The scoring function is where we have design freedom. REINVENT4 is agnostic — it optimizes whatever score you give it. Our composite score:

```python
def score_molecule(smiles, protein_structure, binding_pocket):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return 0.0  # Invalid molecule
    
    # Gate 1: Basic drug-likeness (fast, eliminates junk early)
    if Descriptors.MolWt(mol) > 600:
        return 0.1
    if qed(mol) < 0.2:
        return 0.1
    
    # Gate 2: Binding affinity (expensive, only for promising molecules)
    docking_score = run_autodock_vina(mol, protein_structure, binding_pocket)
    
    # Gate 3: ADMET (API call, only for top candidates)
    admet = run_admetlab(smiles)
    
    # Composite
    score = (
        normalize(docking_score) * 0.40 +  # Binding is most important
        qed(mol) * 0.20 +                   # Drug-likeness
        normalize(admet['safety']) * 0.25 +  # Safety
        novelty(mol) * 0.10 +               # Not a known molecule
        (1 - sa_score(mol)/10) * 0.05       # Synthesizability
    )
    return score
```

### The gated approach saves compute

Docking is expensive (~1-5 seconds per molecule). ADMET API calls have rate limits. By filtering with fast checks first, we only dock the promising ~20% of each batch:

```
128 molecules generated
    → 100 pass basic validity check (RDKit parse)
    → 45 pass Lipinski/QED filters
    → 45 get docked (saves 55 docking runs)
    → 15 score well in docking
    → 15 get ADMET profiled
    → 5 are strong candidates
    → All 128 get a score (0.0–1.0) fed back to REINVENT4
```

### How many iterations?

Typical REINVENT4 runs:

| Iterations | What happens |
|------------|-------------|
| 1–10 | Random exploration, mostly garbage |
| 10–50 | Model starts biasing toward valid, drug-like molecules |
| 50–100 | Binding scores improve significantly |
| 100–200 | Convergence — top candidates stabilize |
| 200+ | Diminishing returns, risk of mode collapse |

For our demo, **100 iterations** with **128 molecules per batch** = 12,800 molecules evaluated. The top 10 from the final iteration are our candidates.

### Mode collapse — the trap

If the scoring function is too narrow, the generator collapses to producing the same molecule over time (or trivial variations). This is like overfitting. We prevent it with:

1. **Diversity penalty** — reduce score for molecules too similar to each other
2. **Novelty bonus** — reward molecules dissimilar to the training set
3. **Prior regularization** — REINVENT4 balances the agent against the prior network to prevent drift

---

## Chapter 10: The Platform — Wiring It All Together

### Architecture overview

```
┌─────────────────────────────────────────────────────┐
│                    React Frontend                     │
│  ┌───────────┐  ┌───────────┐  ┌───────────────────┐│
│  │ Variant   │  │ 3D Viewer │  │ Results Dashboard  ││
│  │ Input     │  │ (NGL)     │  │ (ranked candidates)││
│  └─────┬─────┘  └─────┬─────┘  └────────┬──────────┘│
└────────┼──────────────┼─────────────────┼────────────┘
         │              │                 │
    ─────┼──────────────┼─────────────────┼────── API
         │              │                 │
┌────────┼──────────────┼─────────────────┼────────────┐
│  ┌─────▼─────────────────────────────────▼─────────┐ │
│  │              FastAPI Backend                      │ │
│  │  POST /pipeline/start                            │ │
│  │  GET  /pipeline/{id}/status                      │ │
│  │  GET  /pipeline/{id}/results                     │ │
│  │  GET  /structure/{uniprot_id}                    │ │
│  │  GET  /variants/{gene}/assess                    │ │
│  └─────────────────────┬───────────────────────────┘ │
│                        │                              │
│  ┌─────────────────────▼───────────────────────────┐ │
│  │              Job Queue (BullMQ)                   │ │
│  │  ┌─────────┐ ┌──────────┐ ┌───────────────────┐ │ │
│  │  │ Variant │ │ Structure│ │ Generation Loop    │ │ │
│  │  │ Analysis│ │ Fetch    │ │ (REINVENT4+Vina)  │ │ │
│  │  └─────────┘ └──────────┘ └───────────────────┘ │ │
│  └─────────────────────────────────────────────────┘ │
│                                                       │
│  ┌─────────────────────────────────────────────────┐ │
│  │              Supabase                            │ │
│  │  Users │ Pipelines │ Results │ Molecules         │ │
│  └─────────────────────────────────────────────────┘ │
└───────────────────────────────────────────────────────┘
```

### The pipeline as a state machine

Each pipeline run progresses through stages:

```
CREATED → VARIANT_ANALYSIS → STRUCTURE_FETCH → GENERATION → SCORING → COMPLETE
              │                    │                │           │
              ▼                    ▼                ▼           ▼
           FAILED              FAILED            FAILED     FAILED
```

```python
class PipelineState(Enum):
    CREATED = "created"
    VARIANT_ANALYSIS = "variant_analysis"
    STRUCTURE_FETCH = "structure_fetch"
    GENERATION = "generation"
    SCORING = "scoring"
    COMPLETE = "complete"
    FAILED = "failed"

class Pipeline:
    id: str
    state: PipelineState
    input: PipelineInput
    variant_results: Optional[VariantAssessment]
    structure: Optional[ProteinStructure]
    generation_progress: Optional[GenerationProgress]  # iteration X of Y
    results: Optional[List[RankedCandidate]]
    error: Optional[str]
    created_at: datetime
    updated_at: datetime
```

### API design

```
POST /api/pipeline
  Body: { gene: "COL5A1", variant: "G1489R", vcf_file?: File }
  Returns: { pipeline_id: "abc-123" }

GET /api/pipeline/{id}
  Returns: { state: "generation", progress: { iteration: 45, total: 100 } }

GET /api/pipeline/{id}/results
  Returns: { candidates: [...], visualization_data: {...} }

GET /api/structure/{uniprot_id}
  Returns: { pdb_url: "...", confidence_scores: [...] }

GET /api/variants/{gene}/assess
  Body: { variants: [{ pos: 1489, ref: "G", alt: "R" }] }
  Returns: { assessments: [{ pathogenicity: 0.92, source: "alphamissense" }] }
```

### Real-time progress

The generation loop takes minutes to hours. Users need real-time feedback:

```typescript
// Frontend: subscribe to pipeline updates
const eventSource = new EventSource(`/api/pipeline/${id}/stream`);

eventSource.onmessage = (event) => {
  const data = JSON.parse(event.data);
  // { iteration: 45, best_score: -8.7, molecules_evaluated: 5760 }
  updateProgressBar(data.iteration / data.total_iterations);
  updateBestScore(data.best_score);
};
```

### The data model

```sql
-- Core tables
CREATE TABLE pipelines (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  gene VARCHAR NOT NULL,
  variant VARCHAR,
  state VARCHAR NOT NULL DEFAULT 'created',
  config JSONB,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE candidates (
  id UUID PRIMARY KEY,
  pipeline_id UUID REFERENCES pipelines(id),
  smiles VARCHAR NOT NULL,
  binding_affinity FLOAT,
  qed_score FLOAT,
  sa_score FLOAT,
  admet_profile JSONB,
  overall_rank INTEGER,
  iteration INTEGER,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE variant_assessments (
  id UUID PRIMARY KEY,
  pipeline_id UUID REFERENCES pipelines(id),
  gene VARCHAR NOT NULL,
  position INTEGER,
  ref_aa VARCHAR,
  alt_aa VARCHAR,
  alphamissense_score FLOAT,
  clinvar_significance VARCHAR,
  gnomad_frequency FLOAT
);
```

---

## Chapter 11: The First Mission — COL5A1 and Hypermobility

### Why COL5A1?

**Ehlers-Danlos Syndrome, classical type (cEDS)** is caused by mutations in the COL5A1 gene. It affects collagen — the most abundant protein in the human body, providing structural integrity to skin, joints, blood vessels, and organs.

Patients experience:
- Hyper-extensible skin
- Joint hypermobility and chronic dislocations
- Fragile tissues that bruise and tear easily
- Chronic pain
- Poor wound healing

There is **no cure** and **no targeted treatment**. Current management is limited to physical therapy, pain management, and avoiding activities that stress joints. This is a disease with a known genetic cause, a known protein structure, and zero drug therapies.

### The biology

COL5A1 encodes the alpha-1 chain of **type V collagen**. Collagen has a distinctive structure:

```
Three chains wind together into a rope-like triple helix:

Chain 1: ─Gly─Pro─Hyp─Gly─Ala─Hyp─Gly─Pro─Hyp─
Chain 2: ─Gly─Pro─Hyp─Gly─Ala─Hyp─Gly─Pro─Hyp─
Chain 3: ─Gly─Pro─Hyp─Gly─Ala─Hyp─Gly─Pro─Hyp─

The Gly-X-Y repeat is mandatory. Glycine (Gly) at every
third position is the ONLY amino acid small enough to fit
in the center of the triple helix.
```

When a missense variant replaces glycine with a larger amino acid:

```
Normal:  ─Gly─Pro─Hyp─    Mutant:  ─Arg─Pro─Hyp─
              │                         │
         (fits perfectly)          (too large → helix disrupted)
```

The result: collagen that forms but is structurally compromised. It's not missing — it's defective.

### What our pipeline does for COL5A1

```
Step 1: Variant Analysis
  Input: COL5A1 c.4465G>A (p.Gly1489Arg)
  AlphaMissense: 0.96 pathogenic
  ClinVar: Pathogenic (3 submissions)
  gnomAD: Not found (extremely rare)
  → Confirmed pathogenic glycine substitution

Step 2: Structure
  Fetch AlphaFold structure for P20908 (COL5A1)
  Map Gly1489 position → identify local structural impact
  Identify nearest binding pockets

Step 3: Generation
  REINVENT4 generates molecules targeting the disrupted region
  Goal: find a molecule that:
  - Binds near the glycine substitution site
  - Stabilizes the local triple helix structure
  - Has drug-like properties (can be taken as a pill or injection)

Step 4: Scoring
  AutoDock Vina: binding affinity to the disrupted region
  RDKit: drug-likeness, synthesizability
  ADMETlab: safety profile

Step 5: Output
  Top 10 ranked candidates
  3D visualization: protein + mutation site + bound molecule
  Clinical report: "These molecules show potential for stabilizing
  the disrupted collagen triple helix at position 1489"
```

### What this enables

This pipeline doesn't produce a drug. It produces **leads** — starting points for real drug development. But those starting points currently take pharma companies 2–3 years and millions of dollars to find. We're generating them in hours.

For a clinician or rare-disease researcher, this means:
- **Research tool** — explore which molecular scaffolds could work for their patients
- **Grant applications** — computationally validated candidates for collagen stabilization
- **Collaboration leverage** — take leads to a chemistry lab for synthesis and testing
- **Publication material** — a novel computational approach to EDS therapeutics

### The bigger picture

COL5A1 is the first target. But the pipeline is **gene-agnostic**. Change the input, get different candidates:

```
COL5A1 → collagen stabilizers for EDS
BRCA1  → tumor suppressor enhancers for breast cancer
CFTR   → chloride channel correctors for cystic fibrosis
HTT    → huntingtin aggregation inhibitors for Huntington's
```

Every genetic disease with a known protein target is a potential use case. That's thousands of diseases. Most have no targeted therapy.

---

## Glossary

| Term | Definition |
|------|-----------|
| **ADMET** | Absorption, Distribution, Metabolism, Excretion, Toxicity — the safety profile of a drug candidate |
| **AlphaFold** | DeepMind's protein structure prediction system; DB contains 200M+ structures |
| **AlphaMissense** | DeepMind's pathogenicity predictor for missense variants |
| **Amino acid** | Building block of proteins; 20 types, encoded by DNA codons |
| **AutoDock Vina** | Open-source molecular docking software |
| **Binding affinity** | Strength of interaction between a molecule and a protein; measured in kcal/mol |
| **ClinVar** | NCBI database of clinically reported genetic variants |
| **Codon** | Three-base DNA sequence encoding one amino acid |
| **De novo design** | Generating entirely new molecules from scratch |
| **Docking** | Computational simulation of molecule-protein binding |
| **EDS** | Ehlers-Danlos Syndrome — connective tissue disorder |
| **Frameshift** | Insertion/deletion mutation that shifts the DNA reading frame |
| **gnomAD** | Genome Aggregation Database — population variant frequencies |
| **Lipinski's Rule of Five** | Guidelines for oral drug bioavailability |
| **LogP** | Partition coefficient — measures lipophilicity (fat-solubility) |
| **Meeko** | Library bridging RDKit and AutoDock formats |
| **Missense variant** | DNA change that alters one amino acid in the protein |
| **Mode collapse** | When a generative model produces only one type of output |
| **NGL Viewer** | Open-source JavaScript library for 3D molecular visualization |
| **PDB** | Protein Data Bank — repository of experimentally determined structures |
| **pLDDT** | Per-residue confidence score in AlphaFold predictions (0–100) |
| **QED** | Quantitative Estimate of Drug-likeness (0–1) |
| **RDKit** | Open-source cheminformatics library |
| **REINVENT4** | AstraZeneca's open-source RL platform for molecular generation |
| **RL** | Reinforcement Learning — learning by reward/penalty feedback |
| **SA Score** | Synthetic Accessibility score (1–10; lower = easier to make) |
| **Scaffold hopping** | Designing molecules with different core structures but similar activity |
| **SMILES** | Simplified Molecular Input Line Entry System — text encoding of molecules |
| **UniProt** | Database of protein sequences and annotations |
| **VCF** | Variant Call Format — standard file format for genetic variants |

---

*This book is a living document. It will evolve as the platform evolves.*
