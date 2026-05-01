"""Curated multi-target benchmark suite for the Helix Designer feedback loop.

The point is to detect overfitting: if a platform improvement only helps
KRAS G12C and breaks every other target, the suite-level numbers will say
so. Each entry is an FDA-approved drug paired with its primary target,
spanning multiple mechanism classes (covalent kinase, reversible kinase,
GPCR, transporter, enzyme, etc.) so a single fix can be evaluated for
generality, not just for the one benchmark it was designed against.

Entries must be:
1. **FDA-approved** — so the SMILES is verifiable from PubChem
2. **Have a clear primary target gene** — so the structure_fetcher can pull
   a PDB / AlphaFold model
3. **Have a known pharmacophore** — required_feature_smarts the candidate
   must have in order to be biologically plausible
4. **Span mechanism classes** — covalent / reversible / allosteric / GPCR /
   transporter / enzyme / nuclear receptor

Each entry is a flat dict; no inheritance, no classes — easy to extend by
hand or by Opus subagents (see scripts/expand_benchmark_suite.py).
"""

# Mechanism class taxonomy used for per-class aggregation in the runner.
MECHANISM_CLASSES = {
    "covalent_kinase",     # acrylamide / chloroacetamide warhead, kinase target
    "reversible_kinase",   # competitive ATP-pocket binders
    "gpcr_antagonist",     # blocker
    "gpcr_agonist",        # activator
    "transporter_inhibitor",
    "enzyme_inhibitor",    # non-kinase enzyme
    "nuclear_receptor",    # SERM / SERD / glucocorticoid
    "ion_channel",
    "antibiotic",
    "antiviral",
}


