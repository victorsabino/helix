"""Dosing calculator based on CPIC guidelines + patient factors."""

DOSING_ADJUSTMENTS: dict[tuple[str, str, str], dict] = {
    ("CYP2D6", "codeine", "Poor Metabolizer"): {
        "action": "avoid",
        "message": "Avoid codeine. No dose adjustment possible — drug is ineffective.",
        "alternatives": [
            {"drug": "morphine", "dose": "Start 10mg PO q4h PRN", "reason": "No CYP2D6 dependency"},
            {"drug": "oxycodone", "dose": "Start 5mg PO q6h PRN", "reason": "Partial CYP2D6, effective at standard dose"},
        ],
    },
    ("CYP2D6", "codeine", "Ultrarapid Metabolizer"): {
        "action": "avoid",
        "message": "Avoid codeine. Ultrarapid metabolizers convert codeine to morphine too rapidly — risk of respiratory depression.",
        "alternatives": [
            {"drug": "morphine", "dose": "Start 10mg PO q4h PRN", "reason": "Predictable metabolism"},
            {"drug": "hydromorphone", "dose": "Start 2mg PO q4-6h PRN", "reason": "No CYP2D6 dependency"},
        ],
    },
    ("CYP2D6", "amitriptyline", "Poor Metabolizer"): {
        "action": "reduce",
        "message": "Reduce starting dose by 50%. Monitor with TDM.",
        "standard_dose": "25mg PO qHS",
        "adjusted_dose": "12.5mg PO qHS",
        "monitoring": "Therapeutic drug monitoring after 5-7 days",
    },
    ("CYP2D6", "amitriptyline", "Ultrarapid Metabolizer"): {
        "action": "increase",
        "message": "Consider dose increase or alternative agent. Reduced drug exposure due to rapid metabolism.",
        "standard_dose": "25mg PO qHS",
        "adjusted_dose": "50mg PO qHS",
        "monitoring": "Therapeutic drug monitoring after 5-7 days",
    },
    ("CYP2C19", "clopidogrel", "Poor Metabolizer"): {
        "action": "switch",
        "message": "Switch to prasugrel or ticagrelor. Clopidogrel is a prodrug requiring CYP2C19 activation.",
        "alternatives": [
            {"drug": "prasugrel", "dose": "60mg loading, then 10mg daily", "reason": "No CYP2C19 dependency"},
            {"drug": "ticagrelor", "dose": "180mg loading, then 90mg BID", "reason": "No CYP2C19 dependency"},
        ],
    },
    ("CYP2C19", "clopidogrel", "Intermediate Metabolizer"): {
        "action": "consider_switch",
        "message": "Consider alternative antiplatelet therapy. Reduced clopidogrel activation may increase cardiovascular risk.",
        "alternatives": [
            {"drug": "prasugrel", "dose": "60mg loading, then 10mg daily", "reason": "No CYP2C19 dependency"},
            {"drug": "ticagrelor", "dose": "180mg loading, then 90mg BID", "reason": "No CYP2C19 dependency"},
        ],
    },
    ("CYP2C19", "omeprazole", "Poor Metabolizer"): {
        "action": "reduce",
        "message": "Consider dose reduction. PMs have 3-5x higher plasma levels.",
        "standard_dose": "20mg PO daily",
        "adjusted_dose": "10mg PO daily",
    },
    ("CYP2C19", "escitalopram", "Poor Metabolizer"): {
        "action": "reduce",
        "message": "Reduce dose by 50%. PMs have significantly higher escitalopram exposure.",
        "standard_dose": "10mg PO daily",
        "adjusted_dose": "5mg PO daily",
        "monitoring": "Monitor for QTc prolongation",
    },
    ("CYP2C19", "escitalopram", "Ultrarapid Metabolizer"): {
        "action": "increase",
        "message": "Consider dose increase or alternative SSRI. Reduced drug exposure in URMs.",
        "standard_dose": "10mg PO daily",
        "adjusted_dose": "20mg PO daily",
    },
    ("CYP2D6", "metoprolol", "Poor Metabolizer"): {
        "action": "reduce",
        "message": "Reduce dose by 75%. Monitor heart rate and blood pressure.",
        "standard_dose": "50mg PO BID",
        "adjusted_dose": "12.5mg PO BID",
        "monitoring": "Heart rate and blood pressure at 1 week",
    },
    ("CYP2D6", "tramadol", "Poor Metabolizer"): {
        "action": "avoid",
        "message": "Avoid tramadol. Minimal analgesic effect due to impaired conversion to active metabolite.",
        "alternatives": [
            {"drug": "acetaminophen", "dose": "500-1000mg PO q6h PRN", "reason": "No CYP2D6 dependency"},
            {"drug": "ibuprofen", "dose": "400-600mg PO q6-8h PRN", "reason": "No CYP2D6 dependency"},
        ],
    },
    ("CYP2D6", "tramadol", "Ultrarapid Metabolizer"): {
        "action": "avoid",
        "message": "Avoid tramadol. Risk of serotonin syndrome and opioid toxicity due to rapid conversion.",
        "alternatives": [
            {"drug": "acetaminophen", "dose": "500-1000mg PO q6h PRN", "reason": "No CYP2D6 dependency"},
        ],
    },
    ("VKORC1", "warfarin", "Sensitive"): {
        "action": "reduce",
        "message": "Start at lower warfarin dose. VKORC1 variant associated with increased warfarin sensitivity.",
        "standard_dose": "5mg PO daily",
        "adjusted_dose": "2-3mg PO daily",
        "monitoring": "INR within 3-5 days of initiation",
    },
    ("CYP2C9", "warfarin", "Poor Metabolizer"): {
        "action": "reduce",
        "message": "Reduce initial dose by 25-50%. CYP2C9 PM reduces warfarin clearance.",
        "standard_dose": "5mg PO daily",
        "adjusted_dose": "2-3mg PO daily",
        "monitoring": "INR monitoring twice weekly initially",
    },
    ("TPMT", "azathioprine", "Poor Metabolizer"): {
        "action": "avoid",
        "message": "Avoid azathioprine or mercaptopurine at standard doses. Risk of severe myelosuppression.",
        "alternatives": [
            {"drug": "mycophenolate", "dose": "Per transplant protocol", "reason": "No TPMT dependency"},
        ],
    },
    ("DPYD", "fluorouracil", "Poor Metabolizer"): {
        "action": "avoid",
        "message": "Avoid fluorouracil (5-FU) and capecitabine. Life-threatening toxicity risk in DPD-deficient patients.",
        "alternatives": [
            {"drug": "raltitrexed", "dose": "Per oncology protocol", "reason": "No DPD dependency"},
        ],
    },
}


