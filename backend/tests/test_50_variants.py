"""Stress test: 50 different gene/variant combos across many diseases."""
import asyncio
import time

import httpx

BASE = "http://localhost:8001"

# 50 real gene/variant combos spanning many disease areas
VARIANTS = [
    # Connective tissue disorders
    ("COL5A1", "p.Gly874Glu"),       # EDS classic type
    ("COL5A2", "p.Gly646Arg"),       # EDS classic type 2
    ("COL3A1", "p.Gly154Arg"),       # Vascular EDS
    ("COL1A1", "p.Gly352Ser"),       # Osteogenesis imperfecta
    ("COL1A2", "p.Gly448Arg"),       # Osteogenesis imperfecta
    ("FBN1", "p.Cys1039Tyr"),        # Marfan syndrome
    ("TGFBR1", "p.Arg487Trp"),       # Loeys-Dietz syndrome
    ("TGFBR2", "p.Arg460His"),       # Loeys-Dietz syndrome 2
    # Cancer
    ("BRCA1", "p.Arg1699Trp"),       # Breast/ovarian cancer
    ("BRCA2", "p.Arg2520Gln"),       # Breast cancer
    ("TP53", "p.Arg175His"),          # Li-Fraumeni (most common TP53 hotspot)
    ("APC", "p.Arg1450Ter"),          # Familial adenomatous polyposis
    ("RB1", "p.Arg320Ter"),           # Retinoblastoma
    ("VHL", "p.Arg167Gln"),           # Von Hippel-Lindau
    ("MLH1", "p.Arg226Ter"),          # Lynch syndrome
    ("MSH2", "p.Arg524Pro"),          # Lynch syndrome
    ("PTEN", "p.Arg130Gln"),          # Cowden syndrome
    ("RET", "p.Met918Thr"),           # MEN2B
    # Cardiology
    ("MYH7", "p.Arg403Gln"),          # Hypertrophic cardiomyopathy
    ("MYBPC3", "p.Arg502Trp"),        # Hypertrophic cardiomyopathy
    ("SCN5A", "p.Arg1623Gln"),        # Long QT / Brugada
    ("KCNQ1", "p.Arg518Ter"),         # Long QT type 1
    ("LMNA", "p.Arg471Cys"),          # Dilated cardiomyopathy
    ("PKP2", "p.Arg79Ter"),           # ARVC
    # Neurology
    ("HTT", "p.Gln18Pro"),            # Huntington-related
    ("SOD1", "p.Ala4Val"),            # ALS
    ("APP", "p.Val717Ile"),           # Alzheimer (London mutation)
    ("PSEN1", "p.Met146Leu"),         # Alzheimer early onset
    ("GBA", "p.Asn370Ser"),           # Gaucher / Parkinson risk
    ("PARK7", "p.Leu166Pro"),         # Parkinson (DJ-1)
    ("DYRK1A", "p.Arg205Ter"),        # Intellectual disability
    # Metabolic
    ("CFTR", "p.Phe508del"),          # Cystic fibrosis
    ("HBB", "p.Glu6Val"),            # Sickle cell disease
    ("PAH", "p.Arg408Trp"),           # Phenylketonuria
    ("HEXA", "p.Arg247Trp"),          # Tay-Sachs
    ("GLA", "p.Arg227Gln"),           # Fabry disease
    ("GAA", "p.Asp645Glu"),           # Pompe disease
    ("IDUA", "p.Trp402Ter"),          # Hurler syndrome (MPS I)
    # Blood disorders
    ("F5", "p.Arg506Gln"),            # Factor V Leiden
    ("HFE", "p.Cys282Tyr"),          # Hemochromatosis
    ("G6PD", "p.Val68Met"),           # G6PD deficiency
    # Ophthalmology
    ("RHO", "p.Pro23His"),            # Retinitis pigmentosa
    ("PAX6", "p.Arg240Ter"),          # Aniridia
    # Endocrine
    ("GCK", "p.Gly261Arg"),           # MODY2 diabetes
    ("HNF1A", "p.Arg272His"),         # MODY3 diabetes
    ("TSHR", "p.Pro162Ala"),          # Thyroid disease
    # Kidney
    ("PKD1", "p.Arg3277Cys"),         # Polycystic kidney
    ("COL4A5", "p.Gly624Asp"),        # Alport syndrome
    # Immune
    ("CYBB", "p.Arg226Ter"),          # Chronic granulomatous disease
    ("WAS", "p.Arg86Cys"),            # Wiskott-Aldrich syndrome
]