BENCHMARK_SUITE: list[dict] = [
    {
        "id": "kras_g12c_sotorasib",
        "target_gene": "KRAS",
        "target_variant": "G12C",
        "drug_name": "sotorasib",
        "drug_smiles": "C=CC(=O)N1CCC(C)C(N2C(=O)N(c3cc(F)c(O)c(C(F)(F)F)c3)Cc3cnc(N4CCN(C)CC4)nc32)C1",
        "mechanism_class": "covalent_kinase",
        "indication": "KRAS G12C-mutant NSCLC",
        "required_feature_smarts": [
            "[NX3][C](=O)[CH]=[CH2]",  # acrylamide warhead
        ],
        "required_feature_labels": ["acrylamide warhead"],
        "notes": "First KRAS inhibitor approved (2021). Covalent binder to Cys12 in the Switch II pocket.",
    },
    {
        "id": "egfr_t790m_osimertinib",
        "target_gene": "EGFR",
        "target_variant": "T790M",
        "drug_name": "osimertinib",
        "drug_smiles": "COc1cc(N(C)CCN(C)C)c(NC(=O)C=C)cc1Nc1nccc(-c2cccc3[nH]ccc23)n1",
        "mechanism_class": "covalent_kinase",
        "indication": "EGFR T790M-mutant NSCLC (3rd-gen TKI)",
        "required_feature_smarts": [
            "[NX3][C](=O)[CH]=[CH2]",
            "c1ccc2[nH]ccc2c1",
        ],
        "required_feature_labels": ["acrylamide warhead", "indole"],
        "notes": "Targets the gatekeeper resistance mutation. AstraZeneca, Tagrisso.",
    },
    {
        "id": "btk_ibrutinib",
        "target_gene": "BTK",
        "target_variant": None,
        "drug_name": "ibrutinib",
        "drug_smiles": "C=CC(=O)N1CCCC(C1)N1C(=O)c2ccccc2-c2cnc(N)nc21",
        "mechanism_class": "covalent_kinase",
        "indication": "B-cell malignancies (CLL, MCL, WM)",
        "required_feature_smarts": [
            "[NX3][C](=O)[CH]=[CH2]",
            "[NH2]c1ncccn1",
        ],
        "required_feature_labels": ["acrylamide warhead", "2-aminopyrimidine"],
        "notes": "First-in-class covalent BTK inhibitor (Imbruvica). Pyrazolopyrimidine scaffold.",
    },
    {
        "id": "bcr_abl_imatinib",
        "target_gene": "ABL1",
        "target_variant": "BCR-ABL fusion",
        "drug_name": "imatinib",
        "drug_smiles": "Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1",
        "mechanism_class": "reversible_kinase",
        "indication": "Chronic myeloid leukemia",
        "required_feature_smarts": [
            "c1ccc(Nc2ncccn2)cc1",
            "N1CCN(C)CC1",
        ],
        "required_feature_labels": ["phenylaminopyrimidine", "methylpiperazine"],
        "notes": "Gleevec — first ATP-pocket TKI approved (2001). Phenylaminopyrimidine scaffold.",
    },
    {
        "id": "braf_v600e_vemurafenib",
        "target_gene": "BRAF",
        "target_variant": "V600E",
        "drug_name": "vemurafenib",
        "drug_smiles": "CCCS(=O)(=O)Nc1ccc(F)c(C(=O)c2c[nH]c3ncc(-c4ccc(Cl)cc4)cc23)c1F",
        "mechanism_class": "reversible_kinase",
        "indication": "BRAF V600E melanoma",
        "required_feature_smarts": [
            "[SX4](=O)(=O)[NX3]",
            "c1ccncc1",
        ],
        "required_feature_labels": ["sulfonamide", "pyridine"],
        "notes": "Zelboraf. Aza-indole scaffold, deuterated phenylsulfonamide.",
    },
    {
        "id": "cdk46_palbociclib",
        "target_gene": "CDK4",
        "target_variant": None,
        "drug_name": "palbociclib",
        "drug_smiles": "CC1=C(C(=O)N(C2CCCC2)c3nc(Nc4ccc(N5CCNCC5)nc4)ncc13)C(=O)C",
        "mechanism_class": "reversible_kinase",
        "indication": "HR+/HER2- breast cancer",
        "required_feature_smarts": [
            "N1CCNCC1",
            "c1ccncc1",
        ],
        "required_feature_labels": ["piperazine", "pyridine"],
        "notes": "Ibrance. Pyrido-pyrimidine + piperazine.",
    },
    {
        "id": "ace_lisinopril",
        "target_gene": "ACE",
        "target_variant": None,
        "drug_name": "lisinopril",
        "drug_smiles": "NCCCCC(NC(CCc1ccccc1)C(=O)O)C(=O)N1CCCC1C(=O)O",
        "mechanism_class": "enzyme_inhibitor",
        "indication": "Hypertension, heart failure",
        "required_feature_smarts": [
            "[CX3](=O)[OX2H1]",  # carboxylic acid
            "[NX3H2]",           # primary amine
        ],
        "required_feature_labels": ["carboxylic acid", "primary amine"],
        "notes": "ACE inhibitor; non-prodrug, oral, BP control. Proline + lysine + phenylpropanoid.",
    },
    {
        "id": "h1_loratadine",
        "target_gene": "HRH1",
        "target_variant": None,
        "drug_name": "loratadine",
        "drug_smiles": "CCOC(=O)N1CCC(=C2c3ccc(Cl)cc3CCc3cccnc32)CC1",
        "mechanism_class": "gpcr_antagonist",
        "indication": "Allergic rhinitis (non-sedating antihistamine)",
        "required_feature_smarts": [
            "c1ccncc1",   # pyridine
            "Cl[c]",      # aryl chloride
        ],
        "required_feature_labels": ["pyridine", "aryl chloride"],
        "notes": "Claritin. Non-sedating because of poor BBB penetration (charged piperidine).",
    },
    {
        "id": "ar_at1_losartan",
        "target_gene": "AGTR1",
        "target_variant": None,
        "drug_name": "losartan",
        "drug_smiles": "CCCCc1nc(Cl)c(CO)n1Cc1ccc(-c2ccccc2-c2nnn[nH]2)cc1",
        "mechanism_class": "gpcr_antagonist",
        "indication": "Hypertension (ARB)",
        "required_feature_smarts": [
            "c1nnn[nH]1",   # tetrazole bioisostere of carboxyl
            "Cl[c]n",       # 2-chloroimidazole-like
        ],
        "required_feature_labels": ["tetrazole", "chloroimidazole"],
        "notes": "First ARB approved. Tetrazole bioisostere is the canonical example.",
    },
    {
        "id": "sert_sertraline",
        "target_gene": "SLC6A4",
        "target_variant": None,
        "drug_name": "sertraline",
        "drug_smiles": "CNC1CCC(c2ccc(Cl)c(Cl)c2)c2ccccc21",
        "mechanism_class": "transporter_inhibitor",
        "indication": "Depression, anxiety",
        "required_feature_smarts": [
            "[NX3;H1][CX4]",  # secondary amine
            "Cl[c]",          # aryl chloride
        ],
        "required_feature_labels": ["secondary amine", "aryl chloride"],
        "notes": "Zoloft. SSRI, naphthalene scaffold + N-methyl amine.",
    },
    {
        "id": "achE_donepezil",
        "target_gene": "ACHE",
        "target_variant": None,
        "drug_name": "donepezil",
        "drug_smiles": "COc1cc2c(cc1OC)C(=O)C(CC1CCN(Cc3ccccc3)CC1)C2",
        "mechanism_class": "enzyme_inhibitor",
        "indication": "Alzheimer's disease",
        "required_feature_smarts": [
            "C1CCNCC1",     # piperidine
            "c1ccc(OC)cc1", # methoxyphenyl
        ],
        "required_feature_labels": ["piperidine", "methoxyphenyl"],
        "notes": "Aricept. Indanone + benzylpiperidine. CNS-penetrant.",
    },
    {
        "id": "cox2_celecoxib",
        "target_gene": "PTGS2",
        "target_variant": None,
        "drug_name": "celecoxib",
        "drug_smiles": "Cc1ccc(-c2cc(C(F)(F)F)nn2-c2ccc(S(N)(=O)=O)cc2)cc1",
        "mechanism_class": "enzyme_inhibitor",
        "indication": "Inflammation, arthritis (COX2-selective)",
        "required_feature_smarts": [
            "[SX4](=O)(=O)[NX3H2]",  # primary sulfonamide
            "C(F)(F)F",              # CF3
        ],
        "required_feature_labels": ["sulfonamide", "trifluoromethyl"],
        "notes": "Celebrex. Diaryl pyrazole + sulfonamide + CF3 — classic COX-2-selective scaffold.",
    },
    # ─── Entries below researched + validated by 5 parallel Opus subagents ───
    {
        "id": "phenytoin_scn",
        "target_gene": "SCN2A",
        "target_variant": None,
        "drug_name": "phenytoin",
        "drug_smiles": "O=C1NC(=O)C(c2ccccc2)(c2ccccc2)N1",
        "mechanism_class": "ion_channel",
        "indication": "Generalized tonic-clonic and partial seizures",
        "required_feature_smarts": ["c1ccccc1", "N-C(=O)-N"],
        "required_feature_labels": ["phenyl", "hydantoin urea linkage"],
        "notes": "Dilantin; voltage-gated sodium channel blocker; PubChem CID 1775",
    },
    {
        "id": "oseltamivir_flu",
        "target_gene": "NA",
        "target_variant": None,
        "drug_name": "oseltamivir",
        "drug_smiles": "CCC(CC)OC1C=C(CC(C1NC(=O)C)N)C(=O)OCC",
        "mechanism_class": "antiviral",
        "indication": "Influenza A and B virus infection",
        "required_feature_smarts": ["C(=O)OCC", "NC(=O)C"],
        "required_feature_labels": ["ethyl ester prodrug", "acetamide"],
        "notes": "Tamiflu; neuraminidase inhibitor prodrug; PubChem CID 65028",
    },
    {
        "id": "raloxifene_esr1",
        "target_gene": "ESR1",
        "target_variant": None,
        "drug_name": "raloxifene",
        "drug_smiles": "OC1=CC2=C(C=C1)C(=C(S2)C(=O)C3=CC=C(C=C3)OCCN4CCCCC4)C5=CC=C(C=C5)O",
        "mechanism_class": "nuclear_receptor",
        "indication": "Postmenopausal osteoporosis; breast cancer risk reduction",
        "required_feature_smarts": ["c1ccc2sccc2c1", "OCCN1CCCCC1"],
        "required_feature_labels": ["benzothiophene core", "piperidinyl ethoxy side chain"],
        "notes": "Evista; second-generation SERM; PubChem CID 5035",
    },
    {
        "id": "linezolid_23s",
        "target_gene": "ribosome_23S",
        "target_variant": None,
        "drug_name": "linezolid",
        "drug_smiles": "CC(=O)NC[C@H]1CN(c2ccc(N3CCOCC3)c(F)c2)C(=O)O1",
        "mechanism_class": "antibiotic",
        "indication": "Gram-positive infections including MRSA and VRE",
        "required_feature_smarts": ["O=C1OCCN1", "N1CCOCC1"],
        "required_feature_labels": ["oxazolidinone core", "morpholine ring"],
        "notes": "Zyvox; binds 23S rRNA of 50S subunit; PubChem CID 441401",
    },
    {
        "id": "rosuvastatin_hmgcr",
        "target_gene": "HMGCR",
        "target_variant": None,
        "drug_name": "rosuvastatin",
        "drug_smiles": "CC(C)C1=NC(=NC(=C1/C=C/[C@H](C[C@H](CC(=O)O)O)O)C2=CC=C(C=C2)F)N(C)S(=O)(=O)C",
        "mechanism_class": "enzyme_inhibitor",
        "indication": "Hypercholesterolemia and prevention of CVD",
        "required_feature_smarts": ["NS(=O)(=O)C", "OC(=O)CC(O)CC(O)C=C"],
        "required_feature_labels": ["N-methylsulfonamide", "statin dihydroxy heptenoic acid"],
        "notes": "Crestor; HMG-CoA reductase inhibitor; PubChem CID 446157",
    },
]


