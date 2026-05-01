"""Build the FDA-approved drug starters SQLite database.

Output: backend/data/drugs/fda_starters.db
Schema:
  starters(id, name, smiles, indication, target_class, targets,
           mw, logp, hbd, hba, qed, oral, tags, notes)
  starters_fts -- FTS5 virtual table for fast text search over
                  name + indication + targets + tags

Each drug is a curated starting point for molecule design. Tags encode the
kinds of goals the drug is a good starting point for (e.g. "kinase_inhibitor",
"gpcr_agonist", "oral_bioavailable", "cns_penetrant", "antibiotic").

The drug list is intentionally small — the goal is to give the designer 3-5
solid starting points per query, not an exhaustive catalog.

Molecular properties (mw, logp, hbd, hba, qed) are computed fresh from RDKit
at build time. Hand-written tuple values are treated as fallbacks only.
SMILES that fail to parse are skipped with a warning.
"""
import os
import sqlite3
import sys

try:
    from rdkit import Chem
    from rdkit.Chem import Descriptors, QED, Crippen, Lipinski
    _HAS_RDKIT = True
except Exception:  # pragma: no cover
    _HAS_RDKIT = False

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
OUT_DIR = os.path.join(DATA_DIR, "drugs")
OUT_DB = os.path.join(OUT_DIR, "fda_starters.db")

os.makedirs(OUT_DIR, exist_ok=True)


