from fastapi import APIRouter
import httpx

router = APIRouter()


@router.get("/{gene}")
async def get_target_knowledge(gene: str):
    """Aggregate knowledge about a gene/protein target from all sources."""
    result = {
        "gene": gene.upper(),
        "uniprot": None,
        "clinvar_variants": [],
        "cpic_drugs": [],
        "structure": None,
        "literature_count": 0,
        "trials_count": 0,
    }

    # UniProt info
    try:
        from app.pipeline.local_uniprot import resolve_gene
        uniprot_id = resolve_gene(gene)
        if uniprot_id:
            result["uniprot"] = {"id": uniprot_id}
    except Exception:
        pass

    # CPIC drugs
    try:
        from app.chat.rule_engine import PGxRuleEngine
        engine = PGxRuleEngine()
        info = engine.get_gene_info(gene)
        if info:
            result["cpic_drugs"] = info.get("affected_drugs", [])[:20]
            result["alleles"] = info.get("alleles", [])[:20]
    except Exception:
        pass

    # ClinVar variants (top 10)
    try:
        import sqlite3
        import os
        db_path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "clinvar", "clinvar.db")
        if os.path.exists(db_path):
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT name, clinical_significance, review_status FROM variants "
                "WHERE gene_symbol = ? AND clinical_significance IN "
                "('Pathogenic', 'Likely pathogenic', 'Pathogenic/Likely pathogenic') LIMIT 10",
                (gene.upper(),)
            ).fetchall()
            result["clinvar_variants"] = [dict(r) for r in rows]
            conn.close()
    except Exception:
        pass

    # AlphaFold structure
    try:
        if result["uniprot"] and result["uniprot"]["id"]:
            uid = result["uniprot"]["id"]
            result["structure"] = {
                "source": "alphafold",
                "url": f"https://alphafold.ebi.ac.uk/entry/{uid}",
                "pdb_url": f"https://alphafold.ebi.ac.uk/files/AF-{uid}-F1-model_v4.pdb",
            }
    except Exception:
        pass

    # Quick PubMed count
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                params={"db": "pubmed", "term": f"{gene} pharmacogenomics", "retmode": "json", "retmax": 0},
            )
            result["literature_count"] = int(r.json().get("esearchresult", {}).get("count", 0))
    except Exception:
        pass

    # Quick trials count
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(
                "https://clinicaltrials.gov/api/v2/studies",
                params={"query.term": gene, "pageSize": 0, "format": "json"},
            )
            result["trials_count"] = r.json().get("totalCount", 0)
    except Exception:
        pass

    return result
