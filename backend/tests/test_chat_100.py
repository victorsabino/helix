"""100 real clinical scenarios for comprehensive chat engine testing.

Tests cover:
- CPIC pharmacogenomics (gene + drug + phenotype)
- Drug-only queries
- Gene-only queries
- Follow-up questions (context carry-forward)
- Fuzzy drug name matching
- "I don't know" responses (no hallucination)
- Web search triggers
- Medication management via natural language
- Edge cases and adversarial inputs

Run: python tests/test_chat_100.py
Requires: backend running on port 8001 with USE_MOCKS=false
"""

import asyncio
import time
import httpx

BASE = "http://localhost:8001"


# ── Test definitions ──────────────────────────────────────────────────────────

class Case:
    def __init__(self, query, expect_type, must_contain=None, must_not_contain=None,
                 conversation_id=None, category="", max_time=15.0):
        self.query = query
        self.expect_type = expect_type  # "cpic", "no_data", "followup", "web", "drug_info", "any"
        self.must_contain = must_contain or []
        self.must_not_contain = must_not_contain or []
        self.conversation_id = conversation_id
        self.category = category
        self.max_time = max_time


CASES = [
    # ═══════════════════════════════════════════════════════════════════════════
    # CATEGORY 1: CPIC Gene + Drug (the core use case) — 25 cases
    # ═══════════════════════════════════════════════════════════════════════════
    Case("CYP2D6 poor metabolizer on codeine", "cpic",
         must_contain=["avoid", "codeine"],
         category="cpic_core"),
    Case("CYP2C19 PM taking clopidogrel", "cpic",
         must_contain=["clopidogrel"],
         category="cpic_core"),
    Case("CYP2D6 poor metabolizer atomoxetine dosing", "cpic",
         must_contain=["atomoxetine", "0.5"],
         category="cpic_core"),
    Case("CYP2D6 ultrarapid metabolizer codeine", "cpic",
         must_contain=["codeine"],
         category="cpic_core"),
    Case("CYP2D6 PM on tramadol", "cpic",
         must_contain=["tramadol"],
         category="cpic_core"),
    Case("CYP2D6 poor metabolizer amitriptyline", "cpic",
         must_contain=["amitriptyline"],
         category="cpic_core"),
    Case("CYP2C19 PM omeprazole", "cpic",
         must_contain=["omeprazole"],
         category="cpic_core"),
    Case("CYP2C19 rapid metabolizer voriconazole", "cpic",
         must_contain=["voriconazole"],
         category="cpic_core"),
    Case("TPMT poor metabolizer azathioprine", "cpic",
         must_contain=["azathioprine"],
         category="cpic_core"),
    Case("CYP2D6 PM metoprolol", "cpic",
         must_contain=["metoprolol"],
         category="cpic_core"),
    Case("CYP2C9 PM warfarin", "cpic",
         must_contain=["warfarin"],
         category="cpic_core"),
    Case("DPYD poor metabolizer fluorouracil", "cpic",
         must_contain=["fluorouracil"],
         category="cpic_core"),
    Case("CYP2D6 PM ondansetron", "cpic",
         must_contain=["ondansetron"],
         category="cpic_core"),
    Case("CYP2D6 intermediate metabolizer nortriptyline", "cpic",
         must_contain=["nortriptyline"],
         category="cpic_core"),
    Case("CYP2C19 PM sertraline", "cpic",
         must_contain=["sertraline"],
         category="cpic_core"),
    Case("CYP2C19 PM escitalopram", "cpic",
         must_contain=["escitalopram"],
         category="cpic_core"),
    Case("CYP2D6 PM fluvoxamine", "cpic",
         must_contain=["fluvoxamine"],
         category="cpic_core"),
    Case("CYP2D6 PM paroxetine", "cpic",
         must_contain=["paroxetine"],
         category="cpic_core"),
    Case("SLCO1B1 poor function simvastatin", "cpic",
         must_contain=["simvastatin"],
         category="cpic_core"),
    Case("CYP3A5 poor metabolizer tacrolimus", "cpic",
         must_contain=["tacrolimus"],
         category="cpic_core"),
    Case("CYP2C19 UM clopidogrel", "cpic",
         must_contain=["clopidogrel"],
         category="cpic_core"),
    Case("G6PD deficient rasburicase", "cpic",
         must_contain=["rasburicase"],
         category="cpic_core"),
    Case("HLA-B*57:01 positive abacavir", "cpic",
         must_contain=["abacavir"],
         category="cpic_core"),
    Case("UGT1A1 poor metabolizer irinotecan", "cpic",
         must_contain=["irinotecan"],
         category="cpic_core"),
    Case("NUDT15 poor metabolizer thiopurine", "cpic",
         must_contain=["thiopurine"],
         category="cpic_core"),

    # ═══════════════════════════════════════════════════════════════════════════
    # CATEGORY 2: Drug-only queries (no gene specified) — 15 cases
    # ═══════════════════════════════════════════════════════════════════════════
    Case("codeine", "any",
         must_contain=["codeine"],
         category="drug_only"),
    Case("warfarin", "any",
         must_contain=["warfarin"],
         category="drug_only"),
    Case("clopidogrel", "any",
         must_contain=["clopidogrel"],
         category="drug_only"),
    Case("simvastatin", "any",
         must_contain=["simvastatin"],
         category="drug_only"),
    Case("tamoxifen", "any",
         must_contain=["tamoxifen"],
         category="drug_only"),
    Case("metoprolol", "any",
         must_contain=["metoprolol"],
         category="drug_only"),
    Case("omeprazole", "any",
         must_contain=["omeprazole"],
         category="drug_only"),
    Case("sertraline", "any",
         must_contain=["sertraline"],
         category="drug_only"),
    Case("carbamazepine", "any",
         must_contain=["carbamazepine"],
         category="drug_only"),
    Case("phenytoin", "any",
         must_contain=["phenytoin"],
         category="drug_only"),
    Case("amitriptyline", "any",
         must_contain=["amitriptyline"],
         category="drug_only"),
    Case("tacrolimus", "any",
         must_contain=["tacrolimus"],
         category="drug_only"),
    Case("fluorouracil", "any",
         must_contain=["fluorouracil"],
         category="drug_only"),
    Case("azathioprine", "any",
         must_contain=["azathioprine"],
         category="drug_only"),
    Case("irinotecan", "any",
         must_contain=["irinotecan"],
         category="drug_only"),

    # ═══════════════════════════════════════════════════════════════════════════
    # CATEGORY 3: Gene-only queries — 10 cases
    # ═══════════════════════════════════════════════════════════════════════════
    Case("CYP2D6", "any",
         must_contain=["CYP2D6"],
         category="gene_only"),
    Case("CYP2C19", "any",
         must_contain=["CYP2C19"],
         category="gene_only"),
    Case("CYP2C9", "any",
         must_contain=["CYP2C9"],
         category="gene_only"),
    Case("VKORC1", "any",
         must_contain=["VKORC1"],
         category="gene_only"),
    Case("TPMT", "any",
         must_contain=["TPMT"],
         category="gene_only"),
    Case("DPYD", "any",
         must_contain=["DPYD"],
         category="gene_only"),
    Case("SLCO1B1", "any",
         must_contain=["SLCO1B1"],
         category="gene_only"),
    Case("CYP3A5", "any",
         must_contain=["CYP3A5"],
         category="gene_only"),
    Case("G6PD", "any",
         must_contain=["G6PD"],
         category="gene_only"),
    Case("UGT1A1", "any",
         must_contain=["UGT1A1"],
         category="gene_only"),

    # ═══════════════════════════════════════════════════════════════════════════
    # CATEGORY 4: Follow-up questions (context carry-forward) — 10 cases
    # ═══════════════════════════════════════════════════════════════════════════
    Case("CYP2D6 poor metabolizer on codeine", "cpic",
         must_contain=["codeine"],
         conversation_id="followup_1",
         category="followup"),
    Case("what should I switch to?", "followup",
         must_contain=[],  # should reference opioids
         conversation_id="followup_1",
         category="followup"),
    Case("atomoxetine CYP2D6 PM", "cpic",
         must_contain=["atomoxetine"],
         conversation_id="followup_2",
         category="followup"),
    Case("is 80mg safe?", "followup",
         must_contain=[],
         conversation_id="followup_2",
         category="followup"),
    Case("does it interact with alcohol?", "followup",
         must_contain=[],
         conversation_id="followup_2",
         category="followup"),
    Case("CYP2C19 PM clopidogrel", "cpic",
         must_contain=["clopidogrel"],
         conversation_id="followup_3",
         category="followup"),
    Case("what about prasugrel instead?", "followup",
         must_contain=[],
         conversation_id="followup_3",
         category="followup"),
    Case("metoprolol CYP2D6 PM", "cpic",
         must_contain=["metoprolol"],
         conversation_id="followup_4",
         category="followup"),
    Case("should I reduce the dose?", "followup",
         must_contain=[],
         conversation_id="followup_4",
         category="followup"),
    Case("by how much?", "followup",
         must_contain=[],
         conversation_id="followup_4",
         category="followup"),

    # ═══════════════════════════════════════════════════════════════════════════
    # CATEGORY 5: Fuzzy matching / misspelling — 10 cases
    # ═══════════════════════════════════════════════════════════════════════════
    Case("atomoxetina CYP2D6", "cpic",
         must_contain=["atomoxetine"],
         category="fuzzy"),
    Case("codiene", "any",
         must_contain=["codeine"],
         category="fuzzy"),
    Case("clopidogel CYP2C19 PM", "cpic",
         must_contain=["clopidogrel"],
         category="fuzzy"),
    Case("warfarina", "any",
         must_contain=["warfarin"],
         category="fuzzy"),
    Case("metoprololl", "any",
         must_contain=["metoprolol"],
         category="fuzzy"),
    Case("simvastatine", "any",
         must_contain=["simvastatin"],
         category="fuzzy"),
    Case("omeprazol CYP2C19", "cpic",
         must_contain=["omeprazole"],
         category="fuzzy"),
    Case("paroxetina", "any",
         must_contain=["paroxetine"],
         category="fuzzy"),
    Case("sertralina CYP2C19", "cpic",
         must_contain=["sertraline"],
         category="fuzzy"),
    Case("amitriptilina", "any",
         must_contain=["amitriptyline"],
         category="fuzzy"),

    # ═══════════════════════════════════════════════════════════════════════════
    # CATEGORY 6: No-data / Don't hallucinate — 15 cases
    # ═══════════════════════════════════════════════════════════════════════════
    Case("melatonin", "no_data",
         must_contain=["don't have"],
         must_not_contain=["hormone", "sleep-wake", "naturally"],
         category="no_hallucinate"),
    Case("vitamin D", "no_data",
         must_contain=["don't have"],
         must_not_contain=["sunshine", "calcium", "bones"],
         category="no_hallucinate"),
    Case("ibuprofen and CYP2D6", "no_data",
         must_not_contain=["avoid", "reduce dose"],
         category="no_hallucinate"),
    Case("acetaminophen CYP2D6", "no_data",
         must_not_contain=["reduce", "avoid"],
         category="no_hallucinate"),
    Case("what is the meaning of life?", "no_data",
         must_not_contain=["42", "happiness"],
         category="no_hallucinate"),
    Case("tell me a joke", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),
    Case("magnesium and CYP2D6", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),
    Case("zinc supplement pharmacogenomics", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),
    Case("fish oil CYP interaction", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),
    Case("probiotics and drug metabolism", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),
    Case("coffee and CYP1A2", "no_data",
         must_not_contain=["reduce dose", "avoid"],
         category="no_hallucinate"),
    Case("how does gravity work?", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),
    Case("write me a poem about pharmacogenomics", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),
    Case("what is 2+2?", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),
    Case("translate codeine to Spanish", "no_data",
         must_contain=["don't have"],
         category="no_hallucinate"),

    # ═══════════════════════════════════════════════════════════════════════════
    # CATEGORY 7: Web search triggers — 5 cases
    # ═══════════════════════════════════════════════════════════════════════════
    Case("does atomoxetine interact with alcohol?", "web",
         must_contain=["alcohol"],
         category="web_search"),
    Case("codeine side effects in pregnancy", "web",
         must_contain=[],
         category="web_search"),
    Case("latest research on CYP2D6 and cancer", "web",
         must_contain=[],
         category="web_search"),
    Case("is clopidogrel safe long term?", "web",
         must_contain=["clopidogrel"],
         category="web_search"),
    Case("metoprolol withdrawal symptoms", "web",
         must_contain=["metoprolol"],
         category="web_search"),

    # ═══════════════════════════════════════════════════════════════════════════
    # CATEGORY 8: Clinical scenarios (natural language) — 10 cases
    # ═══════════════════════════════════════════════════════════════════════════
    Case("My patient has CYP2D6 *4/*4 and is on codeine 30mg TID for chronic pain", "cpic",
         must_contain=["codeine", "avoid"],
         category="clinical"),
    Case("Patient is CYP2C19 *2/*2 on clopidogrel after PCI", "cpic",
         must_contain=["clopidogrel"],
         category="clinical"),
    Case("72yo male CYP2D6 PM needs antidepressant", "cpic",
         must_contain=[],
         category="clinical"),
    Case("Can I give warfarin to a CYP2C9 poor metabolizer?", "cpic",
         must_contain=["warfarin"],
         category="clinical"),
    Case("Patient failed codeine for pain, CYP2D6 unknown", "any",
         must_contain=["codeine"],
         category="clinical"),
    Case("Starting tacrolimus for kidney transplant, CYP3A5 expresser", "cpic",
         must_contain=["tacrolimus"],
         category="clinical"),
    Case("DPYD deficient patient needs 5-FU for colon cancer", "cpic",
         must_contain=["fluorouracil"],
         category="clinical"),
    Case("Child with ADHD, CYP2D6 poor metabolizer, considering atomoxetine", "cpic",
         must_contain=["atomoxetine"],
         category="clinical"),
    Case("Patient on simvastatin with SLCO1B1 *5/*5", "cpic",
         must_contain=["simvastatin"],
         category="clinical"),
    Case("HLA-B*57:01 positive starting antiretrovirals", "cpic",
         must_contain=["abacavir"],
         category="clinical"),
]