async def test_variant(client: httpx.AsyncClient, gene: str, variant: str, idx: int) -> dict:
    """Run one pipeline and return result summary."""
    t0 = time.time()
    try:
        resp = await client.post("/api/pipeline/start", json={"gene": gene, "variant": variant})
        if resp.status_code != 200:
            return {"gene": gene, "variant": variant, "status": "START_FAILED", "error": resp.text, "time": 0}
        job_id = resp.json()["job_id"]

        # Poll for completion
        for _ in range(60):
            resp = await client.get(f"/api/pipeline/{job_id}")
            job = resp.json()
            if job["status"] in ("completed", "failed"):
                break
            await asyncio.sleep(0.5)

        elapsed = round(time.time() - t0, 1)

        if job["status"] == "failed":
            return {"gene": gene, "variant": variant, "status": "FAILED", "error": job.get("error", "")[:80], "time": elapsed}

        # Get results
        var_resp = await client.get(f"/api/variants/{job_id}")
        var_data = var_resp.json() if var_resp.status_code == 200 else {}
        mol_resp = await client.get(f"/api/molecules/{job_id}")
        mol_data = mol_resp.json() if mol_resp.status_code == 200 else {}

        return {
            "gene": gene,
            "variant": variant,
            "status": "OK",
            "uniprot": var_data.get("uniprot_id", "?"),
            "clinical": var_data.get("clinical_significance", "?"),
            "score": var_data.get("pathogenicity_score"),
            "molecules": mol_data.get("total", 0),
            "time": elapsed,
        }
    except Exception as e:
        return {"gene": gene, "variant": variant, "status": "ERROR", "error": str(e)[:80], "time": round(time.time() - t0, 1)}


async def main():
    print(f"=== Helix Stress Test: {len(VARIANTS)} variants ===\n")

    # Run sequentially — NCBI rate limits at 3 req/sec
    results = []
    async with httpx.AsyncClient(base_url=BASE, timeout=60) as client:
        for idx, (gene, variant) in enumerate(VARIANTS):
            r = await test_variant(client, gene, variant, idx)
            results.append(r)
            if r["status"] == "OK":
                print(f"  [{idx+1:2d}/50] OK   {r['gene']:10s} {r['variant']:20s} → {r['uniprot']:8s} | {str(r['clinical']):30s} | {r['molecules']} mols | {r['time']}s")
            else:
                print(f"  [{idx+1:2d}/50] FAIL {r['gene']:10s} {r['variant']:20s} → {r.get('error', '?')[:60]}")

    # Summary
    ok = [r for r in results if r["status"] == "OK"]
    failed = [r for r in results if r["status"] != "OK"]
    avg_time = sum(r["time"] for r in ok) / len(ok) if ok else 0

    print(f"\n{'='*70}")
    print(f"PASSED: {len(ok)}/50 | FAILED: {len(failed)}/50 | Avg time: {avg_time:.1f}s")

    if failed:
        print(f"\nFailed variants:")
        for r in failed:
            print(f"  {r['gene']} {r['variant']}: {r.get('error', '?')[:80]}")

    # Assert high pass rate
    pass_rate = len(ok) / len(results)
    print(f"\nPass rate: {pass_rate:.0%}")
    assert pass_rate >= 0.80, f"Pass rate too low: {pass_rate:.0%}"
    print("\n=== STRESS TEST PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
