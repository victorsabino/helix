from fastapi import APIRouter, Query
import httpx

router = APIRouter()

CTGOV_API = "https://clinicaltrials.gov/api/v2/studies"


@router.get("/search")
async def search_trials(q: str = Query(..., min_length=2), limit: int = 10):
    """Search ClinicalTrials.gov for studies matching query."""
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(CTGOV_API, params={
            "query.term": q,
            "filter.overallStatus": "RECRUITING,NOT_YET_RECRUITING,ACTIVE_NOT_RECRUITING",
            "pageSize": limit,
            "format": "json",
        })
        data = r.json()

        studies = []
        for study in data.get("studies", []):
            proto = study.get("protocolSection", {})
            ident = proto.get("identificationModule", {})
            status_mod = proto.get("statusModule", {})
            desc = proto.get("descriptionModule", {})

            studies.append({
                "nct_id": ident.get("nctId", ""),
                "title": ident.get("briefTitle", ""),
                "status": status_mod.get("overallStatus", ""),
                "phase": ", ".join(proto.get("designModule", {}).get("phases", [])),
                "summary": (desc.get("briefSummary", "") or "")[:300],
                "url": f"https://clinicaltrials.gov/study/{ident.get('nctId', '')}",
                "start_date": status_mod.get("startDateStruct", {}).get("date", ""),
            })

        return {"studies": studies, "total": data.get("totalCount", 0), "query": q}