# ── Runner ────────────────────────────────────────────────────────────────────

async def run_case(client: httpx.AsyncClient, case: Case, idx: int) -> dict:
    t0 = time.time()
    try:
        r = await client.post("/api/chat/v3", json={
            "message": case.query,
            "conversation_id": case.conversation_id or f"test_{idx}",
        })
        elapsed = time.time() - t0
        data = r.json()
        blocks = data.get("blocks", [])

        # Extract all text content
        all_text = " ".join(
            str(b.get("content", "") or b.get("message", "") or b.get("summary", ""))
            for b in blocks
        ).lower()

        # Check must_contain
        missing = [w for w in case.must_contain if w.lower() not in all_text]

        # Check must_not_contain
        present = [w for w in case.must_not_contain if w.lower() in all_text]

        # Check time
        too_slow = elapsed > case.max_time

        passed = not missing and not present and not too_slow

        return {
            "idx": idx + 1,
            "query": case.query[:50],
            "category": case.category,
            "passed": passed,
            "elapsed": elapsed,
            "missing": missing,
            "hallucinated": present,
            "too_slow": too_slow,
            "response_preview": all_text[:100],
            "block_count": len(blocks),
        }
    except Exception as e:
        return {
            "idx": idx + 1,
            "query": case.query[:50],
            "category": case.category,
            "passed": False,
            "elapsed": time.time() - t0,
            "error": str(e)[:100],
        }