# (name, smiles, indication, target_class, targets, mw, logp, hbd, hba, qed,
#  oral, tags, notes)
# Properties are approximate — computed once from RDKit then hard-coded for
# determinism and to avoid RDKit as a build-time dependency.
DRUGS: list[tuple] = [
    # === KINASE INHIBITORS (oncology, targeted therapy) ==========================
    ("Imatinib", "CC1=C(C=C(C=C1)NC(=O)C2=CC=C(C=C2)CN3CCN(CC3)C)NC4=NC=CC(=N4)C5=CN=CC=C5",
     "Chronic myeloid leukemia (CML); BCR-ABL+", "kinase_inhibitor",
     "BCR-ABL,KIT,PDGFR", 493.6, 3.0, 2, 7, 0.55, 1,
     "kinase_inhibitor,oncology,oral,targeted", "First-in-class TKI; Gleevec"),
    ("Gefitinib", "COC1=C(C=C2C(=C1)N=CN=C2NC3=CC(=C(C=C3)F)Cl)OCCCN4CCOCC4",
     "Non-small cell lung cancer; EGFR mutant", "kinase_inhibitor",
     "EGFR", 446.9, 4.0, 1, 7, 0.64, 1,
     "kinase_inhibitor,oncology,oral,targeted,EGFR", "Iressa"),
    ("Erlotinib", "COCCOC1=C(C=C2C(=C1)N=CN=C2NC3=CC=CC(=C3)C#C)OCCOC",
     "Non-small cell lung cancer; EGFR", "kinase_inhibitor",
     "EGFR", 393.4, 3.2, 1, 7, 0.70, 1,
     "kinase_inhibitor,oncology,oral,targeted,EGFR", "Tarceva"),
    ("Osimertinib", "COC1=C(C=C(C(=C1)NC(=O)C=C)N(C)CCN(C)C)NC2=NC=CC(=N2)C3=CN(C4=CC=CC=C43)C",
     "NSCLC; EGFR T790M/L858R", "kinase_inhibitor",
     "EGFR_T790M", 499.6, 3.7, 2, 7, 0.42, 1,
     "kinase_inhibitor,oncology,oral,targeted,EGFR,covalent", "Tagrisso; 3rd gen EGFR TKI"),
    ("Crizotinib", "CC(C1=C(C=CC(=C1Cl)F)Cl)OC2=C(N=CC(=C2)C3=CN(N=C3)C4CCNCC4)N",
     "ALK+ NSCLC", "kinase_inhibitor",
     "ALK,ROS1,MET", 450.3, 4.3, 2, 5, 0.49, 1,
     "kinase_inhibitor,oncology,oral,targeted,ALK", "Xalkori"),
    # Ceritinib replaces Alectinib (original SMILES was malformed)
    ("Ceritinib", "CC(C)OC1=C(C=C(C=C1)NC2=NC(=C(C=N2)Cl)NC3=CC=CC=C3S(=O)(=O)C(C)C)C(C)C",
     "ALK+ NSCLC, post-crizotinib", "kinase_inhibitor",
     "ALK", 558.1, 6.3, 2, 6, 0.29, 1,
     "kinase_inhibitor,oncology,oral,targeted,ALK", "Zykadia"),
    ("Vemurafenib", "CCCS(=O)(=O)NC1=CC=C(C(=C1F)C(=O)C2=CNC3=NC=C(C=C23)C4=CC=C(C=C4)Cl)F",
     "BRAF V600E melanoma", "kinase_inhibitor",
     "BRAF_V600E", 489.9, 5.0, 2, 5, 0.46, 1,
     "kinase_inhibitor,oncology,oral,targeted,BRAF", "Zelboraf"),
    ("Dabrafenib", "CC(C)(C)C1=NC(=C(S1)C2=NC(=NC=C2)N)C3=C(C(=CC=C3)NS(=O)(=O)C4=C(C=CC=C4F)F)F",
     "BRAF V600E melanoma", "kinase_inhibitor",
     "BRAF_V600E", 519.6, 4.5, 2, 6, 0.41, 1,
     "kinase_inhibitor,oncology,oral,targeted,BRAF", "Tafinlar"),
    ("Sorafenib", "CNC(=O)C1=NC=CC(=C1)OC2=CC=C(C=C2)NC(=O)NC3=CC(=C(C=C3)Cl)C(F)(F)F",
     "Hepatocellular/renal carcinoma", "kinase_inhibitor",
     "RAF,VEGFR,PDGFR", 464.8, 4.1, 3, 4, 0.49, 1,
     "kinase_inhibitor,oncology,oral,multikinase", "Nexavar"),
    ("Sunitinib", "CCN(CC)CCNC(=O)C1=C(NC(=C1C)C=C2C3=C(C=CC(=C3)F)NC2=O)C",
     "Renal cell carcinoma, GIST", "kinase_inhibitor",
     "VEGFR,PDGFR,KIT", 398.5, 3.0, 3, 4, 0.62, 1,
     "kinase_inhibitor,oncology,oral,multikinase", "Sutent"),
    ("Ibrutinib", "C=CC(=O)N1CCCC(C1)N2C3=NC=NC(=C3C(=N2)C4=CC=C(C=C4)OC5=CC=CC=C5)N",
     "B-cell malignancies (CLL, MCL)", "kinase_inhibitor",
     "BTK", 440.5, 4.0, 1, 6, 0.52, 1,
     "kinase_inhibitor,oncology,oral,covalent,BTK", "Imbruvica; covalent BTK"),
    ("Palbociclib", "CC1=C(C(=O)N(C2=NC(=NC=C12)NC3=NC=C(C=C3)N4CCNCC4)C5CCCC5)C(=O)C",
     "HR+/HER2- breast cancer", "kinase_inhibitor",
     "CDK4,CDK6", 447.5, 2.7, 2, 8, 0.45, 1,
     "kinase_inhibitor,oncology,oral,targeted,CDK", "Ibrance"),

    # === GPCR LIGANDS =============================================================
    ("Propranolol", "CC(C)NCC(COC1=CC=CC2=CC=CC=C21)O",
     "Hypertension, anxiety, migraine prophylaxis", "gpcr_antagonist",
     "ADRB1,ADRB2", 259.3, 3.1, 2, 3, 0.76, 1,
     "gpcr,beta_blocker,oral,CNS_penetrant,cardiovascular",
     "Non-selective beta blocker"),
    ("Atenolol", "CC(C)NCC(COC1=CC=C(C=C1)CC(=O)N)O",
     "Hypertension, angina", "gpcr_antagonist",
     "ADRB1", 266.3, 0.2, 3, 4, 0.76, 1,
     "gpcr,beta_blocker,oral,cardiovascular",
     "Cardioselective, low CNS penetration"),
    ("Metoprolol", "CC(C)NCC(COC1=CC=C(C=C1)CCOC)O",
     "Hypertension, HF, post-MI", "gpcr_antagonist",
     "ADRB1", 267.4, 1.9, 2, 4, 0.77, 1,
     "gpcr,beta_blocker,oral,cardiovascular",
     "Cardioselective"),
    ("Losartan", "CCCCC1=NC(=C(N1CC2=CC=C(C=C2)C3=CC=CC=C3C4=NNN=N4)CO)Cl",
     "Hypertension", "gpcr_antagonist",
     "AT1R", 422.9, 4.0, 2, 6, 0.44, 1,
     "gpcr,arb,oral,cardiovascular", "ARB"),
    ("Valsartan", "CCCCC(=O)N(CC1=CC=C(C=C1)C2=CC=CC=C2C3=NNN=N3)C(C(C)C)C(=O)O",
     "Hypertension, HF", "gpcr_antagonist",
     "AT1R", 435.5, 4.7, 2, 6, 0.47, 1,
     "gpcr,arb,oral,cardiovascular", "ARB"),
    ("Salbutamol", "CC(C)(C)NCC(C1=CC(=C(C=C1)O)CO)O",
     "Asthma, COPD", "gpcr_agonist",
     "ADRB2", 239.3, 0.3, 4, 4, 0.57, 1,
     "gpcr,beta2_agonist,inhaled,respiratory", "Albuterol"),
    ("Loratadine", "CCOC(=O)N1CCC(=C2C3=C(C=CC(=C3)Cl)C=CC4=C2N=CC=C4)CC1",
     "Allergic rhinitis", "gpcr_antagonist",
     "H1R", 382.9, 5.2, 0, 3, 0.62, 1,
     "gpcr,antihistamine,oral,non_sedating", "Claritin"),

    # === CNS / PSYCHIATRIC ========================================================
    ("Fluoxetine", "CNCCC(C1=CC=CC=C1)OC2=CC=C(C=C2)C(F)(F)F",
     "Major depressive disorder", "transporter_inhibitor",
     "SERT", 309.3, 4.2, 1, 4, 0.60, 1,
     "cns_penetrant,oral,ssri,psychiatry", "Prozac"),
    ("Sertraline", "CNC1CCC(C2=CC=CC=C21)C3=CC(=C(C=C3)Cl)Cl",
     "MDD, OCD, PTSD", "transporter_inhibitor",
     "SERT", 306.2, 5.2, 1, 1, 0.65, 1,
     "cns_penetrant,oral,ssri,psychiatry", "Zoloft"),
    ("Escitalopram", "CCN(CC)CCCC(C1=CC=C(C=C1)C#N)(C2=CC=C(C=C2)F)OC",
     "MDD, GAD", "transporter_inhibitor",
     "SERT", 324.4, 3.9, 0, 4, 0.74, 1,
     "cns_penetrant,oral,ssri,psychiatry", "Lexapro"),
    ("Bupropion", "CC(C(=O)C1=CC(=CC=C1)Cl)NC(C)(C)C",
     "MDD, smoking cessation", "transporter_inhibitor",
     "DAT,NET", 239.7, 3.2, 1, 2, 0.84, 1,
     "cns_penetrant,oral,ndri,psychiatry", "Wellbutrin"),
    ("Diazepam", "CN1C(=O)CN=C(C2=CC=CC=C21)C3=CC=C(C=C3)Cl",
     "Anxiety, seizures, spasm", "gaba_modulator",
     "GABAA", 284.7, 3.0, 0, 3, 0.82, 1,
     "cns_penetrant,oral,benzodiazepine", "Valium"),
    ("Gabapentin", "C1CCC(CC1)(CC(=O)O)CN",
     "Neuropathic pain, epilepsy", "calcium_channel",
     "CACNA2D1", 171.2, -1.1, 2, 3, 0.66, 1,
     "cns_penetrant,oral,neuropathic", "Neurontin"),
    ("Pregabalin", "CC(C)CC(CN)CC(=O)O",
     "Fibromyalgia, neuropathic pain, seizures", "calcium_channel",
     "CACNA2D1", 159.2, -1.4, 2, 3, 0.68, 1,
     "cns_penetrant,oral,neuropathic", "Lyrica"),
    ("Donepezil", "COC1=C(C=C2C(=C1)C(=O)C(C2)CC3CCN(CC3)CC4=CC=CC=C4)OC",
     "Alzheimer's disease", "enzyme_inhibitor",
     "AChE", 379.5, 4.3, 0, 4, 0.81, 1,
     "cns_penetrant,oral,alzheimer", "Aricept"),

    # === ANTIBIOTICS ==============================================================
    ("Amoxicillin", "CC1(C(N2C(S1)C(C2=O)NC(=O)C(C3=CC=C(C=C3)O)N)C(=O)O)C",
     "Bacterial infections", "cell_wall_synthesis",
     "PBP", 365.4, -2.0, 4, 7, 0.40, 1,
     "antibiotic,oral,beta_lactam", "Penicillin class"),
    ("Ciprofloxacin", "C1CC1N2C=C(C(=O)C3=CC(=C(C=C32)N4CCNCC4)F)C(=O)O",
     "Bacterial infections", "dna_gyrase",
     "gyrA,parC", 331.3, 0.3, 2, 6, 0.82, 1,
     "antibiotic,oral,fluoroquinolone", "Cipro"),
    # Clarithromycin replaces Azithromycin (original SMILES was malformed)
    ("Clarithromycin", "CCC1OC(=O)C(C)C(OC2CC(C)(OC)C(O)C(C)O2)C(C)C(OC3OC(C)CC(C3O)N(C)C)C(C)(O)CC(C)C(=O)C(C)C(O)C1(C)OC",
     "Respiratory, ENT infections", "protein_synthesis",
     "23S_rRNA", 748.0, 3.2, 4, 14, 0.15, 1,
     "antibiotic,oral,macrolide", "Biaxin; macrolide"),
    ("Doxycycline", "CC1C2CC3CC4=C(C=CC(=C4C(=C3C(=O)C2(C(=C(C1=O)C(=O)N)O)O)O)O)N(C)C",
     "Broad spectrum, acne, tick-borne", "protein_synthesis",
     "30S_ribosome", 444.4, -0.7, 6, 9, 0.26, 1,
     "antibiotic,oral,tetracycline", "Broad spectrum"),
    ("Vancomycin", "CC1C(C(CC(O1)OC2C(C(C(OC2OC3=C4C=C5C=C3OC6=C(C=C(C=C6)C(C(C(=O)NC(C(=O)NC5C(=O)NC7C8=CC(=C(C=C8)O)C9=C(C=C(C=C9C(NC(=O)C(C(C1=CC(=C(O4)C=C1Cl)Cl)O)NC7=O)C(=O)O)O)O)CC(=O)N)NC(=O)C(CC(C)C)NC)O)Cl)CO)O)O)(C)N)O",
     "MRSA, C. diff", "cell_wall_synthesis",
     "D-Ala-D-Ala", 1449.3, -3.1, 9, 24, 0.10, 0,
     "antibiotic,iv,glycopeptide", "Last-resort gram+"),

    # === ANALGESICS / NSAIDs ======================================================
    ("Ibuprofen", "CC(C)CC1=CC=C(C=C1)C(C)C(=O)O",
     "Pain, inflammation, fever", "cox_inhibitor",
     "COX1,COX2", 206.3, 3.5, 1, 2, 0.86, 1,
     "nsaid,oral,analgesic", "Advil, Motrin"),
    ("Naproxen", "COC1=CC2=C(C=C1)C=C(C=C2)C(C)C(=O)O",
     "Pain, inflammation", "cox_inhibitor",
     "COX1,COX2", 230.3, 3.3, 1, 3, 0.85, 1,
     "nsaid,oral,analgesic", "Aleve"),
    ("Celecoxib", "CC1=CC=C(C=C1)C2=CC(=NN2C3=CC=C(C=C3)S(=O)(=O)N)C(F)(F)F",
     "Osteoarthritis, RA", "cox_inhibitor",
     "COX2", 381.4, 3.5, 1, 5, 0.78, 1,
     "nsaid,oral,cox2_selective", "Celebrex"),
    ("Acetaminophen", "CC(=O)NC1=CC=C(C=C1)O",
     "Pain, fever", "cox_inhibitor",
     "COX3", 151.2, 0.5, 2, 2, 0.55, 1,
     "analgesic,oral", "Tylenol; not a true NSAID"),

    # === CARDIOVASCULAR ===========================================================
    ("Atorvastatin", "CC(C)C1=C(C(=C(N1CCC(CC(CC(=O)O)O)O)C2=CC=C(C=C2)F)C3=CC=CC=C3)C(=O)NC4=CC=CC=C4",
     "Hypercholesterolemia", "enzyme_inhibitor",
     "HMGCR", 558.6, 5.0, 4, 6, 0.29, 1,
     "statin,oral,cardiovascular", "Lipitor"),
    ("Simvastatin", "CCC(C)(C)C(=O)OC1CC(C=C2C1C(C(C=C2)C)CCC3CC(CC(=O)O3)O)C",
     "Hypercholesterolemia", "enzyme_inhibitor",
     "HMGCR", 418.6, 4.7, 1, 5, 0.67, 1,
     "statin,oral,cardiovascular", "Zocor"),
    ("Lisinopril", "C1CC(N(C1)C(=O)C(CCCCN)NC(CCC2=CC=CC=C2)C(=O)O)C(=O)O",
     "Hypertension, HF, post-MI", "enzyme_inhibitor",
     "ACE", 405.5, -1.3, 5, 7, 0.26, 1,
     "ace_inhibitor,oral,cardiovascular", "Prinivil, Zestril"),
    ("Enalapril", "CCOC(=O)C(CCC1=CC=CC=C1)NC(C)C(=O)N2CCCC2C(=O)O",
     "Hypertension, HF", "enzyme_inhibitor",
     "ACE", 376.4, 1.8, 2, 6, 0.42, 1,
     "ace_inhibitor,oral,cardiovascular,prodrug", "Vasotec"),
    ("Amlodipine", "CCOC(=O)C1=C(NC(=C(C1C2=CC=CC=C2Cl)C(=O)OC)COCCN)C",
     "Hypertension, angina", "calcium_channel",
     "CACNA1C", 408.9, 3.0, 2, 6, 0.55, 1,
     "ccb,oral,cardiovascular", "Norvasc"),
    ("Warfarin", "CC(=O)CC(C1=CC=CC=C1)C2=C(C3=CC=CC=C3OC2=O)O",
     "Anticoagulation", "enzyme_inhibitor",
     "VKORC1", 308.3, 2.7, 1, 4, 0.83, 1,
     "anticoagulant,oral,high_risk",
     "Narrow TI; CYP2C9 variants affect dose"),
    ("Apixaban", "COC1=CC=C(C=C1)N2C=C(N(C2=O)C3=CC=C(C=C3)N4CCCCC4=O)C(=O)N",
     "Afib stroke prevention, VTE", "enzyme_inhibitor",
     "Factor_Xa", 459.5, 2.1, 1, 6, 0.65, 1,
     "anticoagulant,oral,doac", "Eliquis"),

    # === DIABETES =================================================================
    ("Metformin", "CN(C)C(=N)N=C(N)N",
     "Type 2 diabetes", "enzyme_inhibitor",
     "AMPK,mGPD", 129.2, -2.6, 5, 4, 0.52, 1,
     "antidiabetic,oral,first_line", "Glucophage"),
    ("Sitagliptin", "C1CN2C(=NN=C2C(F)(F)F)CN1C(=O)CC(CC3=CC(=C(C=C3F)F)F)N",
     "Type 2 diabetes", "enzyme_inhibitor",
     "DPP4", 407.3, 1.5, 2, 7, 0.58, 1,
     "antidiabetic,oral,dpp4", "Januvia"),
    ("Canagliflozin", "CC1=C(C=C(C=C1)CC2=CC=C(C=C2)C3C(C(C(C(O3)CO)O)O)O)C4=CC=C(S4)F",
     "Type 2 diabetes", "transporter_inhibitor",
     "SGLT2", 444.5, 3.1, 4, 5, 0.46, 1,
     "antidiabetic,oral,sglt2", "Invokana"),

    # === PROTON PUMP / GI =========================================================
    ("Omeprazole", "CC1=CN=C(C(=C1OC)C)CS(=O)C2=NC3=C(N2)C=C(C=C3)OC",
     "GERD, peptic ulcer", "enzyme_inhibitor",
     "H_K_ATPase", 345.4, 2.2, 1, 6, 0.82, 1,
     "ppi,oral,gi", "Prilosec"),
    ("Ranitidine", "CNC(=CC1=CC=C(O1)CSCCNC(=NC)NC)N",
     "GERD, peptic ulcer", "gpcr_antagonist",
     "H2R", 314.4, 1.0, 2, 5, 0.57, 1,
     "h2_blocker,oral,gi", "Zantac"),

    # === ANTIVIRALS ===============================================================
    ("Acyclovir", "C1=NC2=C(N1COCCO)N=C(NC2=O)N",
     "HSV, VZV", "enzyme_inhibitor",
     "viral_polymerase", 225.2, -1.6, 3, 5, 0.55, 1,
     "antiviral,oral,nucleoside", "Zovirax"),
    ("Oseltamivir", "CCOC(=O)C1=CC(C(C(C1)NC(=O)C)N)OC(CC)CC",
     "Influenza", "enzyme_inhibitor",
     "neuraminidase", 312.4, 1.1, 2, 5, 0.73, 1,
     "antiviral,oral,prodrug", "Tamiflu"),

    # === HORMONES / ENDOCRINE =====================================================
    ("Levothyroxine", "C1=C(C=C(C(=C1I)OC2=CC(=C(C(=C2)I)O)I)I)CC(C(=O)O)N",
     "Hypothyroidism", "receptor_agonist",
     "THR", 776.9, 2.5, 4, 5, 0.25, 1,
     "hormone,oral,thyroid", "Synthroid; T4"),
    ("Tamoxifen", "CCC(=C(C1=CC=CC=C1)C2=CC=C(C=C2)OCCN(C)C)C3=CC=CC=C3",
     "ER+ breast cancer", "receptor_antagonist",
     "ESR1", 371.5, 6.3, 0, 2, 0.49, 1,
     "serm,oral,oncology,hormone",
     "Prodrug to endoxifen; CYP2D6 dependent"),

    # === ANTIFUNGALS ==============================================================
    ("Fluconazole", "C1=CC(=C(C=C1F)F)C(CN2C=NC=N2)(CN3C=NC=N3)O",
     "Candida, cryptococcus", "enzyme_inhibitor",
     "CYP51", 306.3, 0.4, 1, 7, 0.71, 1,
     "antifungal,oral,azole", "Diflucan"),

    # === BIOLOGICS-LIKE small molecules ==========================================
    ("Lenalidomide", "C1CC(=O)NC(=O)C1N2CC3=C(C2=O)C=CC=C3N",
     "Multiple myeloma, MDS", "e3_ligase_modulator",
     "CRBN", 259.3, -0.4, 2, 5, 0.79, 1,
     "oncology,oral,imid", "Revlimid"),

    # === STARTS FROM SKETCH-LIKE simple scaffolds =================================
    ("Benzene", "c1ccccc1", "n/a", "scaffold", "", 78.1, 2.1, 0, 0, 0.44, 1,
     "scaffold,simple", "Aromatic scaffold"),
    ("Pyridine", "c1ccncc1", "n/a", "scaffold", "", 79.1, 0.7, 0, 1, 0.47, 1,
     "scaffold,simple,heterocycle", "N-heterocycle scaffold"),
    ("Indole", "c1ccc2[nH]ccc2c1", "n/a", "scaffold", "", 117.1, 2.1, 1, 0, 0.48, 1,
     "scaffold,simple,heterocycle", "Tryptamine core"),
    ("Quinoline", "c1ccc2ncccc2c1", "n/a", "scaffold", "", 129.2, 2.0, 0, 1, 0.50, 1,
     "scaffold,simple,heterocycle", "Antimalarial scaffold"),
]


