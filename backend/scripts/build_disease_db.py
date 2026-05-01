"""Build a comprehensive disease database from ClinVar + curated drug guidance.

Output: backend/data/diseases/diseases.db
Schema:
  diseases(id, name, normalized_name, gene_count, primary_genes, variant_count, has_drug_guidance)
  disease_aliases(disease_id, alias)  -- search index
  disease_genes(disease_id, gene_symbol)
  disease_drug_guidance(disease_id, brief, drugs_to_avoid, safer_alternatives, management)
  diseases_fts -- FTS5 virtual table for fast text search
"""
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
CLINVAR_DB = os.path.join(DATA_DIR, "clinvar", "clinvar.db")
OUT_DIR = os.path.join(DATA_DIR, "diseases")
OUT_DB = os.path.join(OUT_DIR, "diseases.db")

os.makedirs(OUT_DIR, exist_ok=True)

# Curated drug guidance — only for diseases where the recommendation is clinically actionable
# This is the high-quality layer; ClinVar provides the breadth.
CURATED_DRUG_GUIDANCE = {
    "ehlers-danlos syndrome": {
        "brief": "Connective tissue disorder caused by collagen defects (most commonly COL5A1, COL5A2, COL3A1, COL1A1/2). Subtypes range from hypermobile (hEDS) to vascular (vEDS, life-threatening).",
        "avoid": [
            "NSAIDs (ibuprofen, naproxen) — bleeding/bruising risk",
            "Chronic aspirin — bleeding risk; OK low-dose for cardiovascular indication",
            "Fluoroquinolones (ciprofloxacin, levofloxacin) — tendon/aortic rupture, ESPECIALLY in vEDS",
            "Long-term corticosteroids — worsen tissue fragility",
            "Intramuscular injections — risk of hematoma",
        ],
        "safer": [
            "Acetaminophen (first-line analgesic, monitor liver)",
            "Topical analgesics (diclofenac gel, lidocaine patches)",
            "Low-dose naltrexone for chronic pain",
            "Gabapentin/pregabalin for neuropathic pain",
            "Cefalexin or amoxicillin if antibiotic needed",
        ],
        "manage": [
            "Cardiovascular surveillance for vEDS (echo, vascular imaging)",
            "Physical therapy focused on stabilization, not stretching",
            "Genetic testing to identify subtype",
            "Pre-surgical planning: extra suture support, longer healing time",
        ],
    },
    "marfan syndrome": {
        "brief": "FBN1 mutations affecting fibrillin-1. Cardinal features: aortic root dilation, ectopia lentis, tall stature. Aortic dissection is the major cause of mortality.",
        "avoid": [
            "Stimulants (amphetamines, methylphenidate) — increase aortic stress",
            "Decongestants (pseudoephedrine, phenylephrine)",
            "Triptans for migraine — vasoconstriction",
            "Strenuous/contact sports, isometric exercise",
            "Fluoroquinolones — aortic dissection risk",
        ],
        "safer": [
            "Beta-blockers (atenolol, propranolol) — slow aortic dilation",
            "ARBs (losartan) — equivalent or better than beta-blockers",
            "Acetaminophen for pain",
            "Macrolides or cephalosporins instead of fluoroquinolones",
        ],
        "manage": [
            "Annual echocardiogram for aortic root surveillance",
            "Prophylactic aortic root replacement when >5 cm",
            "Genetic counseling — autosomal dominant, 50% offspring risk",
        ],
    },
    "long qt syndrome": {
        "brief": "Inherited cardiac repolarization disorder predisposing to torsades de pointes and sudden cardiac death. Forms: LQT1 (KCNQ1), LQT2 (KCNH2), LQT3 (SCN5A).",
        "avoid": [
            "ALL QT-prolonging drugs (check crediblemeds.org)",
            "Macrolides (azithromycin, clarithromycin, erythromycin)",
            "Fluoroquinolones (especially moxifloxacin)",
            "Antifungals (fluconazole, ketoconazole)",
            "Antipsychotics (haloperidol, quetiapine, ziprasidone)",
            "Antiarrhythmics IA/III (quinidine, sotalol, amiodarone)",
            "Methadone, ondansetron, citalopram, escitalopram",
        ],
        "safer": [
            "Beta-blockers (nadolol, propranolol) — first-line",
            "Mexiletine for LQT3 specifically",
            "Acetaminophen, ibuprofen for pain",
            "Penicillins, cephalosporins, doxycycline",
            "Sertraline (lower QT effect)",
        ],
        "manage": [
            "Avoid hypokalemia, hypomagnesemia",
            "ICD if syncope despite beta-blocker",
            "Family screening (autosomal dominant)",
            "Always check crediblemeds.org before new prescriptions",
        ],
    },
    "g6pd deficiency": {
        "brief": "X-linked enzyme deficiency causing hemolytic anemia under oxidant stress. Most common enzymopathy worldwide.",
        "avoid": [
            "Sulfonamides (sulfamethoxazole, sulfasalazine)",
            "Antimalarials: primaquine, tafenoquine, dapsone",
            "Nitrofurantoin",
            "Methylene blue",
            "High-dose aspirin",
            "Fava beans (favism)",
            "Naphthalene (mothballs)",
        ],
        "safer": [
            "Acetaminophen (preferred analgesic)",
            "Penicillins, cephalosporins, macrolides",
            "Chloroquine (safe in most variants)",
            "Trimethoprim alone (without sulfa)",
        ],
        "manage": [
            "Provide drug avoidance card",
            "Avoid oxidant exposures during illness",
            "Monitor for hemolysis (CBC, haptoglobin, LDH)",
        ],
    },
    "porphyria": {
        "brief": "Inherited disorders of heme biosynthesis. Acute attacks triggered by drugs, hormones, fasting.",
        "avoid": [
            "Barbiturates",
            "Sulfonamides",
            "Carbamazepine, phenytoin, valproate",
            "Estrogens (contraceptives, HRT)",
            "Rifampin, griseofulvin",
            "Alcohol, fasting",
            "Always check drugs-porphyria.org",
        ],
        "safer": [
            "Acetaminophen, opioids (morphine, oxycodone)",
            "Gabapentin",
            "Penicillins, cephalosporins, vancomycin",
            "Beta-blockers (propranolol)",
            "Insulin",
        ],
        "manage": [
            "IV hemin for acute attacks",
            "High-carbohydrate diet during attacks",
        ],
    },
    "postural orthostatic tachycardia syndrome": {
        "brief": "Autonomic dysfunction with excessive heart rate increase on standing. Often comorbid with EDS, MCAS.",
        "avoid": ["Diuretics", "Tricyclic antidepressants (high dose)", "Alpha-blockers"],
        "safer": [
            "Fludrocortisone (volume expansion, first-line)",
            "Midodrine (alpha-1 agonist)",
            "Low-dose beta-blockers (propranolol, ivabradine)",
            "Pyridostigmine for resistant cases",
        ],
        "manage": [
            "3 L water + 10g salt daily",
            "Compression garments (waist-high)",
            "Reclined exercise (rowing, swimming)",
            "Screen for EDS, MCAS, autoimmune",
        ],
    },
    "mast cell activation syndrome": {
        "brief": "Aberrant mast cell mediator release causing flushing, GI, neuro, anaphylaxis-like episodes. Often comorbid with EDS, POTS.",
        "avoid": [
            "Histamine-releasing opioids (morphine, codeine, meperidine)",
            "NSAIDs (variable)",
            "Vancomycin (red man syndrome)",
            "Radiocontrast (premedicate)",
            "Alcohol",
        ],
        "safer": [
            "H1 antihistamines: cetirizine, fexofenadine, loratadine",
            "H2 blockers: famotidine",
            "Cromolyn sodium",
            "Montelukast",
            "Fentanyl, hydromorphone",
            "Carry epinephrine auto-injector",
        ],
        "manage": [
            "Identify triggers via diary",
            "Pre-medicate before procedures (H1+H2+steroids)",
            "Tryptase, methylhistamine, prostaglandin testing",
        ],
    },
    "wilson disease": {
        "brief": "Autosomal recessive copper accumulation disorder (ATP7B). Hepatic, neurologic, psychiatric symptoms.",
        "avoid": ["Copper-rich foods (shellfish, organ meats, mushrooms, nuts, chocolate)", "Multivitamins with copper"],
        "safer": ["Penicillamine or trientine (chelators)", "Zinc acetate", "Acetaminophen (monitor LFTs)"],
        "manage": ["Annual ceruloplasmin, urinary copper, LFTs", "Slit-lamp for Kayser-Fleischer rings", "Avoid alcohol"],
    },
    "cystic fibrosis": {
        "brief": "CFTR mutations causing thick mucus, chronic lung infections, pancreatic insufficiency. CFTR modulators dramatically improve outcomes.",
        "avoid": ["Aminoglycosides (carefully — nephrotoxicity, ototoxicity)", "Sedatives in CO2 retention"],
        "safer": [
            "CFTR modulators: ivacaftor, lumacaftor, tezacaftor, elexacaftor (Trikafta)",
            "Inhaled antibiotics: tobramycin, aztreonam, colistin",
            "Pancreatic enzymes (creon, pancrelipase)",
            "Hypertonic saline, dornase alfa",
            "Fat-soluble vitamins (ADEK)",
        ],
        "manage": ["Genotype CFTR for modulator selection", "Sputum cultures", "Annual OGTT for CF-related diabetes"],
    },
    "sickle cell": {
        "brief": "HBB mutation causing red cell sickling under hypoxia/dehydration. Vaso-occlusive crises, hemolytic anemia.",
        "avoid": ["Cold exposure", "Dehydration", "High altitude without prep"],
        "safer": [
            "Hydroxyurea (first-line disease modifier)",
            "Voxelotor (oxbryta)",
            "Crizanlizumab (P-selectin inhibitor)",
            "L-glutamine",
            "Penicillin prophylaxis in children <5",
            "Pneumococcal, meningococcal vaccines",
            "Opioids for crisis pain",
        ],
        "manage": [
            "Hydration for crises",
            "Folic acid daily",
            "Annual TCD screening for stroke risk in children",
            "Bone marrow transplant or gene therapy for severe disease",
        ],
    },
    "huntington disease": {
        "brief": "Autosomal dominant neurodegenerative disorder caused by HTT CAG repeat expansion. Progressive chorea, cognitive decline, psychiatric symptoms.",
        "avoid": ["Metoclopramide, prochlorperazine (worsen movement)", "Typical antipsychotics (extrapyramidal)"],
        "safer": [
            "Tetrabenazine or deutetrabenazine for chorea",
            "Atypical antipsychotics (olanzapine, risperidone) cautiously",
            "SSRIs for depression (sertraline, citalopram)",
            "Valbenazine for chorea",
        ],
        "manage": ["Genetic counseling (autosomal dominant)", "Predictive testing protocol", "Multidisciplinary care"],
    },
    "phenylketonuria": {
        "brief": "PAH deficiency causing phenylalanine accumulation. Untreated → severe intellectual disability. Treated with strict low-Phe diet.",
        "avoid": ["Aspartame (contains phenylalanine)", "High-protein foods", "Many medications with Phe excipients"],
        "safer": [
            "Sapropterin (Kuvan) for BH4-responsive forms",
            "Pegvaliase (Palynziq) for adults",
            "Medical formula (Phe-free amino acid mix)",
            "Tyrosine supplementation",
        ],
        "manage": ["Lifelong Phe restriction", "Monitor blood Phe levels", "Maternal PKU: strict control before/during pregnancy"],
    },
    "duchenne muscular dystrophy": {
        "brief": "X-linked DMD gene mutation. Progressive muscle weakness, cardiomyopathy, respiratory failure. Onset early childhood.",
        "avoid": ["Succinylcholine (rhabdomyolysis, hyperkalemia)", "Volatile anesthetics (malignant hyperthermia-like)", "Statins"],
        "safer": [
            "Corticosteroids (deflazacort, prednisone) — slow disease progression",
            "Eteplirsen, golodirsen, casimersen, viltolarsen (exon skipping for specific mutations)",
            "Ataluren (read-through for nonsense mutations)",
            "ACE inhibitors for cardiomyopathy",
        ],
        "manage": ["Cardiac MRI annually", "Pulmonary function annually", "Spinal surveillance", "Multidisciplinary care"],
    },
    "myasthenia gravis": {
        "brief": "Autoimmune disorder targeting acetylcholine receptors. Fluctuating muscle weakness worsened by activity.",
        "avoid": [
            "Aminoglycosides (gentamicin, tobramycin) — block neuromuscular transmission",
            "Fluoroquinolones",
            "Magnesium IV",
            "Beta-blockers (relative)",
            "Procainamide, quinine, quinidine",
            "Botulinum toxin",
        ],
        "safer": [
            "Pyridostigmine (acetylcholinesterase inhibitor)",
            "Corticosteroids, azathioprine, mycophenolate",
            "Plasmapheresis, IVIG for crisis",
            "Eculizumab for refractory anti-AChR positive",
            "Penicillins, macrolides, cephalosporins for infections",
        ],
        "manage": ["Thymectomy if thymoma", "Crisis recognition", "Avoid surgery if possible during active disease"],
    },
    "hemophilia": {
        "brief": "X-linked deficiency of clotting factor VIII (A) or IX (B). Spontaneous and traumatic bleeding.",
        "avoid": ["NSAIDs (bleeding risk)", "Aspirin", "Intramuscular injections", "Contact sports"],
        "safer": [
            "Factor VIII concentrate (hemophilia A)",
            "Factor IX concentrate (hemophilia B)",
            "Emicizumab (subcutaneous prophylaxis for hemophilia A)",
            "Desmopressin (DDAVP) for mild hemophilia A",
            "Tranexamic acid for mucosal bleeding",
            "Acetaminophen for pain",
        ],
        "manage": ["Prophylactic factor infusion", "Pre-procedure factor levels", "Avoid IM injections, use SC route"],
    },
}


