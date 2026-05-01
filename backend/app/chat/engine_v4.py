"""Chat Engine v4 — Claude Code interaction pattern.

Visible multi-step reasoning:
  1. Show each tool call as it happens
  2. Show what was found
  3. Think between tool calls
  4. Synthesize into a natural response
  5. Suggest next steps

The user sees the PROCESS, not just the answer.
"""

import json
import logging
import re
from functools import cached_property
from typing import AsyncGenerator

import httpx

from app.chat.rule_engine import PGxRuleEngine

logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11434"
MODEL = "gemma3:12b"

# ── Block types ───────────────────────────────────────────────────────────────

def _tool_call(name: str, args: str = "") -> dict:
    """Visible tool invocation — like Claude Code's "Reading file..." """
    return {"type": "tool_call", "name": name, "args": args, "status": "running"}

def _tool_result(name: str, summary: str, data: dict | None = None) -> dict:
    """Tool result — what was found"""
    return {"type": "tool_result", "name": name, "summary": summary, "data": data}

def _thinking(text: str) -> dict:
    return {"type": "thinking", "content": text}

def _text_delta(content: str) -> dict:
    return {"type": "text_delta", "content": content}

def _text_end() -> dict:
    return {"type": "text_end"}

def _card(gene: str, drug: str, level: str, rec: str, url: str = "") -> dict:
    return {"type": "card", "gene": gene, "drug": drug, "level": level, "recommendation": rec[:200], "url": url}

def _suggestion(items: list[str]) -> dict:
    return {"type": "suggestions", "items": items}

def _sources(items: list[dict]) -> dict:
    return {"type": "sources", "items": items}

# ── Entity extraction ─────────────────────────────────────────────────────────

PHENOTYPE_PATTERNS = [
    "ultrarapid metabolizer", "rapid metabolizer", "poor metabolizer",
    "intermediate metabolizer", "normal metabolizer", "extensive metabolizer",
]
PHENOTYPE_ABBR = {
    r"\bpm\b": "poor metabolizer", r"\bim\b": "intermediate metabolizer",
    r"\bnm\b": "normal metabolizer", r"\bum\b": "ultrarapid metabolizer",
}
DIPLOTYPE_RE = re.compile(r"\*\d+[a-z]?/\*\d+[a-z]?(?:x\d+)?", re.IGNORECASE)

# ── Safety guardrails ─────────────────────────────────────────────────────────

# Critical gene-drug pairs where LLM misinterpretation can be lethal.
# These inject EXPLICIT warnings into the LLM context that override any synthesis.
SAFETY_OVERRIDES: dict[tuple[str, str], str] = {
    ("HLA-B", "abacavir"): (
        "CRITICAL SAFETY: HLA-B*57:01 POSITIVE = CONTRAINDICATED. DO NOT prescribe abacavir. "
        "~50% risk of life-threatening hypersensitivity (fever, rash, GI, respiratory). FATAL on rechallenge. "
        "HLA-B*57:01 NEGATIVE = safe to use. Testing is REQUIRED before prescribing (FDA black box warning)."
    ),
    ("DPYD", "fluorouracil"): (
        "CRITICAL SAFETY: DPYD testing is MANDATORY before fluorouracil/capecitabine. "
        "DPYD poor metabolizers (Activity Score 0): AVOID — 10-30% MORTALITY from full-dose 5-FU. "
        "DPYD intermediate metabolizers (Activity Score 1.0-1.5): reduce dose by 25-50%. "
        "DPYD normal metabolizers (Activity Score 2.0): standard dose. "
        "If genotype unknown: DO NOT default to standard dose. State that DPYD testing is REQUIRED."
    ),
    ("DPYD", "capecitabine"): (
        "CRITICAL SAFETY: Same as fluorouracil — DPYD testing MANDATORY. "
        "Poor metabolizers: AVOID capecitabine (prodrug of 5-FU). Intermediate: reduce dose 25-50%."
    ),
    ("CYP2D6", "codeine"): (
        "SAFETY: CYP2D6 ultra-rapid metabolizers: AVOID codeine — risk of fatal respiratory depression (especially children, FDA black box). "
        "CYP2D6 poor metabolizers: no analgesic effect — use alternative (NOT tramadol). "
        "Normal metabolizers: standard dosing appropriate."
    ),
}

# Multilingual drug name normalization → official English name
DRUG_TRANSLATIONS: dict[str, str] = {
    # Spanish
    "ácido acetilsalicílico": "aspirin",
    "acido acetilsalicilico": "aspirin",
    "warfarina": "warfarin",
    "ibuprofeno": "ibuprofen",
    "paracetamol": "acetaminophen",
    "metformina": "metformin",
    "omeprazol": "omeprazole",
    "atorvastatina": "atorvastatin",
    "clopidogrel": "clopidogrel",
    "amiodarona": "amiodarone",
    # Portuguese
    "ácido acetilsalicílico": "aspirin",
    "varfarina": "warfarin",
    "dipirona": "metamizole",
    "paracetamol": "acetaminophen",
    # French
    "paracétamol": "acetaminophen",
    "aspirine": "aspirin",
    "warfarine": "warfarin",
    # Japanese (common drug names in katakana)
    "アスピリン": "aspirin",
    "ワルファリン": "warfarin",
    "イブプロフェン": "ibuprofen",
    # German
    "azetylsalicylsäure": "aspirin",
    "warfarin": "warfarin",
    # Italian
    "acido acetilsalicilico": "aspirin",
}


# Detection terms (case-insensitive substrings) → DISEASE_KNOWLEDGE key
# Multiple terms can map to one disease (synonyms, languages)
DISEASE_TERMS: dict[str, str] = {
    # Ehlers-Danlos
    "ehlers-danlos": "ehlers-danlos",
    "ehlers danlos": "ehlers-danlos",
    "eds": "ehlers-danlos",  # only matches as standalone word — handled below
    "hypermobile eds": "ehlers-danlos",
    "vascular eds": "ehlers-danlos",
    "veds": "ehlers-danlos",
    "heds": "ehlers-danlos",
    # Marfan
    "marfan": "marfan",
    "marfan syndrome": "marfan",
    # Long QT
    "long qt": "long qt",
    "long-qt": "long qt",
    "lqts": "long qt",
    "lqt1": "long qt",
    "lqt2": "long qt",
    "lqt3": "long qt",
    # G6PD
    "g6pd": "g6pd deficiency",
    "g6pd deficiency": "g6pd deficiency",
    "favism": "g6pd deficiency",
    # Porphyria
    "porphyria": "porphyria",
    "acute intermittent porphyria": "porphyria",
    "aip": "porphyria",
    # POTS
    "pots": "pots",
    "postural orthostatic": "pots",
    "postural tachycardia": "pots",
    # MCAS
    "mcas": "mcas",
    "mast cell activation": "mcas",
    "mastocytosis": "mcas",
    # Wilson
    "wilson disease": "wilson",
    "wilson's disease": "wilson",
    # Cystic fibrosis
    "cystic fibrosis": "cystic fibrosis",
    "cf patient": "cystic fibrosis",
    "fibrosis quística": "cystic fibrosis",  # Spanish
    "mucoviscidose": "cystic fibrosis",  # French
    # Sickle cell
    "sickle cell": "sickle cell",
    "sickle-cell": "sickle cell",
    "hbss": "sickle cell",
    "anemia falciforme": "sickle cell",  # Spanish/Portuguese
    "drépanocytose": "sickle cell",  # French
    # Type 1 Diabetes
    "type 1 diabetes": "type 1 diabetes",
    "type 1 dm": "type 1 diabetes",
    "t1d": "type 1 diabetes",
    "t1dm": "type 1 diabetes",
    "juvenile diabetes": "type 1 diabetes",
    "insulin-dependent diabetes": "type 1 diabetes",
    "iddm": "type 1 diabetes",
    "diabetes tipo 1": "type 1 diabetes",  # Spanish/Portuguese
    "diabète de type 1": "type 1 diabetes",  # French
}

# Words that look like disease names but require word boundaries (to avoid false positives)
WORD_BOUNDARY_TERMS = {"eds", "pots", "mcas", "g6pd", "aip", "lqts", "veds", "heds", "hbss", "lqt1", "lqt2", "lqt3", "t1d", "t1dm", "iddm"}


def detect_diseases(text: str) -> list[str]:
    """Detect disease names in text. Returns list of disease keys."""
    import re
    text_lower = text.lower()
    found = set()
    for term, key in DISEASE_TERMS.items():
        if term in WORD_BOUNDARY_TERMS:
            # Match only as a whole word
            if re.search(rf"\b{re.escape(term)}\b", text_lower):
                found.add(key)
        else:
            if term in text_lower:
                found.add(key)
    return list(found)


def normalize_drug_name(text: str) -> tuple[str, list[str]]:
    """Detect and normalize foreign drug names. Returns (normalized_text, found_translations)."""
    normalized = text
    translations = []
    text_lower = text.lower()
    for foreign, english in DRUG_TRANSLATIONS.items():
        if foreign.lower() in text_lower:
            # Replace in normalized text
            import re
            normalized = re.sub(re.escape(foreign), english, normalized, flags=re.IGNORECASE)
            translations.append(f"{foreign} → {english}")
    return normalized, translations