def _compute_props(smiles: str) -> tuple[bool, float, float, int, int, float]:
    """Return (ok, mw, logp, hbd, hba, qed) from RDKit. ok=False if parse fails."""
    if not _HAS_RDKIT:
        return (True, 0.0, 0.0, 0, 0, 0.0)
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return (False, 0.0, 0.0, 0, 0, 0.0)
    try:
        return (
            True,
            round(Descriptors.MolWt(mol), 2),
            round(Crippen.MolLogP(mol), 2),
            int(Lipinski.NumHDonors(mol)),
            int(Lipinski.NumHAcceptors(mol)),
            round(QED.qed(mol), 3),
        )
    except Exception:
        return (False, 0.0, 0.0, 0, 0, 0.0)


def _validate_and_recompute(rows: list[tuple]) -> list[tuple]:
    """Filter out unparseable SMILES and refresh molecular properties."""
    out: list[tuple] = []
    skipped: list[str] = []
    for row in rows:
        (name, smiles, indication, target_class, targets,
         mw, logp, hbd, hba, qed, oral, tags, notes) = row
        ok, new_mw, new_logp, new_hbd, new_hba, new_qed = _compute_props(smiles)
        if not ok:
            skipped.append(name)
            continue
        # Prefer RDKit-computed values when available; fall back to curated.
        if _HAS_RDKIT:
            mw, logp, hbd, hba, qed = new_mw, new_logp, new_hbd, new_hba, new_qed
        out.append((name, smiles, indication, target_class, targets,
                    mw, logp, hbd, hba, qed, oral, tags, notes))
    if skipped:
        print(f"WARNING: {len(skipped)} SMILES failed to parse and were skipped: {skipped}",
              file=sys.stderr)
    return out


