"""End-to-end test: start pipeline, wait for completion, verify results."""
import asyncio

import httpx

BASE = "http://localhost:8001"


async def wait_for_pipeline(client: httpx.AsyncClient, job_id: str, max_wait: int = 30) -> dict:
    for _ in range(max_wait):
        resp = await client.get(f"/api/pipeline/{job_id}")
        job = resp.json()
        if job["status"] in ("completed", "failed"):
            return job
        await asyncio.sleep(1)
    raise TimeoutError(f"Pipeline {job_id} did not complete in {max_wait}s")


async def run_pipeline(client: httpx.AsyncClient, gene: str, variant: str) -> str:
    resp = await client.post("/api/pipeline/start", json={"gene": gene, "variant": variant})
    assert resp.status_code == 200, f"Start failed: {resp.text}"
    return resp.json()["job_id"]


async def test_col5a1():
    """Test COL5A1 pathogenic variant — real ClinVar + AlphaFold."""
    print("\n--- Test: COL5A1 p.Gly874Glu (Pathogenic, classic EDS) ---")
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as client:
        job_id = await run_pipeline(client, "COL5A1", "p.Gly874Glu")
        job = await wait_for_pipeline(client, job_id)
        assert job["status"] == "completed", f"Failed: {job.get('error')}"
        print("[PASS] Pipeline completed")

        variant = (await client.get(f"/api/variants/{job_id}")).json()
        assert variant["uniprot_id"] == "P20908"
        assert variant["pathogenicity_score"] == 0.99
        assert variant["clinical_significance"] == "Pathogenic"
        print(f"[PASS] Variant: {variant['clinical_significance']} (UniProt: {variant['uniprot_id']})")

        protein = (await client.get(f"/api/proteins/{job_id}")).json()
        assert protein["uniprot_id"] == "P20908"
        print(f"[PASS] Protein: {protein['source']}")

        pdb = (await client.get(f"/api/proteins/{job_id}/pdb")).text
        assert "ALPHAFOLD" in pdb.upper() or "ATOM" in pdb
        assert len(pdb) > 10000  # Real structure
        print(f"[PASS] PDB: {len(pdb)} chars (real AlphaFold structure)")

        mols = (await client.get(f"/api/molecules/{job_id}")).json()
        assert mols["total"] == 15
        for i, mol in enumerate(mols["molecules"]):
            assert mol["rank"] == i + 1
            assert mol["binding_affinity"] < 0
            assert 0 < mol["qed_score"] <= 1
        top = mols["molecules"][0]
        print(f"[PASS] Molecules: {mols['total']} ranked (top: {top['name']} at {top['binding_affinity']} kcal/mol)")


async def test_brca1():
    """Test BRCA1 pathogenic variant — different gene to verify generalization."""
    print("\n--- Test: BRCA1 p.Arg1699Trp (Pathogenic, breast cancer) ---")
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as client:
        job_id = await run_pipeline(client, "BRCA1", "p.Arg1699Trp")
        job = await wait_for_pipeline(client, job_id)
        assert job["status"] == "completed", f"Failed: {job.get('error')}"
        print("[PASS] Pipeline completed")

        variant = (await client.get(f"/api/variants/{job_id}")).json()
        assert variant["uniprot_id"] == "P38398"
        assert variant["clinical_significance"] == "Pathogenic"
        print(f"[PASS] Variant: {variant['clinical_significance']} (UniProt: {variant['uniprot_id']})")

        mols = (await client.get(f"/api/molecules/{job_id}")).json()
        assert mols["total"] == 15
        print(f"[PASS] Molecules: {mols['total']} ranked")


async def test_cftr():
    """Test CFTR — cystic fibrosis, very well-known variant."""
    print("\n--- Test: CFTR p.Phe508del (most common CF variant) ---")
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as client:
        job_id = await run_pipeline(client, "CFTR", "p.Phe508del")
        job = await wait_for_pipeline(client, job_id)
        assert job["status"] == "completed", f"Failed: {job.get('error')}"
        print("[PASS] Pipeline completed")

        variant = (await client.get(f"/api/variants/{job_id}")).json()
        assert variant["uniprot_id"]  # Should resolve
        print(f"[PASS] Variant: {variant['clinical_significance']} (UniProt: {variant['uniprot_id']})")


async def test_404():
    """Test error handling."""
    print("\n--- Test: Error handling ---")
    async with httpx.AsyncClient(base_url=BASE, timeout=10) as client:
        resp = await client.get("/api/pipeline/nonexistent-id")
        assert resp.status_code == 404
        print("[PASS] 404 for nonexistent job")

        resp = await client.get("/api/molecules/nonexistent-id")
        assert resp.status_code == 404
        print("[PASS] 404 for nonexistent molecules")

        resp = await client.get("/health")
        assert resp.status_code == 200
        print("[PASS] Health check")


async def main():
    print("=== Helix E2E Test Suite ===")
    await test_404()
    await test_col5a1()
    await test_brca1()
    await test_cftr()
    print("\n=== ALL TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
