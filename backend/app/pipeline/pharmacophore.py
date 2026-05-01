"""Pharmacophore extraction from docked poses.

Takes top N molecules, identifies their 3D pharmacophoric features
(H-bond donors/acceptors, hydrophobic centers, aromatics, charges),
and finds the consensus pattern — features present in >= threshold of molecules.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

import numpy as np
from rdkit import Chem, RDConfig
from rdkit.Chem import AllChem, rdMolDescriptors

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------

def extract_features(mol_with_3d: Chem.Mol) -> list[dict]:
    """Extract pharmacophoric features from a single 3D molecule.

    Returns list of:
        {"type": str, "position": (x, y, z), "atom_indices": [int]}
    where type is one of:
        HBondDonor, HBondAcceptor, Hydrophobic, Aromatic, PosCharge, NegCharge
    """
    fdefName = os.path.join(RDConfig.RDDataDir, "BaseFeatures.fdef")
    factory = AllChem.BuildFeatureFactory(fdefName)

    # Map RDKit feature family names → canonical names
    _FAMILY_MAP = {
        "Donor": "HBondDonor",
        "Acceptor": "HBondAcceptor",
        "Hydrophobe": "Hydrophobic",
        "LumpedHydrophobe": "Hydrophobic",
        "Aromatic": "Aromatic",
        "PosIonizable": "PosCharge",
        "NegIonizable": "NegCharge",
    }

    feats = factory.GetFeaturesForMol(mol_with_3d)
    result = []
    for feat in feats:
        family = feat.GetFamily()
        canonical = _FAMILY_MAP.get(family)
        if canonical is None:
            continue
        pos = feat.GetPos()
        result.append(
            {
                "type": canonical,
                "position": (pos.x, pos.y, pos.z),
                "atom_indices": list(feat.GetAtomIds()),
            }
        )
    return result


# ---------------------------------------------------------------------------
# 3D conformer generation helpers
# ---------------------------------------------------------------------------

def _mol_from_smiles_3d(smiles: str) -> Optional[Chem.Mol]:
    """Generate a 3D conformer for a SMILES string. Returns None on failure."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    mol = Chem.AddHs(mol)
    result = AllChem.EmbedMolecule(mol, AllChem.ETKDGv3())
    if result != 0:
        # Fallback: ETKDG without constraints
        result = AllChem.EmbedMolecule(mol, AllChem.ETDG())
    if result != 0:
        return None
    AllChem.MMFFOptimizeMolecule(mol)
    return mol


def _mol_from_sdf_block(sdf_data: str) -> Optional[Chem.Mol]:
    """Parse an SDF block (from docked pose) into a Mol with 3D coords."""
    mol = Chem.MolFromMolBlock(sdf_data, removeHs=False)
    if mol is None:
        mol = Chem.MolFromMolBlock(sdf_data, removeHs=True)
    return mol


# ---------------------------------------------------------------------------
# Consensus pharmacophore
# ---------------------------------------------------------------------------

def _cluster_positions(positions: list[tuple], distance_tolerance: float) -> list[list[int]]:
    """Simple greedy hierarchical clustering of 3D positions.

    Returns list of clusters, each cluster is a list of indices into positions.
    """
    if not positions:
        return []
    pts = np.array(positions)
    assigned = [-1] * len(pts)
    clusters: list[list[int]] = []

    for i, pt in enumerate(pts):
        if assigned[i] != -1:
            continue
        cluster_idx = len(clusters)
        clusters.append([i])
        assigned[i] = cluster_idx
        for j in range(i + 1, len(pts)):
            if assigned[j] != -1:
                continue
            # Distance to cluster centroid
            centroid = pts[[k for k in clusters[cluster_idx]]].mean(axis=0)
            if np.linalg.norm(pts[j] - centroid) <= distance_tolerance:
                clusters[cluster_idx].append(j)
                assigned[j] = cluster_idx

    return clusters


