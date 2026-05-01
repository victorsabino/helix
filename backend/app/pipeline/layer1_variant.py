import asyncio

import httpx

# NCBI allows 3 requests/sec without API key, 10/sec with one
NCBI_DELAY = 0.4  # seconds between NCBI requests


async def _ncbi_get(client: httpx.AsyncClient, url: str, params: dict, retries: int = 3) -> httpx.Response:
    """GET with retry + backoff for NCBI rate limits."""
    for attempt in range(retries):
        await asyncio.sleep(NCBI_DELAY)
        resp = await client.get(url, params=params)
        if resp.status_code == 429:
            wait = 2 ** attempt
            await asyncio.sleep(wait)
            continue
        resp.raise_for_status()
        return resp
    resp.raise_for_status()  # raise the last error
    return resp  # unreachable but makes type checker happy


async def analyze_variant(gene: str, variant: str, use_mocks: bool = True) -> dict:
    if use_mocks:
        return mock_variant_analysis(gene, variant)
    return await real_variant_analysis(gene, variant)


async def real_variant_analysis(gene: str, variant: str) -> dict:
    # --- Try local databases first (offline-capable) ---
    from app.pipeline.local_clinvar import query_variant as local_clinvar_query
    from app.pipeline.local_uniprot import resolve_gene as local_uniprot_resolve

    local_uniprot = local_uniprot_resolve(gene)
    local_clinvar = local_clinvar_query(gene, variant)

    if local_uniprot and local_clinvar:
        return {
            "gene": gene,
            "variant": variant,
            "uniprot_id": local_uniprot,
            "pathogenicity_score": local_clinvar.get("pathogenicity_score"),
            "clinical_significance": local_clinvar.get("clinical_significance"),
            "population_frequency": None,
            "details": {
                "source": "local_db",
                "clinvar_accession": local_clinvar.get("accession"),
                "clinvar_title": local_clinvar.get("name"),
                "clinvar_review_status": local_clinvar.get("review_status"),
                "phenotype_list": local_clinvar.get("phenotype_list"),
                "gene_full_name": gene,
                "uniprot_id": local_uniprot,
            },
        }

    # --- Fall back to live APIs if local DBs are unavailable / no match ---
    async with httpx.AsyncClient(timeout=30) as client:
        # Step 1: Resolve UniProt ID from gene name
        uniprot_id = local_uniprot or await _resolve_uniprot_id(client, gene)

        # Step 2: Search ClinVar for the variant
        clinvar_data = local_clinvar or await _query_clinvar(client, gene, variant)

        # Step 3: Query gnomAD for population frequency (simplified)
        # gnomAD API is complex; we use a placeholder for now
        gnomad_af = None

        return {
            "gene": gene,
            "variant": variant,
            "uniprot_id": uniprot_id,
            "pathogenicity_score": clinvar_data.get("pathogenicity_score"),
            "clinical_significance": clinvar_data.get("clinical_significance"),
            "population_frequency": gnomad_af,
            "details": {
                "source": "api",
                "clinvar_accession": clinvar_data.get("accession"),
                "clinvar_title": clinvar_data.get("title") or clinvar_data.get("name"),
                "gene_full_name": clinvar_data.get("gene_full_name", gene),
                "uniprot_id": uniprot_id,
            },
        }


async def _resolve_uniprot_id(client: httpx.AsyncClient, gene: str) -> str:
    """Resolve gene name to UniProt accession via UniProt REST API."""
    url = "https://rest.uniprot.org/uniprotkb/search"
    params = {
        "query": f"gene:{gene} AND organism_id:9606 AND reviewed:true",
        "format": "json",
        "size": "1",
    }
    resp = await client.get(url, params=params)
    resp.raise_for_status()
    results = resp.json().get("results", [])
    if results:
        return results[0]["primaryAccession"]
    return ""


async def _query_clinvar(client: httpx.AsyncClient, gene: str, variant: str) -> dict:
    """Query ClinVar for variant clinical significance."""
    # Extract amino acid change for search (e.g. "p.Gly530Ser" -> "Gly530Ser")
    search_variant = variant.replace("p.", "")

    # Step 1: Search for variant ID
    search_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    params = {
        "db": "clinvar",
        "term": f"{gene}[gene] AND {search_variant}",
        "retmode": "json",
    }
    resp = await _ncbi_get(client, search_url, params)
    data = resp.json()
    ids = data.get("esearchresult", {}).get("idlist", [])

    if not ids:
        return {
            "clinical_significance": "Not found in ClinVar",
            "pathogenicity_score": None,
        }

    # Step 2: Get variant summary
    summary_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    params = {"db": "clinvar", "id": ids[0], "retmode": "json"}
    resp = await _ncbi_get(client, summary_url, params)
    result = resp.json().get("result", {}).get(ids[0], {})

    # ClinVar API uses "germline_classification" (newer) or "clinical_significance" (older)
    clin_sig = result.get("germline_classification") or result.get("clinical_significance") or {}
    if isinstance(clin_sig, dict):
        clin_sig = clin_sig.get("description", "Unknown")
    if not clin_sig:
        clin_sig = "Unknown"

    title = result.get("title", "")
    accession = result.get("accession", "")

    # Map clinical significance to a numeric score
    score_map = {
        "Pathogenic": 0.99,
        "Likely pathogenic": 0.90,
        "Pathogenic/Likely pathogenic": 0.95,
        "Uncertain significance": 0.50,
        "Likely benign": 0.10,
        "Benign": 0.01,
        "Benign/Likely benign": 0.05,
    }
    pathogenicity_score = score_map.get(clin_sig, 0.50)

    return {
        "clinical_significance": clin_sig,
        "pathogenicity_score": pathogenicity_score,
        "accession": accession,
        "title": title,
        "gene_full_name": gene,
    }


def mock_variant_analysis(gene: str, variant: str) -> dict:
    return {
        "gene": gene,
        "variant": variant,
        "uniprot_id": "P20908",
        "pathogenicity_score": 0.92,
        "clinical_significance": "Likely pathogenic",
        "population_frequency": 0.00001,
        "details": {
            "source": "mock",
            "alphamissense": 0.92,
            "clinvar": "Likely pathogenic / Pathogenic",
            "gnomad_af": 0.00001,
            "gene_full_name": "Collagen alpha-1(V) chain",
            "protein_length": 1838,
        },
    }
