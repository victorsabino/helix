"""Auto-fetch protein structures from AlphaFold or RCSB PDB.

The Designer's `/dock` action used to silently fail with "No structure
available" whenever a gene's PDB wasn't already cached locally. This module
adds a three-source fallback so any UniProt-resolvable gene becomes
dockable on first request:

  1. Local cache    (data/structures/{uniprot_id}.pdb)
  2. AlphaFold v4   (https://alphafold.ebi.ac.uk/files/AF-{uid}-F1-model_v4.pdb)
  3. RCSB PDB API   (best experimental structure for the UniProt entry)

Successful downloads are written into the local cache so subsequent calls
hit the fast path. Failures return None plus a structured `last_error` so
the API layer can surface a meaningful message ("not in AlphaFold or PDB —
upload manually").
"""
from __future__ import annotations

import logging
import os
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

STRUCTURES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "data",
    "structures",
)
os.makedirs(STRUCTURES_DIR, exist_ok=True)

ALPHAFOLD_META_URL = "https://www.alphafold.ebi.ac.uk/api/prediction/{uid}"
# UniProt's xref-pdb field is the most reliable cross-reference between
# a UniProt accession and PDB IDs. The RCSB `core/uniprot` endpoint is
# keyed by entry+entity, not by accession, so we use UniProt instead.
UNIPROT_XREF_URL = (
    "https://rest.uniprot.org/uniprotkb/{uid}?fields=xref_pdb&format=json"
)
RCSB_FILE_URL = "https://files.rcsb.org/download/{pdb_id}.pdb"

# Last error per (gene_or_uid) for the API layer to surface to the user.
_LAST_ERROR: dict[str, str] = {}


def last_error(key: str) -> str:
    return _LAST_ERROR.get(key, "")


def _local_path(uid: str) -> str:
    return os.path.join(STRUCTURES_DIR, f"{uid}.pdb")


def _set_error(key: str, message: str) -> None:
    _LAST_ERROR[key] = message
    logger.debug("structure_fetcher %s: %s", key, message)


async def _fetch_alphafold(uid: str) -> Optional[bytes]:
    """Query the AlphaFold metadata API to get the latest model URL, then
    download the PDB. The hardcoded `model_v4` URL is fragile because
    AlphaFold publishes new versions and the v4 file is removed — the
    metadata endpoint always points at the current latest."""
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            meta = await client.get(ALPHAFOLD_META_URL.format(uid=uid))
            if meta.status_code != 200:
                return None
            data = meta.json()
            if not isinstance(data, list) or not data:
                return None
            pdb_url = data[0].get("pdbUrl")
            if not pdb_url:
                return None
            file_resp = await client.get(pdb_url)
            if file_resp.status_code == 200 and file_resp.content.startswith(b"HEADER"):
                return file_resp.content
            return None
    except Exception as e:
        logger.debug("AlphaFold fetch failed for %s: %s", uid, e)
        return None


async def _fetch_rcsb_for_uniprot(uid: str) -> Optional[bytes]:
    """Look up PDB IDs cross-referenced from a UniProt accession via the
    UniProt REST API, then download the first hit from RCSB's file server.

    This replaces an earlier attempt that used `data.rcsb.org/rest/v1/core/
    uniprot/{uid}` — that endpoint is keyed by `{entry_id}/{entity_id}`,
    not by UniProt accession, and 404s for accession-only queries.
    """
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            meta = await client.get(UNIPROT_XREF_URL.format(uid=uid))
            if meta.status_code != 200:
                return None
            data = meta.json()
            xrefs = data.get("uniProtKBCrossReferences", []) or []
            pdb_ids = [
                x.get("id") for x in xrefs
                if isinstance(x, dict) and x.get("database") == "PDB" and x.get("id")
            ]
            if not pdb_ids:
                return None
            # Try up to 3 candidates; first one whose .pdb file downloads wins.
            for pdb_id in pdb_ids[:3]:
                file_resp = await client.get(
                    RCSB_FILE_URL.format(pdb_id=pdb_id.upper())
                )
                if file_resp.status_code == 200 and file_resp.content.startswith(b"HEADER"):
                    return file_resp.content
            return None
    except Exception as e:
        logger.debug("RCSB fetch failed for %s: %s", uid, e)
        return None