def build_consensus_pharmacophore(
    molecules: list[dict],
    threshold: float = 0.5,
    distance_tolerance: float = 2.0,
) -> dict:
    """Build consensus pharmacophore from multiple molecules.

    Args:
        molecules: each dict has "smiles" and optionally "sdf_data"
        threshold: feature must appear in >= this fraction of molecules
        distance_tolerance: Angstroms for spatial clustering

    Returns:
        {
            "features": [{"type", "position", "radius", "frequency"}, ...],
            "n_molecules": int,
            "threshold": float,
        }
    """
    all_feature_types = [
        "HBondDonor", "HBondAcceptor", "Hydrophobic",
        "Aromatic", "PosCharge", "NegCharge",
    ]

    # Step 1: collect features per molecule
    mol_features: list[list[dict]] = []
    for entry in molecules:
        smiles = entry.get("smiles", "")
        sdf_data = entry.get("sdf_data")
        mol = None
        if sdf_data:
            mol = _mol_from_sdf_block(sdf_data)
        if mol is None:
            mol = _mol_from_smiles_3d(smiles)
        if mol is None:
            logger.warning("Could not generate 3D structure for %s, skipping", smiles)
            mol_features.append([])
            continue
        feats = extract_features(mol)
        mol_features.append(feats)

    n_mols = len(molecules)
    if n_mols == 0:
        return {"features": [], "n_molecules": 0, "threshold": threshold}

    # Step 2: per feature type, gather all positions with mol_index
    consensus_features = []
    for ftype in all_feature_types:
        positions = []
        mol_indices = []
        for i, feats in enumerate(mol_features):
            for feat in feats:
                if feat["type"] == ftype:
                    positions.append(feat["position"])
                    mol_indices.append(i)

        if not positions:
            continue

        # Step 3: cluster
        clusters = _cluster_positions(positions, distance_tolerance)

        for cluster in clusters:
            mols_in_cluster = set(mol_indices[k] for k in cluster)
            frequency = len(mols_in_cluster) / n_mols
            if frequency < threshold:
                continue
            # Centroid
            pts = np.array([positions[k] for k in cluster])
            centroid = tuple(pts.mean(axis=0).tolist())
            # Radius = std dev of distances to centroid + base radius
            base_radius = 1.5 if ftype in ("HBondDonor", "HBondAcceptor") else 2.0
            if len(pts) > 1:
                dists = np.linalg.norm(pts - np.array(centroid), axis=1)
                radius = float(base_radius + dists.std())
            else:
                radius = float(base_radius)

            consensus_features.append(
                {
                    "type": ftype,
                    "position": centroid,
                    "radius": round(radius, 2),
                    "frequency": round(frequency, 3),
                }
            )

    # Sort by frequency descending
    consensus_features.sort(key=lambda f: f["frequency"], reverse=True)

    return {
        "features": consensus_features,
        "n_molecules": n_mols,
        "threshold": threshold,
    }


# ---------------------------------------------------------------------------
# Pharmacophore scoring
# ---------------------------------------------------------------------------

def score_pharmacophore_match(smiles: str, pharmacophore: dict) -> float:
    """Score how well a molecule matches the consensus pharmacophore.

    Generate 3D conformer, extract features, compute overlap.
    Returns 0.0-1.0 (fraction of pharmacophore features matched).
    """
    features = pharmacophore.get("features", [])
    if not features:
        return 1.0  # trivially matched

    mol = _mol_from_smiles_3d(smiles)
    if mol is None:
        return 0.0

    mol_feats = extract_features(mol)

    matched = 0
    for ph_feat in features:
        ph_type = ph_feat["type"]
        ph_pos = np.array(ph_feat["position"])
        ph_radius = ph_feat["radius"]

        # Check if any mol feature of same type is within radius
        for mf in mol_feats:
            if mf["type"] != ph_type:
                continue
            dist = np.linalg.norm(np.array(mf["position"]) - ph_pos)
            if dist <= ph_radius:
                matched += 1
                break

    return matched / len(features)