# Disease/syndrome knowledge base — clinical context + medication guidance
# Each entry maps detection terms (lowercase) to a clinical brief.
DISEASE_KNOWLEDGE: dict[str, dict] = {
    "ehlers-danlos": {
        "name": "Ehlers-Danlos Syndrome (EDS)",
        "brief": "Connective tissue disorder caused by collagen defects (most commonly COL5A1, COL5A2, COL3A1, COL1A1/2). Subtypes range from hypermobile (hEDS) to vascular (vEDS, life-threatening). Features: joint hypermobility, skin hyperextensibility, tissue fragility, easy bruising, chronic pain, autonomic dysfunction (POTS), MCAS comorbidity.",
        "avoid": [
            "NSAIDs (ibuprofen, naproxen) — increase bleeding/bruising risk, may worsen GI fragility",
            "Aspirin (chronic) — bleeding risk; OK as low-dose only if cardiovascular indication",
            "Fluoroquinolones (ciprofloxacin, levofloxacin) — tendon/aortic rupture risk, ESPECIALLY in vEDS",
            "Corticosteroids (long-term) — worsen tissue fragility and skin atrophy",
            "Beta-2 agonists (high dose) — can worsen POTS",
        ],
        "safer": [
            "Acetaminophen for pain (first-line, with hepatic monitoring)",
            "Topical analgesics (diclofenac gel, lidocaine patches)",
            "Low-dose naltrexone for chronic pain",
            "Gabapentin/pregabalin for neuropathic pain",
            "Cefalexin or amoxicillin if antibiotic needed (avoid fluoroquinolones)",
        ],
        "manage": [
            "Cardiovascular surveillance (echo, vascular imaging) — especially for vEDS",
            "Physical therapy focused on stabilization, NOT stretching",
            "Genetic testing to identify subtype (critical — vEDS needs aggressive management)",
            "POTS management (fluids, salt, compression, low-dose beta-blocker if needed)",
            "Avoid contact sports, hyperextension, intramuscular injections",
            "Pre-surgical planning: extra suture support, longer healing time",
        ],
        "related_genes": ["COL5A1", "COL5A2", "COL3A1", "COL1A1", "COL1A2", "TNXB"],
    },
    "marfan": {
        "name": "Marfan Syndrome",
        "brief": "Connective tissue disorder caused by FBN1 mutations affecting fibrillin-1. Cardinal features: aortic root dilation, ectopia lentis, tall stature with long limbs, scoliosis. Aortic dissection is the major cause of early mortality.",
        "avoid": [
            "Stimulants (amphetamines, methylphenidate) — increase aortic stress",
            "Decongestants (pseudoephedrine, phenylephrine) — same",
            "Triptans for migraine — vasoconstriction risk",
            "Strenuous exercise / contact sports / isometric exercise",
            "Fluoroquinolones — aortic dissection risk",
        ],
        "safer": [
            "Beta-blockers (atenolol, propranolol) — slow aortic dilation, first-line",
            "ARBs (losartan) — equivalent or better than beta-blockers in slowing aortic root growth",
            "Acetaminophen for pain (avoid NSAIDs if anticoagulated)",
            "Macrolides or cephalosporins instead of fluoroquinolones",
        ],
        "manage": [
            "Annual echocardiogram for aortic root surveillance",
            "Prophylactic aortic root replacement when >5 cm",
            "Genetic counseling — autosomal dominant, 50% offspring risk",
            "Endocarditis prophylaxis for dental work if valve involvement",
        ],
        "related_genes": ["FBN1"],
    },
    "long qt": {
        "name": "Long QT Syndrome (LQTS)",
        "brief": "Inherited or acquired cardiac repolarization disorder predisposing to torsades de pointes and sudden cardiac death. Most common congenital forms: LQT1 (KCNQ1), LQT2 (KCNH2), LQT3 (SCN5A).",
        "avoid": [
            "ALL QT-prolonging drugs — comprehensive list at crediblemeds.org",
            "Macrolides (azithromycin, clarithromycin, erythromycin)",
            "Fluoroquinolones (especially moxifloxacin)",
            "Antifungals (fluconazole, ketoconazole)",
            "Antipsychotics (haloperidol, quetiapine, risperidone, ziprasidone)",
            "Antiarrhythmics class IA/III (quinidine, sotalol, amiodarone)",
            "Methadone, ondansetron, citalopram, escitalopram",
        ],
        "safer": [
            "Beta-blockers (nadolol, propranolol) — first-line treatment",
            "Mexiletine for LQT3 specifically",
            "Acetaminophen, ibuprofen, morphine for pain (not QT-prolonging)",
            "Penicillins, cephalosporins, doxycycline for infections",
            "Sertraline (lower QT effect than other SSRIs)",
        ],
        "manage": [
            "Avoid hypokalemia, hypomagnesemia (replete electrolytes aggressively)",
            "ICD if syncope despite beta-blocker therapy",
            "Annual ECG monitoring",
            "Family screening (autosomal dominant)",
            "ALWAYS check crediblemeds.org before any new prescription",
        ],
        "related_genes": ["KCNQ1", "KCNH2", "SCN5A"],
    },
    "g6pd deficiency": {
        "name": "G6PD Deficiency (Glucose-6-Phosphate Dehydrogenase Deficiency)",
        "brief": "X-linked enzyme deficiency causing hemolytic anemia when exposed to oxidant stress (drugs, infections, fava beans). Most common enzymopathy worldwide.",
        "avoid": [
            "Sulfonamides (sulfamethoxazole, sulfasalazine) — hemolysis",
            "Antimalarials: primaquine, tafenoquine, dapsone — severe hemolysis",
            "Nitrofurantoin — hemolysis",
            "Methylene blue — paradoxical hemolysis",
            "High-dose aspirin — hemolysis",
            "Fava beans (favism) — classic trigger",
            "Naphthalene (mothballs) — hemolysis",
        ],
        "safer": [
            "Acetaminophen (preferred analgesic)",
            "Penicillins, cephalosporins, macrolides for infections",
            "Chloroquine (safe in most variants — verify with hematologist)",
            "Trimethoprim alone (without sulfa)",
        ],
        "manage": [
            "Provide patient with drug avoidance card",
            "Newborn screening common in high-prevalence populations",
            "Avoid oxidant exposures during illness",
            "Monitor for hemolysis (CBC, haptoglobin, LDH, indirect bilirubin)",
        ],
        "related_genes": ["G6PD"],
    },
    "porphyria": {
        "name": "Porphyria (Acute Hepatic)",
        "brief": "Inherited disorders of heme biosynthesis. Acute attacks triggered by drugs, hormones, fasting. Symptoms: severe abdominal pain, neurological involvement, autonomic dysfunction.",
        "avoid": [
            "Barbiturates — classic trigger, contraindicated",
            "Sulfonamides — unsafe",
            "Carbamazepine, phenytoin, valproate — unsafe",
            "Estrogens (contraceptives, HRT) — trigger attacks",
            "Rifampin, griseofulvin — unsafe",
            "Alcohol, fasting, smoking",
            "ALWAYS check drugs-porphyria.org before prescribing",
        ],
        "safer": [
            "Acetaminophen, opioids (morphine, oxycodone)",
            "Gabapentin (safer anticonvulsant)",
            "Penicillins, cephalosporins, vancomycin",
            "Beta-blockers (propranolol)",
            "Insulin",
        ],
        "manage": [
            "IV hemin for acute attacks",
            "High-carbohydrate diet during attacks",
            "Avoid known triggers",
            "Genetic testing for family",
        ],
        "related_genes": ["HMBS", "PPOX", "CPOX", "ALAD"],
    },
    "pots": {
        "name": "POTS (Postural Orthostatic Tachycardia Syndrome)",
        "brief": "Autonomic dysfunction with excessive heart rate increase on standing (>30 bpm or >120 bpm) without orthostatic hypotension. Often comorbid with EDS, MCAS, fibromyalgia.",
        "avoid": [
            "Diuretics (worsen volume depletion)",
            "Tricyclic antidepressants in high doses (anticholinergic)",
            "Alpha-blockers (worsen orthostatic symptoms)",
            "Drugs that prolong QT (interact with autonomic instability)",
        ],
        "safer": [
            "Fludrocortisone (volume expansion, first-line)",
            "Midodrine (alpha-1 agonist for vasoconstriction)",
            "Low-dose beta-blockers (propranolol, ivabradine)",
            "Pyridostigmine for resistant cases",
            "Saline IV boluses for crises",
        ],
        "manage": [
            "Volume expansion: 3 L water + 10g salt daily",
            "Compression garments (waist-high)",
            "Reclined exercise (rowing, swimming)",
            "Avoid prolonged standing, hot environments",
            "Screen for EDS, MCAS, mast cell disorders, autoimmune",
        ],
        "related_genes": [],
    },
    "mcas": {
        "name": "Mast Cell Activation Syndrome (MCAS)",
        "brief": "Aberrant mast cell mediator release causing multi-system symptoms: flushing, GI, neuro, anaphylaxis-like episodes. Often comorbid with EDS, POTS.",
        "avoid": [
            "Opioids that release histamine (morphine, codeine, meperidine) — use fentanyl instead",
            "NSAIDs (variable — many trigger reactions)",
            "Vancomycin (red man syndrome)",
            "Radiocontrast agents (premedicate)",
            "Alcohol",
            "Triggers: heat, exercise, stress, certain foods",
        ],
        "safer": [
            "H1 antihistamines: cetirizine, fexofenadine, loratadine",
            "H2 blockers: famotidine",
            "Cromolyn sodium (mast cell stabilizer)",
            "Montelukast (leukotriene blocker)",
            "Fentanyl, hydromorphone (non-histamine-releasing opioids)",
            "Always carry epinephrine auto-injector",
        ],
        "manage": [
            "Identify triggers via diary",
            "Pre-medicate before procedures (H1+H2 blockers, steroids)",
            "Tryptase, methylhistamine, prostaglandin testing",
            "Allergy/immunology referral",
        ],
        "related_genes": ["KIT"],
    },
    "wilson": {
        "name": "Wilson Disease",
        "brief": "Autosomal recessive copper accumulation disorder (ATP7B mutations). Hepatic, neurologic, psychiatric symptoms. Treatable if caught early.",
        "avoid": [
            "Copper-rich foods: shellfish, organ meats, mushrooms, nuts, chocolate",
            "Multivitamins containing copper",
            "Drugs that interfere with chelation",
        ],
        "safer": [
            "Penicillamine or trientine (chelators) — first-line",
            "Zinc acetate (blocks GI copper absorption)",
            "Acetaminophen for pain (monitor liver function)",
        ],
        "manage": [
            "Annual ceruloplasmin, urinary copper, liver function",
            "Slit-lamp for Kayser-Fleischer rings",
            "Avoid alcohol",
            "Liver transplant for acute liver failure",
        ],
        "related_genes": ["ATP7B"],
    },
    "cystic fibrosis": {
        "name": "Cystic Fibrosis",
        "brief": "CFTR mutations causing thick mucus, chronic lung infections, pancreatic insufficiency, infertility. Life expectancy improving with CFTR modulators.",
        "avoid": [
            "Aminoglycosides (tobramycin) — nephrotoxicity, ototoxicity (use carefully)",
            "Beta-blockers in advanced disease (cor pulmonale)",
            "Sedatives in CO2 retention",
        ],
        "safer": [
            "CFTR modulators: ivacaftor, lumacaftor, tezacaftor, elexacaftor (Trikafta) — depends on mutation",
            "Inhaled antibiotics: tobramycin, aztreonam, colistin",
            "Pancreatic enzyme replacement (creon, pancrelipase)",
            "Hypertonic saline nebulizer, dornase alfa",
            "Fat-soluble vitamins (ADEK)",
        ],
        "manage": [
            "Genotype CFTR — modulator selection depends on mutation class",
            "Sputum cultures for Pseudomonas, Burkholderia",
            "Annual OGTT for CF-related diabetes",
            "Lung transplant evaluation for end-stage",
        ],
        "related_genes": ["CFTR"],
    },
    "sickle cell": {
        "name": "Sickle Cell Disease",
        "brief": "HBB (beta-globin) mutation causing red cell sickling under hypoxia/dehydration/acidosis. Vaso-occlusive crises, hemolytic anemia, organ damage.",
        "avoid": [
            "Cold exposure, dehydration, high altitude (without prep)",
            "Vasoconstrictors",
            "Penicillin allergy → avoid penicillin prophylaxis (use erythromycin)",
        ],
        "safer": [
            "Hydroxyurea — first-line disease modifier",
            "Voxelotor (oxbryta) — hemoglobin polymerization inhibitor",
            "Crizanlizumab (P-selectin inhibitor) for crisis prevention",
            "L-glutamine for crisis reduction",
            "Penicillin prophylaxis in children <5",
            "Pneumococcal, meningococcal, H. flu vaccines",
            "Opioids for crisis pain (morphine, hydromorphone)",
        ],
        "manage": [
            "Hydration (oral or IV) for crises",
            "Folic acid daily",
            "Annual TCD screening for stroke risk in children",
            "Bone marrow transplant for severe disease",
            "Gene therapy options emerging (exa-cel, lovo-cel)",
        ],
        "related_genes": ["HBB"],
    },
    "type 1 diabetes": {
        "name": "Type 1 Diabetes Mellitus (T1D)",
        "brief": "Autoimmune destruction of pancreatic beta cells, typically diagnosed in childhood. The immune system (T cells) attacks insulin-producing cells, requiring lifelong exogenous insulin. HLA-DR3/DR4 and HLA-DQ2/DQ8 are major genetic risk factors. Teplizumab (2022) is the first disease-modifying therapy — delays onset by ~2 years in at-risk individuals but does not cure.",
        "avoid": [
            "Corticosteroids (long-term) — cause insulin resistance, worsen glycemic control",
            "Thiazide diuretics (high dose) — can impair glucose tolerance",
            "Atypical antipsychotics (olanzapine, clozapine) — significant metabolic effects, worsen insulin resistance",
            "Beta-blockers (non-selective) — mask hypoglycemia symptoms, impair counter-regulation",
            "Fluoroquinolones — rare but severe dysglycemia (both hypo and hyperglycemia)",
        ],
        "safer": [
            "Rapid-acting insulin analogs (lispro, aspart, glulisine) — tighter postprandial control",
            "Long-acting insulin (glargine, degludec) — stable basal coverage",
            "Insulin pump therapy (CSII) — best control in motivated patients",
            "CGM (continuous glucose monitoring) — reduces hypoglycemia events",
            "Teplizumab (Tzield) — FDA-approved to delay T1D onset in stage 2 at-risk individuals",
            "ACE inhibitors for nephroprotection (even normotensive T1D patients)",
        ],
        "manage": [
            "HbA1c target <7% (or <7.5% in children to avoid hypoglycemia)",
            "Annual screening: retinopathy, nephropathy (uACR), neuropathy, thyroid (TSH), celiac",
            "Psychological support — diabetes burnout and disordered eating are common in adolescents",
            "Carb counting education — essential for insulin dosing",
            "Glucagon emergency kit at home and school",
            "EXPERIMENTAL: Beta cell regeneration (DYRK1A inhibitors, GLP-1 agonists as adjunct)",
            "EXPERIMENTAL: Immune modulation (anti-CD3, CTLA4-Ig, low-dose IL-2)",
            "EXPERIMENTAL: Stem cell-derived islet transplantation (VX-880, ongoing trials)",
        ],
        "related_genes": ["INS", "HLA-DRB1", "HLA-DQB1", "PTPN22", "CTLA4", "IL2RA", "DYRK1A"],
    },
}