def _save(uid: str, content: bytes) -> str:
    path = _local_path(uid)
    with open(path, "wb") as f:
        f.write(content)
    logger.info("Cached structure %s (%d bytes)", uid, len(content))
    return path


async def ensure_structure(gene_or_uid: str) -> Optional[str]:
    """Return a path to a PDB file for the given gene or UniProt accession.

    Tries the local cache first, then AlphaFold, then RCSB. Caches any hit
    locally for subsequent calls. Returns None if no source has it; the
    caller can read `last_error(gene_or_uid)` for a human message.
    """
    result, _ = await ensure_structure_with_source(gene_or_uid)
    return result


async def ensure_structure_with_source(
    gene_or_uid: str,
) -> tuple[Optional[str], str]:
    """Same as ensure_structure but also returns which source produced the
    file: 'cache', 'alphafold', 'rcsb', or '' on failure. Used by the
    /structure endpoint to surface accurate provenance to the UI.
    """
    if not gene_or_uid:
        _set_error(gene_or_uid, "Empty gene/uid")
        return None, ""

    # Resolve gene → UniProt accession when needed.
    uid = gene_or_uid.strip().upper()
    # UniProt IDs: start with [OPQ] or [A-N,R-Z] + digit, 6 or 10 chars.
    # Gene names like COL5A1, KRAS, EGFR should NOT match — they get resolved.
    looks_like_uniprot = (
        len(uid) in (6, 10)
        and uid[0].isalpha()
        and len(uid) >= 2 and uid[1].isdigit()  # UniProt 2nd char is always a digit
        and any(c.isdigit() for c in uid)
    )
    if not looks_like_uniprot:
        try:
            from app.pipeline.local_uniprot import resolve_gene
            resolved = resolve_gene(gene_or_uid)
            if resolved:
                uid = resolved.upper()
        except Exception as e:
            logger.debug("resolve_gene failed for %s: %s", gene_or_uid, e)

    # 1. Local cache
    cached = _local_path(uid)
    if os.path.exists(cached) and os.path.getsize(cached) > 0:
        _LAST_ERROR.pop(gene_or_uid, None)
        return cached, "cache"

    # 2. AlphaFold
    af = await _fetch_alphafold(uid)
    if af:
        _LAST_ERROR.pop(gene_or_uid, None)
        return _save(uid, af), "alphafold"

    # 3. RCSB experimental
    rcsb = await _fetch_rcsb_for_uniprot(uid)
    if rcsb:
        _LAST_ERROR.pop(gene_or_uid, None)
        return _save(uid, rcsb), "rcsb"

    _set_error(
        gene_or_uid,
        f"No structure available for {gene_or_uid} ({uid}) — not in local cache, "
        f"AlphaFold, or RCSB PDB. Upload a PDB file manually or pick a different target.",
    )
    return None, ""


# ─── Binding-site catalog ───────────────────────────────────────────────────
# Curated docking boxes for well-known drug targets. AutoDock Vina needs a
# center+size; without one we fall back to whole-protein search which is
# slower and less accurate. Coordinates are approximate from co-crystal
# structures of known inhibitors.

BINDING_SITES: dict[str, dict] = {
    # KRAS G12C — Switch II pocket (where sotorasib/adagrasib bind)
    "P01116": {  # KRAS UniProt
        "label": "Switch II pocket",
        "center": [4.0, 6.0, 12.0],
        "size": [22.0, 22.0, 22.0],
    },
    # EGFR — ATP pocket (kinase domain)
    "P00533": {
        "label": "ATP pocket",
        "center": [22.0, 0.0, 53.0],
        "size": [22.0, 22.0, 22.0],
    },
    # BRAF — ATP pocket
    "P15056": {
        "label": "ATP pocket",
        "center": [-2.0, 1.0, -16.0],
        "size": [22.0, 22.0, 22.0],
    },
    # ALK — ATP pocket
    "Q9UM73": {
        "label": "ATP pocket",
        "center": [-7.0, -2.0, 21.0],
        "size": [22.0, 22.0, 22.0],
    },
    # BCR-ABL kinase
    "P00519": {
        "label": "ATP pocket",
        "center": [12.0, 17.0, 30.0],
        "size": [22.0, 22.0, 22.0],
    },
}


def binding_site(uid: str) -> Optional[dict]:
    """Return a curated binding-site box for the UniProt accession, if known."""
    return BINDING_SITES.get(uid.upper())
