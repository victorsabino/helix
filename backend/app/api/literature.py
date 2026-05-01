from fastapi import APIRouter, Query
import httpx

router = APIRouter()

PUBMED_SEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_FETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"


@router.get("/search")
async def search_literature(q: str = Query(..., min_length=2), limit: int = 10):
    """Search PubMed for papers matching query. Returns titles, authors, dates, PMIDs."""
    async with httpx.AsyncClient(timeout=10) as client:
        # Search
        r = await client.get(PUBMED_SEARCH, params={
            "db": "pubmed", "term": q, "retmode": "json", "retmax": limit, "sort": "relevance"
        })
        search_json = r.json()
        ids = search_json.get("esearchresult", {}).get("idlist", [])
        if not ids:
            return {"papers": [], "total": 0, "query": q}

        # Fetch summaries
        r2 = await client.get(PUBMED_FETCH, params={
            "db": "pubmed", "id": ",".join(ids), "retmode": "json"
        })
        result = r2.json().get("result", {})

        papers = []
        for pmid in ids:
            if pmid not in result:
                continue
            p = result[pmid]
            authors = p.get("authors", [])
            author_str = authors[0].get("name", "") if authors else ""
            if len(authors) > 1:
                author_str += " et al."

            papers.append({
                "pmid": pmid,
                "title": p.get("title", ""),
                "authors": author_str,
                "journal": p.get("source", ""),
                "date": p.get("pubdate", ""),
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            })

        total = search_json.get("esearchresult", {}).get("count", "0")
        return {"papers": papers, "total": int(total), "query": q}