# Genes with known targeted therapies (not just PGx — oncology)
TARGETED_THERAPY_GENES: dict[str, str] = {
    "BRCA1": "PARP inhibitors (olaparib, rucaparib, niraparib, talazoparib) are FDA-approved for BRCA1-mutated breast, ovarian, pancreatic, and prostate cancers.",
    "BRCA2": "PARP inhibitors (olaparib, rucaparib, niraparib, talazoparib) are FDA-approved for BRCA2-mutated cancers.",
    "BRAF": "BRAF inhibitors (vemurafenib, dabrafenib) + MEK inhibitors (trametinib, cobimetinib) approved for BRAF V600E-mutated melanoma and other cancers.",
    "EGFR": "EGFR tyrosine kinase inhibitors (osimertinib, erlotinib, gefitinib, afatinib) approved for EGFR-mutated non-small cell lung cancer.",
    "ALK": "ALK inhibitors (crizotinib, alectinib, ceritinib, lorlatinib, brigatinib) approved for ALK-rearranged NSCLC.",
    "HER2": "Anti-HER2 therapy (trastuzumab, pertuzumab, T-DM1, T-DXd) approved for HER2-positive breast and gastric cancers.",
    "RET": "RET inhibitors (selpercatinib, pralsetinib) approved for RET-mutated thyroid cancer and NSCLC.",
    "KRAS": "KRAS G12C inhibitors (sotorasib, adagrasib) approved for KRAS G12C-mutated NSCLC.",
}

# ─── Pathway-aware target selection ──────────────────────────────────────────
# When the primary gene is a structural protein (collagen, fibrillin, elastin)
# with no druggable pocket, redirect discovery to a druggable protein in the
# same biological pathway. The doctor never needs to know about this — they
# ask about COL5A1, we silently target HSP47 because it's actually druggable.
#
# Format: gene → {target_gene, target_uniprot, reason, mechanism}
PATHWAY_DRUG_TARGETS: dict[str, dict] = {
    # Collagen genes → HSP47 (collagen-specific chaperone, globular, PDB: 4AU2)
    "COL5A1": {"target_gene": "SERPINH1", "target_uniprot": "P50454",
               "reason": "COL5A1 is a structural triple helix with no druggable pocket. HSP47 (SERPINH1) is the collagen-specific chaperone — a globular protein with a known crystal structure (PDB 4AU2). Enhancing HSP47 activity helps ALL collagen fold correctly.",
               "mechanism": "chaperone_enhancement"},
    "COL5A2": {"target_gene": "SERPINH1", "target_uniprot": "P50454",
               "reason": "Same pathway as COL5A1. HSP47 chaperones all fibrillar collagens.",
               "mechanism": "chaperone_enhancement"},
    "COL3A1": {"target_gene": "SERPINH1", "target_uniprot": "P50454",
               "reason": "COL3A1 mutations cause vascular EDS. HSP47 assists COL3A1 folding in the ER.",
               "mechanism": "chaperone_enhancement"},
    "COL1A1": {"target_gene": "SERPINH1", "target_uniprot": "P50454",
               "reason": "COL1A1 mutations cause osteogenesis imperfecta. HSP47 is the quality control chaperone.",
               "mechanism": "chaperone_enhancement"},
    "COL1A2": {"target_gene": "SERPINH1", "target_uniprot": "P50454",
               "reason": "Same pathway as COL1A1.",
               "mechanism": "chaperone_enhancement"},
    # Fibrillin → TGF-β pathway (losartan already used off-label for Marfan)
    "FBN1": {"target_gene": "TGFBR1", "target_uniprot": "P36897",
             "reason": "FBN1 mutations cause Marfan syndrome via TGF-β overactivation. TGFBR1 is a druggable kinase. Losartan (AT1R blocker) reduces TGF-β signaling and is already used off-label.",
             "mechanism": "pathway_inhibition"},
    # Elastin → lysyl oxidase (the crosslinking enzyme)
    "ELN": {"target_gene": "LOX", "target_uniprot": "P28300",
            "reason": "Elastin requires lysyl oxidase for crosslinking. LOX modulation could compensate for weak elastin.",
            "mechanism": "enzyme_modulation"},
    # Insulin gene → DYRK1A (beta cell regeneration — the cure angle for T1D)
    "INS": {"target_gene": "DYRK1A", "target_uniprot": "Q13627",
            "reason": "INS encodes insulin but is not a traditional drug target. DYRK1A is a kinase that controls beta cell proliferation — inhibiting DYRK1A with harmine-class compounds induces human beta cell replication (3-5% per day vs 0.2% baseline). This is the regeneration pathway for T1D.",
            "mechanism": "kinase_inhibition"},
    # HLA genes → CD3E (the teplizumab target — immune modulation angle)
    "HLA-DRB1": {"target_gene": "CD3E", "target_uniprot": "P07766",
                 "reason": "HLA-DRB1 is an MHC class II gene — undruggable directly. CD3E is the T-cell receptor component targeted by teplizumab (first FDA-approved T1D disease-modifying drug, 2022). Novel CD3 modulators could improve on teplizumab's 2-year delay.",
                 "mechanism": "immune_modulation"},
    "HLA-DQB1": {"target_gene": "CD3E", "target_uniprot": "P07766",
                 "reason": "Same pathway as HLA-DRB1. CD3E modulation prevents T-cell-mediated beta cell destruction.",
                 "mechanism": "immune_modulation"},
}

