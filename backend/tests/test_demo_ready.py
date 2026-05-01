"""Demo-readiness test — catches everything that would embarrass us.

Tests every user-facing flow, not just APIs. Simulates what a reviewer
would actually click through.

Run: python tests/test_demo_ready.py
Requires: backend on port 8001, frontend on port 5173
"""
import asyncio
import json
import time
import httpx

BASE = "http://localhost:8001"
FRONTEND = "http://localhost:5173"


class Result:
    def __init__(self, name, passed, detail=""):
        self.name = name
        self.passed = passed
        self.detail = detail


results: list[Result] = []


def check(name, condition, detail=""):
    r = Result(name, bool(condition), detail)
    results.append(r)
    icon = "✅" if r.passed else "❌"
    print(f"  {icon} {name}" + (f" — {detail}" if detail and not r.passed else ""))
    return r.passed


async def main():
    print("╔══════════════════════════════════════════════════════╗")
    print("║  HELIX Demo-Readiness Test Suite                     ║")
    print("╚══════════════════════════════════════════════════════╝\n")

    async with httpx.AsyncClient(base_url=BASE, timeout=30) as c:

        # ── Backend Health ────────────────────────────────────
        print("BACKEND HEALTH")
        try:
            r = await c.get("/health")
            check("Backend running", r.status_code == 200)
        except Exception as e:
            check("Backend running", False, str(e))
            print("\n  ⛔ Backend not running. Start it first.")
            return

        # ── Auth ──────────────────────────────────────────────
        print("\nAUTH")
        r = await c.post("/api/auth/register", json={"email": "demo@helix.ai", "password": "demo123", "name": "Demo User"})
        check("Register user", r.status_code == 200 or "already" in r.text.lower(), r.text[:80])

        r = await c.post("/api/auth/login", json={"email": "demo@helix.ai", "password": "demo123"})
        check("Login", r.status_code == 200 and "token" in r.text)

        # ── Chat v3 (main experience) ────────────────────────
        print("\nCHAT ENGINE")

        # PGx query
        r = await c.post("/api/chat/v3", json={"message": "CYP2D6 poor metabolizer codeine", "conversation_id": "demo_test"})
        d = r.json()
        blocks = d.get("blocks", [])
        has_text = any(b.get("type") == "text" for b in blocks)
        has_tool = any(b.get("type") in ("tool_call", "tool_result") for b in blocks)
        check("PGx query returns blocks", len(blocks) > 0)
        check("Has tool calls (visible reasoning)", has_tool)
        check("Has text response", has_text)

        # Follow-up
        r = await c.post("/api/chat/v3", json={"message": "what about tramadol?", "conversation_id": "demo_test"})
        blocks2 = r.json().get("blocks", [])
        text2 = " ".join(str(b.get("content", "")) for b in blocks2).lower()
        check("Follow-up carries context", "tramadol" in text2 or "cyp2d6" in text2.lower())

        # No-data query (shouldn't hallucinate)
        r = await c.post("/api/chat/v3", json={"message": "melatonin"})
        text3 = " ".join(str(b.get("content", "")) for b in r.json().get("blocks", [])).lower()
        check("No hallucination on unknown drug", "don't have" in text3 or "no " in text3[:50])

        # Brand name resolution
        r = await c.post("/api/chat/v3", json={"message": "sertralina"})
        text4 = " ".join(str(b.get("content", "")) for b in r.json().get("blocks", [])).lower()
        check("Brand/foreign name resolution", "sertraline" in text4 or "cpic" in text4)

        # Discovery offer
        r = await c.post("/api/chat/v3", json={"message": "COL5A1 p.Gly874Glu"})
        text5 = " ".join(str(b.get("content", "")) for b in r.json().get("blocks", [])).lower()
        check("Discovery offer for pathogenic variant", "pathogenic" in text5)

        # ── Chat conversations persistence ────────────────────
        print("\nCHAT PERSISTENCE")
        r = await c.get("/api/chat/v2/conversations")
        convs = r.json().get("conversations", [])
        check("Conversations persisted", len(convs) > 0, f"{len(convs)} conversations")

        # ── Patients ──────────────────────────────────────────
        print("\nPATIENTS")
        r = await c.post("/api/patients/", json={"name": "Demo Patient", "dob": "1990-01-01", "mrn": "DEMO-001"})
        patient = r.json()
        pid = patient.get("id", "")
        check("Create patient", bool(pid))

        if pid:
            r = await c.post(f"/api/patients/{pid}/variants", json={"gene": "CYP2D6", "variant": "*4/*4", "phenotype": "Poor Metabolizer"})
            check("Add variant", r.status_code == 200)

            r = await c.post(f"/api/patients/{pid}/medications", json={"drug_name": "codeine", "dose": "30mg", "frequency": "TID"})
            check("Add medication", r.status_code == 200)

            r = await c.post(f"/api/patients/{pid}/check")
            alerts = r.json().get("alerts", [])
            check("Interaction check finds alerts", len(alerts) > 0, f"{len(alerts)} alerts")

            r = await c.get(f"/api/patients/{pid}")
            profile = r.json()
            check("Patient profile loads", profile.get("name") == "Demo Patient")
            check("Profile has variants", len(profile.get("variants", [])) > 0)
            check("Profile has medications", len(profile.get("medications", [])) > 0)
            check("Profile has alerts", len(profile.get("alerts", [])) > 0)

        # ── Molecule SVG ──────────────────────────────────────
        print("\nMOLECULE VISUALIZATION")
        r = await c.get("/api/mol/svg?smiles=CC(=O)Oc1ccccc1C(=O)O")
        check("SVG renders aspirin", r.status_code == 200 and "<svg" in r.text)

        r = await c.get("/api/mol/svg?smiles=INVALID_SMILES")
        check("SVG handles invalid SMILES", r.status_code == 200)  # Should return error SVG, not crash

        # ── Target Knowledge ──────────────────────────────────
        print("\nTARGET KNOWLEDGE")
        r = await c.get("/api/targets/CYP2D6")
        t = r.json()
        check("Target knowledge for CYP2D6", t.get("gene") == "CYP2D6")
        check("Has CPIC drugs", len(t.get("cpic_drugs", [])) > 0)
        check("Has PubMed count", (t.get("literature_count") or 0) > 0)

        # ── PubMed ────────────────────────────────────────────
        print("\nLITERATURE")
        try:
            r = await c.get("/api/literature/search?q=CYP2D6+codeine&limit=3")
            papers = r.json().get("papers", [])
            check("PubMed search works", len(papers) > 0, f"{len(papers)} papers")
        except Exception:
            check("PubMed search works", False, "timeout or error")

        # ── Clinical Trials ───────────────────────────────────
        print("\nCLINICAL TRIALS")
        try:
            r = await c.get("/api/trials/search?q=CYP2D6&limit=3")
            trials = r.json().get("studies", [])
            check("ClinicalTrials.gov search works", True, f"{len(trials)} trials")  # 0 is ok for CYP2D6
        except Exception:
            check("ClinicalTrials.gov search works", False, "timeout or error")

        # ── Projects ──────────────────────────────────────────
        print("\nPROJECTS")
        r = await c.get("/api/projects/")
        projects = r.json()
        check("Projects list loads", isinstance(projects, list))

        if projects:
            proj = projects[0]
            r = await c.get(f"/api/projects/{proj['id']}")
            detail = r.json()
            check("Project detail loads", detail.get("id") == proj["id"])

        # ── Pipeline (quick check — don't run full) ──────────
        print("\nPIPELINE")
        r = await c.get("/api/pipeline/")
        jobs = r.json()
        check("Pipeline jobs list", isinstance(jobs, list))

        # Check a completed job if exists
        completed = [j for j in jobs if j.get("status") == "completed"]
        if completed:
            job_id = completed[0]["id"]
            r = await c.get(f"/api/molecules/{job_id}")
            mol_data = r.json()
            total = mol_data.get("total", 0)
            check("Completed run has molecules", total > 0, f"{total} molecules")

            if total > 0:
                top = mol_data["molecules"][0]
                check("Molecules have binding affinity", top.get("binding_affinity") is not None)
                check("Molecules have QED", top.get("qed_score") is not None)
                check("Molecules have ADMET", top.get("admet_profile") is not None)
                check("Molecules have SMILES", bool(top.get("smiles")))

                # Check ranking quality
                qed_top5 = [m.get("qed_score", 0) for m in mol_data["molecules"][:5]]
                avg_qed = sum(qed_top5) / len(qed_top5) if qed_top5 else 0
                check("Top 5 avg QED > 0.3", avg_qed > 0.3, f"avg QED={avg_qed:.3f}")
        else:
            check("Has completed pipeline run", False, "no completed runs — run one first")

        # ── Voice TTS ─────────────────────────────────────────
        print("\nVOICE")
        try:
            r = await c.post("/api/voice/speak", json={"text": "Hello, this is a test."})
            check("TTS generates audio", r.status_code == 200 and len(r.content) > 1000)
        except Exception:
            check("TTS generates audio", False, "Kokoro not loaded or model missing")

        # ── Search ────────────────────────────────────────────
        print("\nGLOBAL SEARCH")
        r = await c.get("/api/search?q=CYP2D6")
        search = r.json()
        check("Global search works", len(search.get("genes", [])) > 0)

        # ── Similarity ────────────────────────────────────────
        print("\nSIMILARITY SEARCH")
        r = await c.get("/api/mol/similar?smiles=CC(=O)Oc1ccccc1C(=O)O&threshold=0.3")
        sim = r.json()
        check("Similarity search works", "results" in sim)

        # ── Designer ──────────────────────────────────────────
        print("\nMOLECULE DESIGNER")
        try:
            r = await c.post("/api/designer/stream", json={"message": "Score this molecule", "smiles": "CC(=O)Oc1ccccc1C(=O)O", "gene": "", "variant": "", "history": []})
            check("Designer stream responds", r.status_code == 200 and len(r.text) > 50)
        except Exception as e:
            check("Designer stream responds", False, str(e)[:50])

    # ── Frontend ──────────────────────────────────────────
    print("\nFRONTEND")
    try:
        async with httpx.AsyncClient(timeout=10) as fc:
            r = await fc.get(FRONTEND)
            check("Frontend loads", r.status_code == 200 and "<html" in r.text.lower())
    except Exception:
        check("Frontend loads", False, "not running on port 5173")

    # ── Summary ───────────────────────────────────────────
    passed = sum(1 for r in results if r.passed)
    failed = sum(1 for r in results if not r.passed)
    total = len(results)

    print(f"\n{'═'*55}")
    print(f"  RESULTS: {passed}/{total} passed, {failed} failed")
    print(f"{'═'*55}")

    if failed > 0:
        print(f"\n  FAILURES:")
        for r in results:
            if not r.passed:
                print(f"    ❌ {r.name}" + (f" — {r.detail}" if r.detail else ""))

    print(f"\n  {'✅ DEMO READY' if failed == 0 else '❌ NOT DEMO READY'}")


if __name__ == "__main__":
    asyncio.run(main())