def normalize(s: str) -> str:
    """Normalize disease name for matching."""
    s = s.lower().strip()
    # Remove common suffixes (with or without leading comma)
    s = re.sub(r"[,]?\s*type\s+\d+[a-z]?$", "", s)
    s = re.sub(r"[,]?\s+\d+[a-z]?$", "", s)
    s = re.sub(r"['']", "", s)
    s = re.sub(r"[,;]+$", "", s)  # strip trailing punctuation
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def main():
    if not os.path.exists(CLINVAR_DB):
        print(f"ClinVar DB not found at {CLINVAR_DB}", file=sys.stderr)
        sys.exit(1)

    print(f"Building disease database from ClinVar...")
    src = sqlite3.connect(CLINVAR_DB)
    src.row_factory = sqlite3.Row

    # Extract diseases (pathogenic or likely pathogenic only)
    diseases = Counter()  # disease name → variant count
    disease_genes: dict[str, set[str]] = defaultdict(set)

    cursor = src.execute("""
        SELECT gene_symbol, phenotype_list
        FROM variants
        WHERE phenotype_list IS NOT NULL
          AND phenotype_list != ''
          AND clinical_sig LIKE '%athogenic%'
    """)

    SKIP = {"not provided", "not specified", "see cases", "other", "inborn genetic diseases"}
    for row in cursor:
        gene = row["gene_symbol"]
        phenos = row["phenotype_list"]
        if not phenos:
            continue
        for raw in re.split(r"[|;]", phenos):
            pheno = raw.strip()
            if not pheno or len(pheno) < 4:
                continue
            if pheno.lower() in SKIP:
                continue
            if re.match(r"^\d+ conditions?$", pheno.lower()):
                continue
            diseases[pheno] += 1
            if gene and gene != "-":
                # Handle compound gene strings like "BRCA1;BRCA2"
                for g in gene.split(";"):
                    g = g.strip()
                    if g and not g.startswith("LOC"):
                        disease_genes[pheno].add(g)

    print(f"Extracted {len(diseases):,} unique pathogenic diseases")

    # Build the destination DB
    if os.path.exists(OUT_DB):
        os.remove(OUT_DB)
    db = sqlite3.connect(OUT_DB)
    db.executescript("""
        CREATE TABLE diseases (
            id INTEGER PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            normalized_name TEXT NOT NULL,
            variant_count INTEGER NOT NULL,
            gene_count INTEGER NOT NULL,
            primary_genes TEXT NOT NULL,
            has_drug_guidance INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX idx_diseases_normalized ON diseases(normalized_name);
        CREATE INDEX idx_diseases_drug_guidance ON diseases(has_drug_guidance);

        CREATE TABLE disease_genes (
            disease_id INTEGER NOT NULL,
            gene_symbol TEXT NOT NULL,
            PRIMARY KEY (disease_id, gene_symbol)
        );
        CREATE INDEX idx_dg_gene ON disease_genes(gene_symbol);

        CREATE TABLE drug_guidance (
            disease_id INTEGER PRIMARY KEY,
            brief TEXT,
            avoid_drugs TEXT,    -- JSON array
            safer_drugs TEXT,    -- JSON array
            management TEXT      -- JSON array
        );

        -- FTS5 for fast disease name search
        CREATE VIRTUAL TABLE diseases_fts USING fts5(
            name, normalized_name, content='diseases', content_rowid='id'
        );
    """)

    # Insert diseases
    for name, count in diseases.most_common():
        norm = normalize(name)
        genes = sorted(disease_genes.get(name, set()))[:10]
        primary = ",".join(genes[:5])
        # Check if curated guidance exists (match by normalized substring)
        has_guidance = 0
        for key in CURATED_DRUG_GUIDANCE.keys():
            if key in norm or norm in key:
                has_guidance = 1
                break
        db.execute(
            "INSERT INTO diseases (name, normalized_name, variant_count, gene_count, primary_genes, has_drug_guidance) VALUES (?, ?, ?, ?, ?, ?)",
            (name, norm, count, len(disease_genes.get(name, set())), primary, has_guidance),
        )

    # Insert synthetic clinical syndromes (not in ClinVar but clinically important)
    SYNTHETIC = [
        ("Postural Orthostatic Tachycardia Syndrome", "postural orthostatic tachycardia syndrome", []),
        ("Mast Cell Activation Syndrome", "mast cell activation syndrome", ["KIT"]),
    ]
    for name, norm, syn_genes in SYNTHETIC:
        db.execute(
            "INSERT OR IGNORE INTO diseases (name, normalized_name, variant_count, gene_count, primary_genes, has_drug_guidance) VALUES (?, ?, 0, ?, ?, 0)",
            (name, norm, len(syn_genes), ",".join(syn_genes)),
        )

    # Insert disease-gene mappings
    rows = db.execute("SELECT id, name FROM diseases").fetchall()
    name_to_id = {row[1]: row[0] for row in rows}
    for name, genes in disease_genes.items():
        did = name_to_id.get(name)
        if did:
            for g in genes:
                db.execute("INSERT OR IGNORE INTO disease_genes (disease_id, gene_symbol) VALUES (?, ?)", (did, g))
    # Synthetic gene maps
    for name, _norm, syn_genes in SYNTHETIC:
        did = name_to_id.get(name)
        if did:
            for g in syn_genes:
                db.execute("INSERT OR IGNORE INTO disease_genes (disease_id, gene_symbol) VALUES (?, ?)", (did, g))

    # Insert drug guidance for curated diseases
    # Match each curated key against multiple ClinVar disease entries
    guidance_inserts = 0
    for key, info in CURATED_DRUG_GUIDANCE.items():
        # Find all disease IDs whose normalized name contains this key
        matches = db.execute(
            "SELECT id FROM diseases WHERE normalized_name LIKE ?",
            (f"%{key}%",),
        ).fetchall()
        for (did,) in matches:
            db.execute(
                "INSERT OR REPLACE INTO drug_guidance (disease_id, brief, avoid_drugs, safer_drugs, management) VALUES (?, ?, ?, ?, ?)",
                (did, info["brief"], json.dumps(info["avoid"]), json.dumps(info["safer"]), json.dumps(info["manage"])),
            )
            db.execute("UPDATE diseases SET has_drug_guidance = 1 WHERE id = ?", (did,))
            guidance_inserts += 1

    # Populate FTS
    db.execute("INSERT INTO diseases_fts (rowid, name, normalized_name) SELECT id, name, normalized_name FROM diseases")

    db.commit()

    total = db.execute("SELECT COUNT(*) FROM diseases").fetchone()[0]
    with_guidance = db.execute("SELECT COUNT(*) FROM diseases WHERE has_drug_guidance = 1").fetchone()[0]
    print(f"\nDisease DB built at: {OUT_DB}")
    print(f"  Total diseases: {total:,}")
    print(f"  With drug guidance: {with_guidance:,}")
    print(f"  Drug guidance entries inserted: {guidance_inserts}")

    db.close()
    src.close()


if __name__ == "__main__":
    main()