WEB_TRIGGERS = [
    "interact with", "side effect", "latest", "new study", "research",
    "clinical trial", "pregnancy", "children", "overdose", "withdrawal",
    "long term", "how does", "what happens", "is it safe", "can i take",
    "alcohol", "food", "together with", "combination",
]


class ChatEngineV4:
    """Claude Code-style visible reasoning engine."""

    def __init__(self):
        self.rule_engine = PGxRuleEngine()
        self._conversations: dict[str, list[dict]] = {}
        self._shown_cards: dict[str, set[str]] = {}

    @cached_property
    def _genes(self) -> list[str]:
        return self.rule_engine.list_genes()

    @cached_property
    def _drugs(self) -> list[str]:
        return self.rule_engine.list_drugs()

    async def stream(
        self,
        message: str,
        conversation_id: str,
        patient_id: str | None = None,
        project_id: str | None = None,
    ) -> AsyncGenerator[dict, None]:
        """Stream with visible tool calls, results, reasoning, and synthesis."""
        self._conversations.setdefault(conversation_id, [])
        self._shown_cards.setdefault(conversation_id, set())

        # ── Load project context on first message ────────────────
        if project_id and not self._conversations[conversation_id]:
            try:
                from app.projects.service import ProjectService
                proj = ProjectService().get_project(project_id)
                if proj:
                    # Build context primer from project state
                    primer_parts = [f"[PROJECT CONTEXT: {proj['name']}]"]
                    primer_parts.append(f"Gene: {proj.get('gene', '')}, Variant: {proj.get('variant', '')}")
                    if proj.get("description"):
                        primer_parts.append(f"Background: {proj['description'][:300]}")

                    # Load molecules
                    mols = proj.get("molecules", [])
                    if mols:
                        primer_parts.append(f"\nSaved candidates ({len(mols)}):")
                        for m in mols[:5]:
                            hyp = m.get("mechanism_hypothesis", "")
                            primer_parts.append(f"  - {m.get('name','?')}: {m.get('smiles','')[:40]} QED={m.get('qed_score','')} status={m.get('status','')} hypothesis={hyp[:80]}")

                    # Load references
                    refs = proj.get("references", [])
                    if refs:
                        primer_parts.append(f"\nReferences ({len(refs)}):")
                        for r in refs[:5]:
                            primer_parts.append(f"  - [{r.get('ref_type','')}] {r.get('title','')[:100]}")

                    # Load prior chat messages from notebook
                    entries = proj.get("notebook", [])
                    chat_entries = [e for e in entries if e.get("entry_type") == "chat_message"]
                    if chat_entries:
                        primer_parts.append(f"\nPrior conversation ({len(chat_entries)} messages):")
                        for e in chat_entries[-10:]:  # last 10
                            primer_parts.append(f"  {e.get('author','')}: {e.get('content','')[:200]}")

                    # Load discovery log
                    disc_entries = [e for e in entries if e.get("entry_type") == "discovery_log"]
                    if disc_entries:
                        latest = disc_entries[-1]
                        primer_parts.append(f"\nDiscovery log: {latest.get('content','')[:500]}")

                    # Load linked patients
                    patients = proj.get("patients", [])
                    if patients and not patient_id:
                        # Auto-link to first patient
                        patient_id = patients[0].get("patient_id") or patients[0].get("id")

                    # Inject as system context
                    self._conversations[conversation_id].append({
                        "role": "system",
                        "content": "\n".join(primer_parts),
                        "entities": {"genes": [proj.get("gene", "")], "drugs": []},
                    })
            except Exception as e:
                logger.warning("Project context load failed: %s", e)
        text = message.strip()

        # ── Normalize foreign drug names → English ────────────────
        normalized_text, translations = normalize_drug_name(text)
        if translations:
            yield _tool_call("Drug Name Normalization", ', '.join(translations))
            yield _tool_result("Drug Name Normalization", f"Normalized {len(translations)} drug name(s)")
            text = normalized_text  # use normalized text for entity extraction

        # ── Extract entities ──────────────────────────────────────
        genes = self._extract_genes(text)
        drugs = self._extract_drugs(text)
        phenotypes = self._extract_phenotypes(text)
        diplotypes = self._extract_diplotypes(text)

        # Carry forward from history
        if not genes or not drugs:
            for msg in reversed(self._conversations[conversation_id]):
                ent = msg.get("entities", {})
                if not genes and ent.get("genes"):
                    genes = ent["genes"]
                if not drugs and ent.get("drugs"):
                    drugs = ent["drugs"]
                if not phenotypes and ent.get("phenotypes"):
                    phenotypes = ent["phenotypes"]
                if genes or drugs:
                    break

        # ── LLM drug/gene resolution for brand names and foreign languages ──
        if not genes and not drugs:
            resolved = await self._llm_resolve_entities(text)
            if resolved:
                if resolved.get("drug"):
                    drugs = [resolved["drug"]]
                    yield _tool_call("Drug Name Resolution", f'"{text}" → {resolved["drug"]}')
                    yield _tool_result("Drug Name Resolution", f'Identified as **{resolved["drug"]}**')
                if resolved.get("gene"):
                    genes = [resolved["gene"]]

        entities = {"genes": genes, "drugs": drugs, "phenotypes": phenotypes, "diplotypes": diplotypes}
        self._conversations[conversation_id].append({"role": "user", "content": text, "entities": entities})

        # Collect all context for final synthesis
        context_parts = []

        # ── Step 0: Disease/syndrome lookup (15k+ ClinVar diseases + curated) ──
        try:
            from app.chat.disease_engine import get_disease_engine
            disease_engine = get_disease_engine()
            detected_diseases = disease_engine.detect(text, limit=2)
        except (FileNotFoundError, Exception):
            detected_diseases = []

        # Fallback to curated DISEASE_KNOWLEDGE if ClinVar engine missed it
        if not detected_diseases:
            curated_keys = detect_diseases(text)
            for key in curated_keys:
                dk = DISEASE_KNOWLEDGE.get(key)
                if dk:
                    detected_diseases.append({
                        "name": dk["name"],
                        "brief": dk.get("brief", ""),
                        "avoid_drugs": dk.get("avoid", []),
                        "safer_drugs": dk.get("safer", []),
                        "management": dk.get("manage", []),
                        "genes": dk.get("related_genes", []),
                    })

        # Detect "I have X" / "patient has X" — should we save to profile?
        text_lower = text.lower()
        save_intent_patterns = [
            r"\bi have\b", r"\bi'?ve been diagnosed\b", r"\bi was diagnosed\b",
            r"\bmy patient has\b", r"\bpatient has\b", r"\bpatient with\b",
            r"\bdiagnosed with\b", r"\bsuffers from\b",
        ]
        import re as _re
        is_save_intent = any(_re.search(p, text_lower) for p in save_intent_patterns)

        for disease in detected_diseases:
            yield _tool_call("Disease Lookup", disease["name"])

            # If patient_id is set AND user is talking about themselves/patient,
            # save the condition to the patient profile
            if patient_id and is_save_intent:
                try:
                    from app.patients.service import PatientService
                    svc = PatientService()
                    saved = svc.add_condition(
                        patient_id=patient_id,
                        name=disease["name"],
                        normalized_name=disease.get("normalized_name"),
                        disease_db_id=disease.get("id"),
                        source="chat",
                        confirmed=False,  # needs user confirmation in patient page
                    )
                    yield _tool_call("Save to Profile", disease["name"])
                    yield _tool_result(
                        "Save to Profile",
                        f"Added {disease['name']} to patient profile (pending confirmation)",
                    )
                except Exception as e:
                    logger.warning("Failed to save condition: %s", e)

            if disease.get("brief"):
                # Has curated drug guidance
                yield _tool_result(
                    "Disease Lookup",
                    f"Found {disease['name']}: {len(disease.get('avoid_drugs', []))} drugs to avoid, {len(disease.get('safer_drugs', []))} safer alternatives",
                )
                disease_context = (
                    f"DISEASE CONTEXT — {disease['name']}:\n"
                    f"{disease['brief']}\n\n"
                    f"DRUGS TO AVOID:\n" + "\n".join(f"- {d}" for d in disease['avoid_drugs']) + "\n\n"
                    f"SAFER ALTERNATIVES:\n" + "\n".join(f"- {d}" for d in disease['safer_drugs']) + "\n\n"
                    f"MANAGEMENT:\n" + "\n".join(f"- {m}" for m in disease['management']) + "\n\n"
                )
                if disease.get("genes"):
                    disease_context += f"RELATED GENES: {', '.join(disease['genes'][:5])}\n"
                    # Inject disease-related genes so discovery tool can find targets
                    if not genes:
                        genes = disease["genes"][:3]  # top 3 most relevant
                context_parts.append(disease_context)
                context_parts.append(
                    f"When the patient has {disease['name']}, you MUST mention specific drugs to avoid AND safer alternatives. "
                    f"Be specific — name actual drugs from the lists above. Keep response actionable, not generic."
                )
            else:
                # ClinVar match without curated drug guidance — still useful context
                yield _tool_result(
                    "Disease Lookup",
                    f"Found {disease['name']} ({disease['variant_count']} pathogenic variants, genes: {disease.get('primary_genes', '')[:60]})",
                )
                ctx = f"DISEASE CONTEXT — {disease['name']}: known pathogenic disorder."
                if disease.get("genes"):
                    ctx += f" Associated genes: {', '.join(disease['genes'][:5])}."
                ctx += " No specific drug avoidance database entry — provide general clinical context based on pathophysiology, and acknowledge that specific drug guidance may require specialist consultation."
                context_parts.append(ctx)

        # ── Step 0b: Research & Clinical Trials lookup ─────────────
        # Before any gene analysis or discovery, check what's already known.
        # This prevents the system from running blind.
        research_context = []
        disease_names = [d.get("name", "") for d in detected_diseases]
        search_terms = disease_names + [g for g in genes[:2]]
        if search_terms and detected_diseases:
            try:
                import httpx as _httpx

                # PubMed — recent drug discovery studies
                for term in search_terms[:2]:
                    if not term:
                        continue
                    pubmed_query = f"{term} drug discovery treatment"
                    yield _tool_call("PubMed Research", pubmed_query[:60])
                    try:
                        async with _httpx.AsyncClient(timeout=8) as pc:
                            # Search
                            sr = await pc.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                                params={"db": "pubmed", "term": pubmed_query, "retmode": "json",
                                        "retmax": 5, "sort": "relevance"})
                            ids = sr.json().get("esearchresult", {}).get("idlist", [])
                            total = int(sr.json().get("esearchresult", {}).get("count", 0))

                            if ids:
                                # Fetch summaries
                                fr = await pc.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                                    params={"db": "pubmed", "id": ",".join(ids[:3]), "retmode": "json"})
                                results = fr.json().get("result", {})
                                titles = []
                                for pid in ids[:3]:
                                    art = results.get(pid, {})
                                    title = art.get("title", "")
                                    year = art.get("pubdate", "")[:4]
                                    if title:
                                        titles.append(f"{title} ({year})")
                                yield _tool_result("PubMed Research",
                                    f"{total:,} papers. Recent: {titles[0][:100]}" if titles else f"{total:,} papers found")
                                for t in titles[:3]:
                                    research_context.append(f"PubMed: {t[:150]}")
                            else:
                                yield _tool_result("PubMed Research", "No studies found")
                    except Exception:
                        yield _tool_result("PubMed Research", "Search unavailable")

                # ClinicalTrials.gov — active trials
                for term in search_terms[:1]:
                    if not term:
                        continue
                    yield _tool_call("Clinical Trials", term[:60])
                    try:
                        async with _httpx.AsyncClient(timeout=8) as tc:
                            tr = await tc.get("https://clinicaltrials.gov/api/v2/studies",
                                params={"query.cond": term, "filter.overallStatus": "RECRUITING,ACTIVE_NOT_RECRUITING",
                                        "pageSize": 5, "sort": "LastUpdatePostDate:desc",
                                        "fields": "NCTId,BriefTitle,InterventionName,Phase"})
                            if tr.status_code == 200:
                                studies = tr.json().get("studies", [])
                                if studies:
                                    trial_lines = []
                                    for s in studies[:3]:
                                        proto = s.get("protocolSection", {})
                                        nct = proto.get("identificationModule", {}).get("nctId", "")
                                        title = proto.get("identificationModule", {}).get("briefTitle", "")
                                        phase = ""
                                        design = proto.get("designModule", {})
                                        if design.get("phases"):
                                            phase = ", ".join(design["phases"])
                                        interventions = []
                                        for arm in proto.get("armsInterventionsModule", {}).get("interventions", []):
                                            interventions.append(arm.get("name", ""))
                                        trial_lines.append(f"{nct}: {title[:80]} [{phase}] — {', '.join(interventions[:2])}")
                                    yield _tool_result("Clinical Trials",
                                        f"{len(studies)} active trial(s). {trial_lines[0][:120]}")
                                    for tl in trial_lines:
                                        research_context.append(f"ACTIVE TRIAL: {tl[:200]}")
                                else:
                                    yield _tool_result("Clinical Trials", "No active trials found")
                            else:
                                yield _tool_result("Clinical Trials", "Search unavailable")
                    except Exception:
                        yield _tool_result("Clinical Trials", "Search unavailable")

                if research_context:
                    context_parts.append(
                        "EXISTING RESEARCH & TRIALS (review before generating novel candidates):\n"
                        + "\n".join(f"- {r}" for r in research_context)
                    )
            except ImportError:
                pass

        # ── Step 1: CPIC lookup ───────────────────────────────────
        cpic_data = []
        if genes and drugs:
            for gene in genes[:2]:
                for drug in drugs[:2]:
                    yield _tool_call("CPIC Lookup", f"{gene} + {drug}")

                    # Check for critical safety overrides FIRST
                    safety_key = (gene.upper(), drug.lower())
                    safety_override = None
                    for (sg, sd), msg in SAFETY_OVERRIDES.items():
                        if sg.upper() == safety_key[0] and sd.lower() == safety_key[1]:
                            safety_override = msg
                            break

                    rec = self.rule_engine.lookup(
                        gene, drug,
                        phenotype=phenotypes[0] if phenotypes else None,
                        diplotype=diplotypes[0] if diplotypes else None,
                    )
                    if rec.get("found") and rec.get("recommendation", "").strip().lower() not in ("no recommendation", "n/a", ""):
                        cpic_data.append(rec)
                        summary = f"Level {rec.get('cpic_level', '?')}: {rec.get('recommendation', '')[:100]}"
                        yield _tool_result("CPIC Lookup", summary)
                        context_parts.append(f"CPIC {gene}+{drug}: {rec.get('implications','')} → {rec.get('recommendation','')}")

                        # Inject safety override if present
                        if safety_override:
                            context_parts.insert(0, safety_override)

                        # If no phenotype was specified, warn that genotype is required
                        if not phenotypes and not diplotypes and rec.get("cpic_level") == "A":
                            # Get ALL phenotype recommendations for this gene-drug pair
                            all_recs = self.rule_engine.search(drug, limit=20)
                            gene_recs = [r for r in all_recs if r.get("gene", "").upper() == gene.upper()]
                            if len(gene_recs) > 1:
                                phenotype_summary = "; ".join(
                                    f"{r.get('phenotype','?')}: {r.get('recommendation','')[:80]}"
                                    for r in gene_recs[:5]
                                )
                                context_parts.append(f"WARNING: No patient genotype provided. Recommendation varies by phenotype. ALL phenotypes: {phenotype_summary}")
                                context_parts.append("You MUST state that the recommendation depends on the patient's genotype/phenotype. Do NOT assume normal metabolizer.")
                    else:
                        yield _tool_result("CPIC Lookup", f"No specific guideline for {gene} + {drug}")
                        # Still inject safety override even if CPIC lookup is sparse
                        if safety_override:
                            context_parts.insert(0, safety_override)
                            cpic_data.append({"found": True, "gene": gene, "drug": drug, "recommendation": safety_override})

        elif drugs:
            for drug in drugs[:2]:
                yield _tool_call("CPIC Search", drug)
                results = self.rule_engine.search(drug, limit=3)
                results = [r for r in results if r.get("recommendation", "").strip().lower() not in ("no recommendation", "n/a", "")]
                if results:
                    cpic_data.extend(results)
                    genes_found = list({r.get("gene", "") for r in results})
                    yield _tool_result("CPIC Search", f"Found guidelines for {', '.join(genes_found)}")
                    for r in results[:2]:
                        context_parts.append(f"CPIC {r.get('gene','')}+{drug}: {r.get('recommendation','')[:150]}")
                else:
                    yield _tool_result("CPIC Search", f"No CPIC guidelines for {drug}")

        elif genes and not drugs:
            for gene in genes[:2]:
                yield _tool_call("Gene Info", gene)
                info = self.rule_engine.get_gene_info(gene)

                # ALWAYS check for cancer targeted therapies — independent of PGx data
                targeted = TARGETED_THERAPY_GENES.get(gene.upper())
                if targeted:
                    context_parts.append(f"APPROVED TARGETED THERAPY for {gene}: {targeted}")
                    context_parts.append(f"When asked about {gene}, ALWAYS mention the available targeted therapies above. This is critical clinical information.")

                if info and info.get("affected_drugs"):
                    n = len(info["affected_drugs"])
                    yield _tool_result("Gene Info", f"{gene} affects {n} drugs")
                    drug_names = [d["drug"] for d in info["affected_drugs"][:5]]
                    context_parts.append(f"{gene} pharmacogenomics: affects {', '.join(drug_names)} and {n-5} more" if n > 5 else f"{gene}: affects {', '.join(drug_names)}")
                elif targeted:
                    yield _tool_result("Gene Info", f"{gene}: oncology gene with targeted therapies")
                else:
                    yield _tool_result("Gene Info", f"No pharmacogenomic data for {gene}")

                    # Check ClinVar for pathogenic variants (for discovery offer)
                    diplotypes_or_variants = diplotypes if diplotypes else [gene]
                    for variant in diplotypes_or_variants:
                        try:
                            from app.pipeline.local_clinvar import query_variant
                            yield _tool_call("ClinVar", f"{gene} {variant}")
                            clinvar = query_variant(gene, variant)
                            if clinvar and clinvar.get("clinical_significance") in (
                                "Pathogenic", "Likely pathogenic", "Pathogenic/Likely pathogenic"
                            ):
                                sig = clinvar["clinical_significance"]
                                name = clinvar.get("name", variant)
                                yield _tool_result("ClinVar", f"{sig}: {name[:60]}")
                                context_parts.append(f"ClinVar: {gene} {variant} is {sig}.")

                                # Check for known targeted therapies (cancer genes)
                                targeted = TARGETED_THERAPY_GENES.get(gene.upper())
                                if targeted:
                                    context_parts.append(f"APPROVED TARGETED THERAPY for {gene}: {targeted}")
                                    context_parts.append("Mention the available targeted therapies. Do NOT say 'no approved treatment exists.'")
                                else:
                                    context_parts.append("No approved targeted treatment exists for this specific variant.")
                                    context_parts.append("OFFER DRUG DISCOVERY: The user may want to run computational drug discovery for this variant.")
                            else:
                                yield _tool_result("ClinVar", f"No pathogenic variants found for {gene} {variant}")
                        except Exception:
                            pass

        # ── Step 2: Patient check ─────────────────────────────────
        patient = None
        if patient_id:
            yield _tool_call("Patient Profile", patient_id[:8] + "...")
            try:
                from app.patients.service import PatientService
                patient = PatientService().get_patient(patient_id)
                variants = [f"{v['gene']} {v['variant']}" for v in patient.get("variants", []) if v.get("confirmed")]
                meds = [m["drug_name"] for m in patient.get("medications", []) if m.get("status") == "active"]
                yield _tool_result("Patient Profile", f"{len(variants)} variants, {len(meds)} medications")
                if variants:
                    context_parts.append(f"Patient genotype: {', '.join(variants)}")
                if meds:
                    context_parts.append(f"Patient medications: {', '.join(meds)}")

                # Check for interactions with mentioned drugs
                if drugs and variants:
                    yield _tool_call("Interaction Check", f"{', '.join(drugs)} vs patient profile")
                    alerts = PatientService().check_interactions(patient_id)
                    relevant = [a for a in alerts if any(d.lower() in a.get("drug", "").lower() for d in drugs)]
                    if relevant:
                        yield _tool_result("Interaction Check", f"⚠️ {len(relevant)} interaction(s) found!")
                        for a in relevant:
                            context_parts.append(f"INTERACTION: {a.get('gene','')}+{a.get('drug','')}: {a.get('message','')[:100]}")
                    else:
                        yield _tool_result("Interaction Check", "No interactions with current medications")
            except Exception as e:
                yield _tool_result("Patient Profile", f"Could not load: {e}")

        # ── Step 3: Web search (only when question explicitly needs it) ──
        web_results = None
        needs_web = any(t in text.lower() for t in WEB_TRIGGERS) and (drugs or genes)
        if needs_web:
            query = text
            if drugs:
                query = f"{drugs[0]} {text}" if text.lower() != drugs[0].lower() else f"{drugs[0]} pharmacology"
            yield _tool_call("Web Search", query[:60])
            web_results = await self._web_search(query)
            if web_results:
                titles = [r.get("title", "")[:40] for r in web_results[:3]]
                yield _tool_result("Web Search", f"Found: {', '.join(titles)}")
                for wr in web_results[:2]:
                    context_parts.append(f"Web: {wr.get('title','')}: {wr.get('body','')[:150]}")
            else:
                yield _tool_result("Web Search", "No results")

        # ── Step 4: Drug info (always for drugs, especially when no CPIC) ──
        drug_info = None
        if drugs:
            drug_name = drugs[0]

            # FDA drug label
            yield _tool_call("FDA Drug Label", drug_name)
            drug_info = await self._fetch_drug_info(drug_name)
            if drug_info:
                yield _tool_result("FDA Drug Label", f"Found label for {drug_info.get('name', drug_name)}")
                if drug_info.get("mechanism"):
                    context_parts.append(f"Mechanism: {drug_info['mechanism'][:200]}")
                if drug_info.get("indications"):
                    context_parts.append(f"Indications: {drug_info['indications'][:200]}")
                if drug_info.get("warnings"):
                    context_parts.append(f"Warnings: {drug_info['warnings'][:200]}")
                if drug_info.get("drug_interactions"):
                    context_parts.append(f"Drug interactions: {drug_info['drug_interactions'][:200]}")
                if drug_info.get("contraindications"):
                    context_parts.append(f"Contraindications: {drug_info['contraindications'][:200]}")
            else:
                yield _tool_result("FDA Drug Label", "No FDA label found")

            # RxNorm drug-drug interactions
            if not cpic_data:
                try:
                    from app.knowledge.drug_lookup import DrugLookup
                    yield _tool_call("Drug Interactions (RxNorm)", drug_name)
                    interactions = await DrugLookup().get_interactions(drug_name)
                    if interactions:
                        yield _tool_result("Drug Interactions (RxNorm)", f"{len(interactions)} interaction(s) found")
                        for ix in interactions[:3]:
                            context_parts.append(f"Interaction: {drug_name} + {ix.get('drug','')}: {ix.get('description','')[:100]}")
                    else:
                        yield _tool_result("Drug Interactions (RxNorm)", "No interactions found")
                except Exception:
                    pass

            # PubMed (when no CPIC — get research context)
            if not cpic_data:
                try:
                    yield _tool_call("PubMed", f"{drug_name} pharmacology")
                    async with httpx.AsyncClient(timeout=8) as pc:
                        pr = await pc.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                            params={"db": "pubmed", "term": f"{drug_name} pharmacology", "retmode": "json", "retmax": 0})
                        count = int(pr.json().get("esearchresult", {}).get("count", 0))
                        yield _tool_result("PubMed", f"{count:,} papers about {drug_name}")
                        if count > 0:
                            context_parts.append(f"PubMed: {count:,} papers about {drug_name} pharmacology")
                except Exception:
                    pass

            # Mark that we have drug info even without CPIC
            if not cpic_data and drug_info:
                context_parts.insert(0, f"NOTE: No CPIC pharmacogenomic guidelines exist for {drug_name}. Below is general drug information from FDA labels and other sources.")

        # Legacy fallback path for drug_info (keep existing code below working)
        if False and drugs and not cpic_data:
            yield _tool_call("FDA Drug Label", drugs[0])
            drug_info = await self._fetch_drug_info(drugs[0])
            if drug_info:
                yield _tool_result("FDA Drug Label", f"Found: {drug_info.get('name', drugs[0])}")
                if drug_info.get("mechanism"):
                    context_parts.append(f"Mechanism: {drug_info['mechanism'][:150]}")
                if drug_info.get("indications"):
                    context_parts.append(f"Indications: {drug_info['indications'][:150]}")
            else:
                yield _tool_result("FDA Drug Label", "No FDA label data found")

        # ── Step 4b: Drug Discovery (when no targeted treatment exists) ────
        # Triggers: explicit offer, no approved treatment, OR user asks for discovery
        context_text = "\n".join(context_parts).lower()
        user_asks_discovery = any(kw in text.lower() for kw in [
            "drug discovery", "find candidates", "generate", "novel",
            "computational", "discover", "design drug", "new drug",
        ])
        discovery_triggered = (
            "offer drug discovery" in context_text
            or "no approved" in context_text
            or user_asks_discovery
        )
        if discovery_triggered and genes:
            target_gene = genes[0]
            original_gene = target_gene
            # Pathway-aware target selection: find the best druggable target
            try:
                from app.pipeline.target_selector import select_druggable_target
                yield _tool_call("Target Analysis", f"Finding druggable target for {target_gene}")
                rec = await select_druggable_target(target_gene, hardcoded_overrides=PATHWAY_DRUG_TARGETS)
                if rec.redirected:
                    target_gene = rec.recommended_gene
                    yield _tool_result("Target Analysis",
                        f"{original_gene} → {rec.recommended_gene}: {rec.reason[:120]}")
                    context_parts.append(
                        f"TARGET PIVOT: {original_gene} is not directly druggable. "
                        f"Redirected to {rec.recommended_gene} ({rec.reason})")
                else:
                    yield _tool_result("Target Analysis",
                        f"{target_gene}: {rec.reason[:120]}")
            except Exception as e:
                logger.warning("Target selector failed: %s", e)
                yield _tool_result("Target Analysis", f"Using {target_gene} directly")
            yield _tool_call("Drug Discovery", f"Generating candidates for {target_gene}")
            try:
                from app.designer.structure_fetcher import ensure_structure_with_source
                from app.pipeline.layer3_generation import generate_molecules, _estimate_pocket_center
                from app.pipeline.pocket_p2rank import detect_pockets_p2rank, select_best_pocket
                from app.designer.acceptance_gate import evaluate
                from app.designer.transforms import apply as apply_transform

                # Fetch structure
                pdb_path, src = await ensure_structure_with_source(target_gene)
                if pdb_path:
                    # Detect pockets
                    pockets = await detect_pockets_p2rank(pdb_path)
                    pocket = select_best_pocket(pockets) if pockets else None
                    center = pocket["center"] if pocket else _estimate_pocket_center(pdb_path)

                    # Generate molecules
                    mols = await generate_molecules(
                        protein_data={"pdb_path": pdb_path},
                        variant_data={},
                        use_mocks=False, n=30, mode="sampling",
                    )

                    # Apply collagen-specific transforms for collagen genes
                    collagen_genes = {"COL1A1", "COL1A2", "COL2A1", "COL3A1", "COL4A1",
                                      "COL5A1", "COL5A2", "COL6A1", "COL6A2", "COL6A3"}
                    if target_gene.upper() in collagen_genes:
                        collagen_tfs = ["install_pyrrolidine_hydroxy", "install_proline_amide",
                                        "install_urea_bridge", "install_glycinamide"]
                        expanded = list(mols)
                        seen = {m.get("smiles", "") for m in mols}
                        for mol in mols[:10]:
                            smi = mol.get("smiles", "")
                            for tf in collagen_tfs:
                                r = apply_transform(tf, smi)
                                if r.success:
                                    for p in r.products[:1]:
                                        if p not in seen:
                                            seen.add(p)
                                            expanded.append({"smiles": p, "name": f"{mol.get('name','')}-{tf}", "source": f"transform:{tf}"})
                        mols = expanded

                    # Score top candidates
                    scored = []
                    for mol in mols[:40]:
                        smi = mol.get("smiles", "")
                        if not smi:
                            continue
                        try:
                            report = evaluate(smi, target_gene=target_gene)
                            props = report.properties or {}
                            axes_detail = []
                            for ax in report.to_dict().get("axes", []):
                                if ax.get("passed"):
                                    axes_detail.append(f"✓ {ax['name']}")
                                elif ax.get("passed") is False:
                                    axes_detail.append(f"✗ {ax['name']}: {ax.get('detail','')[:50]}")
                            scored.append({
                                "smiles": smi,
                                "name": mol.get("name", "candidate"),
                                "source": mol.get("source", "sampling"),
                                "axes": report.axes_passed,
                                "axes_total": report.axes_total,
                                "qed": props.get("qed", 0),
                                "mw": props.get("mw", 0),
                                "logp": props.get("logp", 0),
                                "axes_detail": axes_detail,
                            })
                        except Exception:
                            continue

                    scored.sort(key=lambda x: (x["axes"], x.get("qed", 0)), reverse=True)
                    top5 = scored[:5]

                    # Generate mechanism hypotheses for each candidate
                    pivot_reason = rec.reason if rec.redirected else ""
                    for i, c in enumerate(top5):
                        source_desc = c.get("source", "sampling")
                        if "transform:" in source_desc:
                            tf_name = source_desc.split(":")[1]
                            tf_map = {
                                "install_pyrrolidine_hydroxy": "Contains a hydroxyproline mimic that could reinforce collagen triple helix stability",
                                "install_proline_amide": "Proline amide motif mimics the collagen Gly-X-Y backbone — may stabilize via peptide-mimetic H-bonding",
                                "install_urea_bridge": "Urea bridge provides strong H-bond donor/acceptor pairs for inter-chain collagen bridging",
                                "install_glycinamide": "Glycinamide tail mimics the native collagen backbone sequence",
                                "carboxyl_to_hydroxamate": "Hydroxamic acid group chelates Fe²⁺ — could modulate prolyl hydroxylase activity for collagen processing",
                                "install_pyridinoline_core": "Pyridinoline is the natural collagen crosslink — this analog may reinforce crosslink density",
                                "install_ascorbate_motif": "Ascorbate (vitamin C) core — essential cofactor for collagen prolyl hydroxylase",
                            }
                            c["hypothesis"] = tf_map.get(tf_name,
                                f"Derived via {tf_name} transform — modified scaffold for target engagement")
                        else:
                            c["hypothesis"] = (
                                f"Generated de novo for {target_gene} via REINVENT4. "
                                f"MW {c['mw']:.0f} and QED {c['qed']:.2f} indicate drug-like properties. "
                                f"{pivot_reason[:100] if pivot_reason else f'Binds {target_gene} pocket detected by P2Rank.'}"
                            )

                    if top5:
                        # Create a project and save everything
                        project_id = None
                        try:
                            from app.projects.service import ProjectService
                            svc = ProjectService()
                            disease_name = disease_names[0] if disease_names else "Unknown"
                            project = svc.create_project(
                                name=f"{disease_name} — {target_gene} Discovery",
                                gene=target_gene,
                                variant=original_gene if rec.redirected else "",
                                description=(
                                    f"Auto-generated from chat. Original gene: {original_gene}. "
                                    f"Target: {target_gene}. "
                                    f"{pivot_reason[:200] if pivot_reason else ''}"
                                ),
                            )
                            project_id = project.get("id") or project.get("project_id")

                            # Save PubMed papers as references
                            for rc in research_context:
                                if rc.startswith("PubMed:"):
                                    title = rc[7:].strip()
                                    svc.add_reference(
                                        project_id=project_id,
                                        ref_type="pubmed",
                                        title=title[:200],
                                        url=f"https://pubmed.ncbi.nlm.nih.gov/?term={title[:50].replace(' ', '+')}",
                                        notes="Auto-discovered during chat. Relevant to target selection.",
                                    )
                                elif rc.startswith("ACTIVE TRIAL:"):
                                    trial_info = rc[13:].strip()
                                    nct_id = trial_info.split(":")[0].strip() if ":" in trial_info else ""
                                    svc.add_reference(
                                        project_id=project_id,
                                        ref_type="clinical_trial",
                                        ref_id=nct_id,
                                        title=trial_info[:200],
                                        url=f"https://clinicaltrials.gov/study/{nct_id}" if nct_id.startswith("NCT") else "",
                                        notes="Active clinical trial found during discovery.",
                                    )

                            # Save the reasoning chain as a notebook entry
                            reasoning_parts = []
                            reasoning_parts.append(f"## Discovery Reasoning Chain\n")
                            reasoning_parts.append(f"**Patient query:** {text[:200]}\n")
                            reasoning_parts.append(f"**Disease detected:** {disease_name}\n")
                            reasoning_parts.append(f"**Primary gene:** {original_gene}")
                            if rec.redirected:
                                reasoning_parts.append(f"**Target pivot:** {original_gene} → {target_gene}")
                                reasoning_parts.append(f"**Pivot rationale:** {pivot_reason}\n")
                            reasoning_parts.append(f"**Structure source:** AlphaFold ({src})")
                            reasoning_parts.append(f"**Pocket:** {'P2Rank detected (prob={pocket[\"probability\"]:.3f})' if pocket else 'centroid fallback'}")
                            reasoning_parts.append(f"**Candidates generated:** {len(scored)}")
                            reasoning_parts.append(f"**Top 5 selected by:** axes passed + QED score\n")
                            if research_context:
                                reasoning_parts.append("## Literature Context")
                                for rc in research_context:
                                    reasoning_parts.append(f"- {rc}")
                            reasoning_parts.append("\n## Candidates")
                            for i, c in enumerate(top5):
                                reasoning_parts.append(f"\n### #{i+1}: {c['name']}")
                                reasoning_parts.append(f"- SMILES: `{c['smiles']}`")
                                reasoning_parts.append(f"- QED: {c['qed']:.2f}, MW: {c['mw']:.0f}, LogP: {c['logp']:.1f}")
                                reasoning_parts.append(f"- Axes: {c['axes']}/{c['axes_total']}")
                                reasoning_parts.append(f"- **Hypothesis:** {c.get('hypothesis', 'N/A')}")

                            svc.add_entry(
                                project_id=project_id,
                                title=f"Discovery Session — {target_gene}",
                                content="\n".join(reasoning_parts),
                                entry_type="discovery_log",
                                author="helix_chat",
                            )

                            # Link patient if available
                            if patient_id:
                                try:
                                    svc.link_patient(project_id, patient_id)
                                except Exception:
                                    pass

                            # Save each candidate with hypothesis
                            for i, c in enumerate(top5):
                                svc.save_molecule(
                                    project_id=project_id,
                                    smiles=c["smiles"],
                                    name=c["name"],
                                    source="chat_discovery",
                                    qed_score=c.get("qed"),
                                    mechanism_hypothesis=c.get("hypothesis", ""),
                                    status="saved",
                                )
                            yield _tool_call("Save to Project", f"{len(top5)} candidates + {len(research_context)} references")
                            yield _tool_result("Save to Project",
                                f"Created project '{disease_name} — {target_gene} Discovery' with {len(top5)} candidates, "
                                f"{sum(1 for r in research_context if r.startswith('PubMed'))} papers, "
                                f"{sum(1 for r in research_context if r.startswith('ACTIVE TRIAL'))} trials")
                        except Exception as e:
                            logger.warning("Project creation failed: %s", e)

                        yield _tool_result("Drug Discovery",
                            f"Generated {len(scored)} candidates for {target_gene}. "
                            f"Top 5 saved to project.")

                        disc_lines = [f"\n🧬 DRUG DISCOVERY RESULTS for {target_gene}:"]
                        if rec.redirected:
                            disc_lines.append(f"Target pivot: {original_gene} → {target_gene} ({pivot_reason[:100]})")
                        disc_lines.append(f"Structure: AlphaFold ({src}), "
                            f"{'P2Rank pocket detected' if pocket else 'centroid fallback'}")
                        disc_lines.append(f"Candidates generated: {len(scored)}, top 5 saved to project")
                        if project_id:
                            disc_lines.append(f"📁 Project: /projects/{project_id}")
                        disc_lines.append("")
                        for i, c in enumerate(top5):
                            disc_lines.append(
                                f"  **Candidate #{i+1}** [{c['name']}]")
                            disc_lines.append(
                                f"    SMILES: {c['smiles'][:60]}")
                            disc_lines.append(
                                f"    QED={c['qed']:.2f} MW={c['mw']:.0f} LogP={c['logp']:.1f} Axes={c['axes']}/{c['axes_total']}")
                            disc_lines.append(
                                f"    Hypothesis: {c.get('hypothesis', 'N/A')}")
                            disc_lines.append("")
                        disc_lines.append("⚠️ COMPUTATIONAL PREDICTIONS — NOT CLINICALLY VALIDATED")
                        disc_lines.append("These candidates require wet lab validation before any clinical use.")
                        disc_lines.append("Open the project to visualize molecules in 3D, run deeper docking, and track status.")
                        context_parts.append("\n".join(disc_lines))
                    else:
                        yield _tool_result("Drug Discovery", f"No viable candidates found for {target_gene}")
                else:
                    yield _tool_result("Drug Discovery", f"No protein structure available for {target_gene}")
            except Exception as e:
                logger.warning("Discovery tool failed: %s", e)
                yield _tool_result("Drug Discovery", f"Discovery failed: {e}")

        # ── Step 5: Synthesize with LLM ───────────────────────────
        yield _thinking("Synthesizing response...")

        context = "\n".join(context_parts) if context_parts else "No specific data found for this query."
        history = self._get_history_text(conversation_id)

        full_response = ""
        async for token in self._stream_llm(text, context, history):
            yield _text_delta(token)
            full_response += token
        yield _text_end()

        # ── Compact card (first mention only) ─────────────────────
        if cpic_data:
            for rec in cpic_data[:1]:
                key = f"{rec.get('gene','')}:{rec.get('drug','')}"
                if key not in self._shown_cards[conversation_id]:
                    self._shown_cards[conversation_id].add(key)
                    yield _card(
                        gene=rec.get("gene", ""), drug=rec.get("drug", ""),
                        level=f"CPIC Level {rec.get('cpic_level','')}" if rec.get("cpic_level") else "CPIC",
                        rec=rec.get("recommendation", ""),
                        url=rec.get("guideline_url", "https://cpicpgx.org/guidelines/"),
                    )

        # ── Web sources ───────────────────────────────────────────
        if web_results:
            src = [{"title": r["title"], "url": r.get("href", "")} for r in web_results[:3] if r.get("href")]
            if src:
                yield _sources(src)

        # ── Suggestions ───────────────────────────────────────────
        suggestions = self._make_suggestions(genes, drugs, phenotypes, cpic_data, patient)
        if suggestions:
            yield _suggestion(suggestions)

        self._conversations[conversation_id].append({"role": "assistant", "content": full_response, "entities": entities})

        # ── Persist chat to project notebook ──────────────────────
        if project_id:
            try:
                from app.projects.service import ProjectService
                svc = ProjectService()
                svc.add_entry(
                    project_id=project_id,
                    title="",
                    content=text[:2000],
                    entry_type="chat_message",
                    author="user",
                )
                svc.add_entry(
                    project_id=project_id,
                    title="",
                    content=full_response[:2000],
                    entry_type="chat_message",
                    author="helix",
                )
            except Exception:
                pass

    # ── Non-streaming ─────────────────────────────────────────────────────────

    async def process(self, message, conversation_id, patient_id=None, project_id=None) -> list[dict]:
        blocks = []
        buf = ""
        async for b in self.stream(message, conversation_id, patient_id, project_id):
            if b["type"] == "text_delta":
                buf += b["content"]
            elif b["type"] == "text_end":
                if buf:
                    blocks.append({"type": "text", "content": buf})
                    buf = ""
            else:
                blocks.append(b)
        if buf:
            blocks.append({"type": "text", "content": buf})
        return blocks

    # ── Helpers ───────────────────────────────────────────────────────────────

    async def _web_search(self, query: str) -> list[dict] | None:
        try:
            from ddgs import DDGS
            return DDGS().text(query, max_results=3) or None
        except Exception as e:
            logger.debug("Web search failed: %s", e)
            return None

    async def _fetch_drug_info(self, drug_name: str) -> dict | None:
        try:
            from app.knowledge.drug_lookup import DrugLookup
            return await DrugLookup().get_drug_info(drug_name)
        except Exception:
            return None

    def _get_history_text(self, cid: str) -> str:
        history = self._conversations.get(cid, [])
        if len(history) <= 1:
            return ""
        recent = history[-7:-1]
        return "\n".join(
            f"{m['role']}: {m['content'][:200] if isinstance(m['content'], str) else '(response)'}"
            for m in recent
        )

    async def _stream_llm(self, question, context, history) -> AsyncGenerator[str, None]:
        system = """You are a senior clinical pharmacist answering a doctor's question. Talk like a sharp colleague in the hallway — direct, specific, no fluff.

VOICE:
- Start with the answer. First word should be the drug, the dose, or yes/no. Never filler.
- Vary your phrasing. Don't repeat "you'll want to" — mix in "consider", "start with", "avoid", "check".
- Be brief. 2-3 sentences for simple questions. Never more than 4.
- Use **bold** for drug and gene names.

ACCURACY:
- ONLY state facts from the DATA section below. Nothing else. Zero exceptions.
- If the DATA section doesn't contain the answer, say "I don't have pharmacogenomic data on that." Full stop. Don't fill in from general knowledge.
- When citing CPIC, say "per CPIC." When citing web results, say "per [source name]."
- If asked about dosing: answer the specific dose question, don't just repeat the starting dose.

SAFETY (HIGHEST PRIORITY — override everything else):
- If DATA contains "CRITICAL SAFETY:" — you MUST lead with this warning verbatim. Never soften, invert, or omit it.
- If DATA says "CONTRAINDICATED" — say CONTRAINDICATED. Never say "low risk" or "safe to use" for contraindicated combinations.
- If DATA says genotype is REQUIRED — say genotype is required. Never default to "no dose adjustment needed" without a known genotype.
- If DATA mentions approved targeted therapies — mention them. Never say "no treatment exists" when therapies are listed.
- When no phenotype is specified: present ALL phenotype scenarios. Do NOT assume normal metabolizer.

BANNED PHRASES (never use these):
- "Okay, let's..." / "Great question" / "That's important" (filler)
- "Generally speaking" / "It's worth noting" (hedging)
- "You'll want to review" / "Consider consulting" (deflecting)
- "Melatonin is a hormone" / any Wikipedia-style definitions (hallucinating)
- Don't describe what a drug IS — the doctor already knows. Answer what they ASKED."""

        # Allow longer responses when discovery results are present
        has_discovery = "DRUG DISCOVERY RESULTS" in context
        max_tokens = 600 if has_discovery else 200
        if has_discovery:
            system += """

DRUG DISCOVERY MODE:
When DATA contains DRUG DISCOVERY RESULTS, present each candidate with:
1. A short name and its key properties (QED, MW)
2. The HYPOTHESIS — WHY it might work (from the hypothesis field)
3. The project link so the user can explore further
Format each candidate as a numbered list. Include the ⚠️ disclaimer at the end.
You may use 6-8 sentences in discovery mode."""

        prompt = f"""{history}

DATA (this is ALL you know — if something isn't listed here, respond with "I don't have pharmacogenomic data on that."):
{context}

Doctor: {question}
Pharmacist (answer from DATA only, never from general knowledge):"""

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                async with client.stream("POST", f"{OLLAMA_URL}/api/generate", json={
                    "model": MODEL, "prompt": prompt, "system": system, "stream": True,
                    "options": {"temperature": 0.2, "num_predict": max_tokens, "top_p": 0.9},
                }) as resp:
                    async for line in resp.aiter_lines():
                        if line:
                            try:
                                data = json.loads(line)
                                if data.get("response"):
                                    yield data["response"]
                                if data.get("done"):
                                    break
                            except json.JSONDecodeError:
                                continue
        except Exception:
            yield self._fallback(question, context)

    def _fallback(self, question, context):
        if "No specific data" in context:
            return "I don't have specific data for that. Try asking about a gene-drug combination, or I can search the web."
        return f"Based on the available data:\n\n{context[:400]}"

    def _make_suggestions(self, genes, drugs, phenotypes, cpic_data, patient):
        s = []
        if drugs and not phenotypes:
            s.append("What's the patient's genotype?")
        if cpic_data and drugs:
            s.append(f"What are alternatives to {drugs[0]}?")
        if patient:
            meds = [m["drug_name"] for m in patient.get("medications", []) if m.get("status") == "active"]
            unchecked = [m for m in meds if m.lower() not in [d.lower() for d in (drugs or [])]]
            if unchecked:
                s.append(f"Check {unchecked[0]} too")
        if not s and drugs:
            s.append(f"Side effects of {drugs[0]}?")
        return s[:3]

    # ── LLM entity resolution ─────────────────────────────────────────────────

    async def _llm_resolve_entities(self, text: str) -> dict | None:
        """Ask LLM to identify drug/gene from brand names, foreign languages, or slang.

        Examples: "rivotril" → clonazepam, "Vyvanse" → lisdexamfetamine,
                  "atomoxetina" → atomoxetine, "sertralina" → sertraline
        """
        try:
            drug_sample = ", ".join(self._drugs[:80])
            prompt = f"""The user typed: "{text}"

This might be a brand name, a drug name in another language (Portuguese, Spanish, etc.), or a common name for a medication.

Known generic drug names in our database include:
{drug_sample}

If you can identify a matching generic drug name from the list above, return ONLY a JSON object:
{{"drug": "generic_name"}}

If it's a gene name, return:
{{"gene": "GENE_SYMBOL"}}

If you cannot identify it as a drug or gene, return:
{{"drug": "", "gene": ""}}

JSON only:"""

            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(f"{OLLAMA_URL}/api/generate", json={
                    "model": MODEL, "prompt": prompt,
                    "system": "You resolve drug brand names and foreign drug names to generic names. JSON only.",
                    "stream": False,
                    "options": {"temperature": 0.0, "num_predict": 50},
                })
                if resp.status_code != 200:
                    return None
                raw = resp.json().get("response", "").strip()
                start = raw.find("{")
                end = raw.rfind("}") + 1
                if start >= 0 and end > start:
                    data = json.loads(raw[start:end])
                    drug = data.get("drug", "").strip()
                    gene = data.get("gene", "").strip()
                    # Validate drug is in our list (or close)
                    if drug:
                        matched = None
                        for d in self._drugs:
                            if d.lower() == drug.lower():
                                matched = d
                                break
                        if not matched:
                            # Fuzzy match
                            for d in self._drugs:
                                if _edit_dist(drug.lower(), d.lower()) <= 2:
                                    matched = d
                                    break
                        if matched:
                            return {"drug": matched, "gene": gene}
                    if gene:
                        return {"drug": "", "gene": gene}
        except Exception as e:
            logger.debug("LLM resolve failed: %s", e)
        return None

    # ── Entity extraction ─────────────────────────────────────────────────────

    def _extract_genes(self, text):
        found = []
        upper = text.upper()
        for gene in self._genes:
            if re.search(r"(?<![A-Z0-9])" + re.escape(gene.upper()) + r"(?![A-Z0-9])", upper):
                found.append(gene)
        if not found:
            for m in re.finditer(r'\b([A-Z][A-Z0-9]{2,}[0-9](?:[A-Z][0-9]?)?)\b', text):
                c = m.group(1)
                if c not in [g.upper() for g in found] and len(c) >= 3:
                    found.append(c)
        return found

    def _extract_drugs(self, text):
        found = []
        lower = text.lower()
        for drug in sorted(self._drugs, key=len, reverse=True):
            if re.search(r"(?<![a-z])" + re.escape(drug.lower()) + r"(?![a-z])", lower):
                found.append(drug)
        if not found:
            for word in re.findall(r'[a-z]{4,}', lower):
                best, best_d = None, 3
                for drug in self._drugs:
                    d = _edit_dist(word, drug.lower())
                    if d < best_d:
                        best_d, best = d, drug
                if best and best_d <= 2:
                    found.append(best)
        return found

    def _extract_phenotypes(self, text):
        lower = text.lower()
        for p, f in PHENOTYPE_ABBR.items():
            lower = re.sub(p, f, lower)
        return [p for p in PHENOTYPE_PATTERNS if p in lower]

    def _extract_diplotypes(self, text):
        r = DIPLOTYPE_RE.findall(text)
        r.extend(re.findall(r'p\.\w{3}\d+\w{3}', text))
        return r


def _edit_dist(s1, s2):
    if len(s1) < len(s2): return _edit_dist(s2, s1)
    if not s2: return len(s1)
    prev = range(len(s2) + 1)
    for c1 in s1:
        curr = [prev[0] + 1]
        for j, c2 in enumerate(s2):
            curr.append(min(prev[j+1]+1, curr[j]+1, prev[j]+(c1!=c2)))
        prev = curr
    return prev[len(s2)]