def get_dosing_adjustment(gene: str, drug: str, phenotype: str) -> dict | None:
    """Get specific dosing adjustment for a gene-drug-phenotype combination."""
    key = (gene, drug.lower(), phenotype)
    # Try exact match first
    adj = DOSING_ADJUSTMENTS.get(key)
    if adj:
        return adj
    # Try case-insensitive phenotype match
    for k, v in DOSING_ADJUSTMENTS.items():
        if k[0].upper() == gene.upper() and k[1] == drug.lower() and k[2].lower() == phenotype.lower():
            return v
    return None


def format_dosing_block(dosing: dict) -> str:
    """Format dosing adjustment as markdown for display in chat."""
    lines = [f"**Dosing:** {dosing['message']}"]

    if dosing.get("standard_dose") and dosing.get("adjusted_dose"):
        lines.append(f"- Standard dose: {dosing['standard_dose']}")
        lines.append(f"- Adjusted dose: **{dosing['adjusted_dose']}**")

    if dosing.get("monitoring"):
        lines.append(f"- Monitoring: {dosing['monitoring']}")

    if dosing.get("alternatives"):
        lines.append("\n**Alternative options:**")
        for alt in dosing["alternatives"]:
            lines.append(f"- **{alt['drug']}** — {alt['dose']} _{alt.get('reason', '')}_")

    return "\n".join(lines)