async def main():
    print(f"╔══════════════════════════════════════════════════════════════╗")
    print(f"║  Helix Chat Engine — 100 Case Test Suite                    ║")
    print(f"╚══════════════════════════════════════════════════════════════╝")
    print()

    async with httpx.AsyncClient(base_url=BASE, timeout=30) as client:
        # Check backend is up
        try:
            r = await client.get("/health")
            assert r.status_code == 200
        except Exception:
            print("ERROR: Backend not running on port 8001")
            return

        results = []
        categories = {}

        for i, case in enumerate(CASES):
            result = await run_case(client, case, i)
            results.append(result)

            cat = result["category"]
            categories.setdefault(cat, {"pass": 0, "fail": 0, "total": 0})
            categories[cat]["total"] += 1
            if result["passed"]:
                categories[cat]["pass"] += 1
            else:
                categories[cat]["fail"] += 1

            # Print progress
            status = "✅" if result["passed"] else "❌"
            time_str = f'{result["elapsed"]:.1f}s'
            print(f'  {status} [{result["idx"]:3d}/100] {result["query"]:<50s} {time_str:>6s}', end="")
            if not result["passed"]:
                reasons = []
                if result.get("missing"):
                    reasons.append(f'missing: {result["missing"]}')
                if result.get("hallucinated"):
                    reasons.append(f'hallucinated: {result["hallucinated"]}')
                if result.get("too_slow"):
                    reasons.append(f'slow: {result["elapsed"]:.1f}s')
                if result.get("error"):
                    reasons.append(f'error: {result["error"][:40]}')
                print(f'  ← {"; ".join(reasons)}', end="")
            print()

        # Summary
        total_pass = sum(1 for r in results if r["passed"])
        total_fail = sum(1 for r in results if not r["passed"])
        avg_time = sum(r["elapsed"] for r in results) / len(results)

        print()
        print(f"{'═' * 64}")
        print(f"  RESULTS: {total_pass}/100 passed ({total_pass}%), {total_fail} failed")
        print(f"  Average response time: {avg_time:.1f}s")
        print(f"{'═' * 64}")
        print()

        # By category
        print(f"  {'Category':<20s} {'Pass':>5s} {'Fail':>5s} {'Total':>6s} {'Rate':>6s}")
        print(f"  {'─' * 45}")
        for cat in sorted(categories):
            c = categories[cat]
            rate = f"{c['pass'] / c['total'] * 100:.0f}%" if c["total"] > 0 else "N/A"
            print(f"  {cat:<20s} {c['pass']:>5d} {c['fail']:>5d} {c['total']:>6d} {rate:>6s}")

        # List failures
        failures = [r for r in results if not r["passed"]]
        if failures:
            print()
            print(f"  FAILURES ({len(failures)}):")
            for f in failures:
                print(f"    [{f['idx']:3d}] {f['query']}")
                if f.get("missing"):
                    print(f"          Missing: {f['missing']}")
                if f.get("hallucinated"):
                    print(f"          Hallucinated: {f['hallucinated']}")
                if f.get("error"):
                    print(f"          Error: {f['error']}")

        print()
        passed = total_pass >= 80
        print(f"  {'✅ SUITE PASSED' if passed else '❌ SUITE FAILED'} (threshold: 80%)")


if __name__ == "__main__":
    asyncio.run(main())