def by_mechanism_class(klass: str) -> list[dict]:
    return [b for b in BENCHMARK_SUITE if b["mechanism_class"] == klass]


def get(benchmark_id: str) -> dict | None:
    for b in BENCHMARK_SUITE:
        if b["id"] == benchmark_id:
            return b
    return None


if __name__ == "__main__":
    # Quick sanity check that every entry parses
    from rdkit import Chem
    print(f"BENCHMARK_SUITE: {len(BENCHMARK_SUITE)} entries")
    bad = []
    for b in BENCHMARK_SUITE:
        m = Chem.MolFromSmiles(b["drug_smiles"])
        ok = m is not None
        feat_ok = True
        feat_hits = 0
        if m is not None:
            for sm in b["required_feature_smarts"]:
                p = Chem.MolFromSmarts(sm)
                if p is not None and m.HasSubstructMatch(p):
                    feat_hits += 1
            feat_ok = feat_hits == len(b["required_feature_smarts"])
        marker = "✓" if (ok and feat_ok) else "✗"
        print(
            f"  {marker} {b['id']:30}  {b['mechanism_class']:22}  "
            f"parse={ok}  feats={feat_hits}/{len(b['required_feature_smarts'])}"
        )
        if not (ok and feat_ok):
            bad.append(b["id"])
    print()
    if bad:
        print(f"FAIL: {len(bad)} entries: {bad}")
    else:
        print("All entries parse and match their declared features.")
