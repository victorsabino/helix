"""Global search endpoint."""

from fastapi import APIRouter

router = APIRouter()


@router.get("", summary="Global search across patients, genes, and drugs")
async def global_search(q: str = "") -> dict:
    """Search across patients, genes, drugs."""
    results: dict = {"patients": [], "genes": [], "drugs": []}

    if not q or len(q) < 1:
        return results

    q_lower = q.lower()

    # Search patients
    try:
        from app.patients.service import PatientService
        patients = PatientService().list_patients(search=q)
        results["patients"] = [
            {"id": p["id"], "name": p["name"], "mrn": p.get("mrn")}
            for p in patients[:5]
        ]
    except Exception:
        pass

    # Search CPIC genes/drugs from the chat engine
    try:
        from app.chat.engine_v2 import ChatEngineV2
        engine = ChatEngineV2()
        results["genes"] = [g for g in engine._genes if q_lower in g.lower()][:8]
        results["drugs"] = [d for d in engine._drugs if q_lower in d.lower()][:8]
    except Exception:
        pass

    return results