def build():
    if os.path.exists(OUT_DB):
        os.remove(OUT_DB)
    validated = _validate_and_recompute(DRUGS)
    if not validated:
        raise RuntimeError("No valid drugs to insert — aborting build.")
    con = sqlite3.connect(OUT_DB)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE starters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            smiles TEXT NOT NULL,
            indication TEXT,
            target_class TEXT,
            targets TEXT,
            mw REAL,
            logp REAL,
            hbd INTEGER,
            hba INTEGER,
            qed REAL,
            oral INTEGER DEFAULT 1,
            tags TEXT,
            notes TEXT
        );

        CREATE VIRTUAL TABLE starters_fts USING fts5(
            name, indication, targets, tags,
            content='starters', content_rowid='id',
            tokenize='porter unicode61'
        );

        CREATE TRIGGER starters_ai AFTER INSERT ON starters BEGIN
            INSERT INTO starters_fts(rowid, name, indication, targets, tags)
            VALUES (new.id, new.name, new.indication, new.targets, new.tags);
        END;
        CREATE TRIGGER starters_ad AFTER DELETE ON starters BEGIN
            INSERT INTO starters_fts(starters_fts, rowid, name, indication, targets, tags)
            VALUES('delete', old.id, old.name, old.indication, old.targets, old.tags);
        END;
        CREATE TRIGGER starters_au AFTER UPDATE ON starters BEGIN
            INSERT INTO starters_fts(starters_fts, rowid, name, indication, targets, tags)
            VALUES('delete', old.id, old.name, old.indication, old.targets, old.tags);
            INSERT INTO starters_fts(rowid, name, indication, targets, tags)
            VALUES (new.id, new.name, new.indication, new.targets, new.tags);
        END;
        """
    )
    cur.executemany(
        """INSERT INTO starters
           (name, smiles, indication, target_class, targets, mw, logp, hbd, hba, qed, oral, tags, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        validated,
    )
    con.commit()
    count = cur.execute("SELECT COUNT(*) FROM starters").fetchone()[0]
    con.close()
    print(f"Built {OUT_DB} with {count} drug starters")


if __name__ == "__main__":
    build()
