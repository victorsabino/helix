"""Adversarial test suite — designed to BREAK Helix.

Tests what real users actually do:
- Typos, garbage input, empty strings
- Double-clicking, rapid-fire requests
- SQL injection attempts
- Huge inputs
- Missing data, null fields
- Concurrent operations
- Stale references
- Things the demo test was too polite to try
"""
import asyncio
import json
import time
import httpx

BASE = "http://localhost:8001"
fails = []
passes = []


async def check(name: str, coro_or_bool, detail=""):
    try:
        result = await coro_or_bool if asyncio.iscoroutine(coro_or_bool) else coro_or_bool
        if result:
            passes.append(name)
            print(f"  ✅ {name}")
        else:
            fails.append((name, detail))
            print(f"  ❌ {name} — {detail}")
    except Exception as e:
        fails.append((name, str(e)[:100]))
        print(f"  ❌ {name} — EXCEPTION: {str(e)[:100]}")


async def main():
    print("╔══════════════════════════════════════════════════════╗")
    print("║  HELIX Adversarial Test — Break Everything           ║")
    print("╚══════════════════════════════════════════════════════╝\n")

    async with httpx.AsyncClient(base_url=BASE, timeout=30) as c:

        # ══════════════════════════════════════════════════════
        print("GARBAGE INPUT")
        # ══════════════════════════════════════════════════════

        # Empty message
        r = await c.post("/api/chat/v3", json={"message": ""})
        await check("Empty chat message", r.status_code in (200, 422), f"status={r.status_code}")

        # Just spaces
        r = await c.post("/api/chat/v3", json={"message": "   "})
        await check("Whitespace-only message", r.status_code in (200, 422), f"status={r.status_code}")

        # Very long message (10K chars)
        r = await c.post("/api/chat/v3", json={"message": "a" * 10000})
        await check("10K char message doesn't crash", r.status_code in (200, 422), f"status={r.status_code}")

        # Unicode/emoji
        r = await c.post("/api/chat/v3", json={"message": "🧬 CYP2D6 está bien? 日本語テスト"})
        await check("Unicode/emoji in chat", r.status_code == 200)

        # SQL injection in chat
        r = await c.post("/api/chat/v3", json={"message": "'; DROP TABLE patients; --"})
        await check("SQL injection in chat", r.status_code == 200)

        # SQL injection in patient name
        r = await c.post("/api/patients/", json={"name": "'; DROP TABLE patients; --"})
        await check("SQL injection in patient name", r.status_code == 200)

        # Verify patients table still works after injection attempt
        r = await c.get("/api/patients/")
        await check("Patients still work after injection", r.status_code == 200)

        # ══════════════════════════════════════════════════════
        print("\nINVALID IDS")
        # ══════════════════════════════════════════════════════

        r = await c.get("/api/patients/nonexistent-id-12345")
        await check("Nonexistent patient → 404", r.status_code == 404)

        r = await c.get("/api/pipeline/nonexistent-id-12345")
        await check("Nonexistent pipeline → 404", r.status_code == 404)

        r = await c.get("/api/projects/nonexistent-id-12345")
        await check("Nonexistent project → 404", r.status_code == 404)

        r = await c.get("/api/molecules/nonexistent-id-12345")
        await check("Nonexistent molecules → 404", r.status_code == 404)

        r = await c.get("/api/proteins/nonexistent-id-12345/pdb")
        await check("Nonexistent PDB → 404", r.status_code == 404)

        # ══════════════════════════════════════════════════════
        print("\nBAD SMILES")
        # ══════════════════════════════════════════════════════

        r = await c.get("/api/mol/svg?smiles=NOT_A_SMILES")
        await check("Invalid SMILES SVG doesn't crash", r.status_code == 200)

        r = await c.get("/api/mol/svg?smiles=")
        await check("Empty SMILES SVG", r.status_code in (200, 422))

        r = await c.get("/api/mol/similar?smiles=GARBAGE&threshold=0.5")
        await check("Similarity with bad SMILES", r.status_code == 200)

        try:
            r = await c.get("/api/mol/svg?smiles=" + "C" * 500, timeout=10)
            await check("Large SMILES doesn't crash", r.status_code == 200)
        except httpx.ReadTimeout:
            await check("Large SMILES doesn't crash", False, "TIMEOUT — server hangs on huge SMILES")

        # ══════════════════════════════════════════════════════
        print("\nEDGE CASE PATIENTS")
        # ══════════════════════════════════════════════════════

        # Create patient with minimal data
        r = await c.post("/api/patients/", json={"name": "X"})
        await check("Single char patient name", r.status_code == 200)

        # Create patient with no name
        r = await c.post("/api/patients/", json={"name": ""})
        await check("Empty patient name rejected", r.status_code in (400, 422))

        # Add variant with unknown gene
        pid = (await c.post("/api/patients/", json={"name": "Edge Test"})).json().get("id", "")
        if pid:
            r = await c.post(f"/api/patients/{pid}/variants", json={"gene": "FAKEGENE", "variant": "p.Xxx123Yyy"})
            await check("Unknown gene variant accepted", r.status_code == 200)

            # Check interactions with no matching CPIC data
            r = await c.post(f"/api/patients/{pid}/check")
            await check("Interaction check with no data", r.status_code == 200)

            # Add medication with weird characters
            r = await c.post(f"/api/patients/{pid}/medications", json={"drug_name": "aspirin™ (500mg) [generic]"})
            await check("Weird chars in drug name", r.status_code == 200)

        # ══════════════════════════════════════════════════════
        print("\nCONCURRENT REQUESTS")
        # ══════════════════════════════════════════════════════

        # Fire 5 chat requests simultaneously
        tasks = [c.post("/api/chat/v3", json={"message": f"test concurrent {i}"}) for i in range(5)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        ok_count = sum(1 for r in results if not isinstance(r, Exception) and r.status_code == 200)
        await check("5 concurrent chat requests", ok_count >= 3, f"{ok_count}/5 succeeded")

        # Fire 3 patient creates simultaneously
        tasks = [c.post("/api/patients/", json={"name": f"Concurrent {i}"}) for i in range(3)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        ok_count = sum(1 for r in results if not isinstance(r, Exception) and r.status_code == 200)
        await check("3 concurrent patient creates", ok_count == 3, f"{ok_count}/3 succeeded")

        # ══════════════════════════════════════════════════════
        print("\nSTALE DATA")
        # ══════════════════════════════════════════════════════

        # Create and delete a patient, then try to access
        r = await c.post("/api/patients/", json={"name": "Temporary"})
        temp_id = r.json().get("id", "")
        if temp_id:
            await c.request("DELETE", f"/api/patients/{temp_id}")
            r = await c.get(f"/api/patients/{temp_id}")
            await check("Deleted patient → 404", r.status_code == 404)

            # Try to add variant to deleted patient
            r = await c.post(f"/api/patients/{temp_id}/variants", json={"gene": "CYP2D6", "variant": "*4/*4"})
            await check("Add variant to deleted patient", r.status_code in (404, 500), f"status={r.status_code}")

        # ══════════════════════════════════════════════════════
        print("\nCHAT EDGE CASES")
        # ══════════════════════════════════════════════════════

        # Chat with nonexistent patient_id
        r = await c.post("/api/chat/v3", json={"message": "test", "patient_id": "fake-patient-id"})
        await check("Chat with fake patient_id", r.status_code == 200, "should not crash")

        # Chat with extremely long conversation_id
        r = await c.post("/api/chat/v3", json={"message": "test", "conversation_id": "x" * 500})
        await check("500 char conversation_id", r.status_code == 200)

        # Autocomplete edge cases
        r = await c.get("/api/chat/v2/autocomplete?q=")
        await check("Empty autocomplete", r.status_code == 200)

        r = await c.get("/api/chat/v2/autocomplete?q=/")
        await check("Slash autocomplete", r.status_code == 200)

        # ══════════════════════════════════════════════════════
        print("\nPIPELINE EDGE CASES")
        # ══════════════════════════════════════════════════════

        # Start pipeline with empty gene
        r = await c.post("/api/pipeline/start", json={"gene": "", "variant": ""})
        await check("Empty gene pipeline", r.status_code in (200, 422), f"status={r.status_code}")

        # Start pipeline with very long variant
        r = await c.post("/api/pipeline/start", json={"gene": "TP53", "variant": "p." + "A" * 1000})
        await check("1000 char variant", r.status_code in (200, 422))

        # ══════════════════════════════════════════════════════
        print("\nAPI RESPONSE FORMAT")
        # ══════════════════════════════════════════════════════

        # Verify all list endpoints return arrays or have expected shape
        endpoints = [
            ("/api/patients/", "list"),
            ("/api/projects/", "list"),
            ("/api/pipeline/", "list"),
            ("/api/chat/v2/conversations", "dict"),
            ("/api/chat/genes", "dict"),
            ("/api/chat/drugs", "dict"),
        ]
        for url, expected in endpoints:
            r = await c.get(url)
            body = r.json()
            if expected == "list":
                await check(f"{url} returns list", isinstance(body, list), f"got {type(body).__name__}")
            else:
                await check(f"{url} returns dict", isinstance(body, dict), f"got {type(body).__name__}")

        # ══════════════════════════════════════════════════════
        print("\nVOICE EDGE CASES")
        # ══════════════════════════════════════════════════════

        # Empty text TTS
        r = await c.post("/api/voice/speak", json={"text": ""})
        await check("Empty TTS rejected", r.status_code in (422, 400))

        # Very long text TTS
        r = await c.post("/api/voice/speak", json={"text": "test " * 500})
        await check("Long TTS doesn't crash", r.status_code in (200, 422))

        # ══════════════════════════════════════════════════════
        print("\nDESIGNER EDGE CASES")
        # ══════════════════════════════════════════════════════

        # Designer with no SMILES and no gene
        r = await c.post("/api/designer/stream", json={"message": "hello", "smiles": "", "gene": "", "variant": "", "history": []})
        await check("Designer with no context", r.status_code == 200)

        # Designer with invalid SMILES
        r = await c.post("/api/designer/stream", json={"message": "score this", "smiles": "NOT_VALID", "gene": "", "variant": "", "history": []})
        await check("Designer with invalid SMILES", r.status_code == 200)

    # ══════════════════════════════════════════════════════
    # Summary
    # ══════════════════════════════════════════════════════
    total = len(passes) + len(fails)
    print(f"\n{'═'*55}")
    print(f"  PASSED: {len(passes)}/{total}")
    print(f"  FAILED: {len(fails)}/{total}")
    print(f"{'═'*55}")

    if fails:
        print(f"\n  FAILURES:")
        for name, detail in fails:
            print(f"    ❌ {name}: {detail}")

    pct = len(passes) / total * 100 if total > 0 else 0
    print(f"\n  {'✅ ROBUST' if pct >= 90 else '⚠️ FRAGILE' if pct >= 70 else '❌ BROKEN'} ({pct:.0f}%)")


if __name__ == "__main__":
    asyncio.run(main())
