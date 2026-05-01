from fastapi import APIRouter, Query
from fastapi.responses import Response

router = APIRouter()

@router.get("/svg")
async def molecule_svg(smiles: str = Query(...), width: int = 350, height: int = 250):
    """Render a 2D molecular structure as SVG from SMILES."""
    from rdkit import Chem
    from rdkit.Chem.Draw import rdMolDraw2D

    # Guard against huge SMILES that hang RDKit
    if not smiles or len(smiles) > 500:
        return Response(content='<svg xmlns="http://www.w3.org/2000/svg" width="100" height="30"><text x="5" y="20" font-size="12" fill="#999">Invalid or too long</text></svg>', media_type="image/svg+xml")

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return Response(content='<svg xmlns="http://www.w3.org/2000/svg" width="100" height="30"><text x="5" y="20" font-size="12" fill="#999">Invalid SMILES</text></svg>', media_type="image/svg+xml")

    drawer = rdMolDraw2D.MolDraw2DSVG(width, height)
    drawer.drawOptions().addStereoAnnotation = True
    drawer.DrawMolecule(mol)
    drawer.FinishDrawing()
    return Response(content=drawer.GetDrawingText(), media_type="image/svg+xml")


@router.get("/svg/compare")
async def compare_molecules(smiles1: str, smiles2: str, width: int = 700, height: int = 300):
    """Render two molecules side by side with common substructure highlighted."""
    from rdkit import Chem
    from rdkit.Chem import rdFMCS
    from rdkit.Chem.Draw import rdMolDraw2D

    mol1 = Chem.MolFromSmiles(smiles1)
    mol2 = Chem.MolFromSmiles(smiles2)
    if not mol1 or not mol2:
        return Response(content="Invalid SMILES", status_code=400)

    # Find maximum common substructure
    mcs = rdFMCS.FindMCS([mol1, mol2])
    pattern = Chem.MolFromSmarts(mcs.smartsString) if mcs.smartsString else None

    # Highlight common atoms
    drawer = rdMolDraw2D.MolDraw2DSVG(width, height, width // 2, height)

    if pattern:
        match1 = mol1.GetSubstructMatch(pattern)
        match2 = mol2.GetSubstructMatch(pattern)
        drawer.DrawMolecules([mol1, mol2], highlightAtoms=[list(match1), list(match2)])
    else:
        drawer.DrawMolecules([mol1, mol2])

    drawer.FinishDrawing()
    return Response(content=drawer.GetDrawingText(), media_type="image/svg+xml")


@router.get("/similar")
async def find_similar(smiles: str, threshold: float = 0.7, limit: int = 20):
    """Find molecules similar to the query from the project library.
    Uses Morgan-2 fingerprints (2048 bits) with Tanimoto coefficient."""
    from rdkit import Chem, DataStructs
    from rdkit.Chem import rdFingerprintGenerator
    from app.projects.service import ProjectService

    query_mol = Chem.MolFromSmiles(smiles)
    if not query_mol:
        return {"error": "Invalid SMILES", "results": []}

    gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    query_fp = gen.GetFingerprint(query_mol)

    ps = ProjectService()
    all_projects = ps.list_projects(status=None)
    all_mols = []
    for project in all_projects:
        mols = ps.list_molecules(project["id"])
        for m in mols:
            m["project_name"] = project.get("name", "")
            m["project_id"] = project["id"]
        all_mols.extend(mols)

    results = []
    for mol_data in all_mols:
        try:
            mol = Chem.MolFromSmiles(mol_data["smiles"])
            if not mol:
                continue
            fp = gen.GetFingerprint(mol)
            sim = DataStructs.TanimotoSimilarity(query_fp, fp)
            if sim >= threshold:
                results.append({
                    **mol_data,
                    "similarity": round(sim, 3),
                })
        except Exception:
            continue

    results.sort(key=lambda x: x["similarity"], reverse=True)
    return {"results": results[:limit], "query_smiles": smiles, "threshold": threshold, "total_searched": len(all_mols)}


@router.get("/cluster")
async def cluster_molecules(project_id: str, n_clusters: int = 5):
    """Cluster project molecules by Tanimoto similarity using agglomerative clustering."""
    from rdkit import Chem, DataStructs
    from rdkit.Chem import rdFingerprintGenerator
    import numpy as np
    from app.projects.service import ProjectService

    ps = ProjectService()
    mols = ps.list_molecules(project_id)
    if len(mols) < 2:
        return {"clusters": [], "error": "Need at least 2 molecules"}

    gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    fps = []
    valid_mols = []
    for m in mols:
        mol = Chem.MolFromSmiles(m["smiles"])
        if mol:
            fps.append(gen.GetFingerprint(mol))
            valid_mols.append(m)

    n = len(fps)
    dist_matrix = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            sim = DataStructs.TanimotoSimilarity(fps[i], fps[j])
            dist_matrix[i][j] = dist_matrix[j][i] = 1 - sim

    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    condensed = squareform(dist_matrix)
    Z = linkage(condensed, method='average')
    labels = fcluster(Z, t=n_clusters, criterion='maxclust')

    clusters: dict = {}
    for idx, label in enumerate(labels):
        label = int(label)
        if label not in clusters:
            clusters[label] = []
        clusters[label].append({
            "id": valid_mols[idx].get("id"),
            "name": valid_mols[idx].get("name"),
            "smiles": valid_mols[idx].get("smiles"),
            "binding_affinity": valid_mols[idx].get("binding_affinity"),
        })

    return {"clusters": clusters, "n_molecules": n, "n_clusters": len(clusters)}


@router.get("/similarity-matrix")
async def similarity_matrix(project_id: str, max_mols: int = 20):
    """Pairwise Tanimoto similarity matrix for top molecules in a project."""
    from rdkit import Chem, DataStructs
    from rdkit.Chem import rdFingerprintGenerator
    from app.projects.service import ProjectService

    ps = ProjectService()
    mols = ps.list_molecules(project_id)
    mols = mols[:max_mols]

    gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    fps = []
    valid_mols = []
    for m in mols:
        mol = Chem.MolFromSmiles(m.get("smiles", ""))
        if mol:
            fps.append(gen.GetFingerprint(mol))
            valid_mols.append(m)

    n = len(fps)
    if n < 2:
        return {"names": [], "matrix": [], "error": "Need at least 2 valid molecules"}

    names = [m.get("name") or m.get("smiles", "")[:12] for m in valid_mols]
    matrix = []
    for i in range(n):
        row = []
        for j in range(n):
            sim = DataStructs.TanimotoSimilarity(fps[i], fps[j])
            row.append(round(sim, 3))
        matrix.append(row)

    return {"names": names, "matrix": matrix}


from pydantic import BaseModel, Field


class MolModifyRequest(BaseModel):
    smiles: str = Field(..., description="Current molecule SMILES")
    instruction: str = Field(..., description="Natural language modification instruction")


@router.post("/modify")
async def modify_molecule(request: MolModifyRequest):
    """Use LLM to modify a molecule based on natural language instruction.
    
    Examples:
    - "Add a fluorine to the phenyl ring"
    - "Replace the methyl group with ethyl"
    - "Make it more water soluble"
    - "Add a hydroxyl group at position 3"
    
    Returns the modified SMILES and a validation check.
    """
    import httpx
    import json
    from rdkit import Chem

    prompt = f"""You are a medicinal chemist. Given a molecule and a modification instruction, return the modified SMILES.

Current molecule SMILES: {request.smiles}
Instruction: {request.instruction}

Rules:
- Return ONLY valid SMILES for the modified molecule
- Make the smallest change that satisfies the instruction
- If the instruction is ambiguous, make the most common/reasonable choice
- If impossible, return the original SMILES unchanged

Return JSON only:
{{"new_smiles": "...", "change_description": "Added fluorine at para position of phenyl ring"}}"""

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post("http://localhost:11434/api/generate", json={
                "model": "gemma3:12b",
                "prompt": prompt,
                "system": "You are a SMILES editor. Return valid JSON with new_smiles and change_description only.",
                "stream": False,
                "options": {"temperature": 0.1, "num_predict": 150},
            })
            if resp.status_code != 200:
                return {"error": "LLM unavailable", "new_smiles": request.smiles}

            raw = resp.json().get("response", "").strip()
            # Extract JSON
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start >= 0 and end > start:
                data = json.loads(raw[start:end])
                new_smiles = data.get("new_smiles", "")
                
                # Validate the new SMILES
                if new_smiles:
                    mol = Chem.MolFromSmiles(new_smiles)
                    if mol:
                        return {
                            "new_smiles": Chem.MolToSmiles(mol),  # Canonicalize
                            "original_smiles": request.smiles,
                            "change_description": data.get("change_description", ""),
                            "valid": True,
                        }
                
                return {"error": "Generated invalid SMILES", "new_smiles": request.smiles, "valid": False}
    except Exception as e:
        return {"error": str(e), "new_smiles": request.smiles, "valid": False}


class MolChatRequest(BaseModel):
    smiles: str = Field("", description="Starting molecule (optional)")
    message: str = Field(..., description="What you want")
    history: list[dict] = Field(default_factory=list, description="Conversation history")


@router.post("/chat")
async def molecule_chat(request: MolChatRequest):
    """Conversational molecule design — like chatting with a medicinal chemist.
    
    Supports:
    - "Design a molecule that binds to CYP2D6" → generates SMILES
    - "Make it more drug-like" → modifies current molecule
    - "What if we add a fluorine?" → iterates
    - "Is this synthesizable?" → evaluates
    - "Try something completely different" → new scaffold
    """
    import httpx
    import json
    from rdkit import Chem
    from rdkit.Chem import Descriptors, QED

    # Build history context
    history_text = ""
    for msg in request.history[-6:]:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        history_text += f"{role}: {content}\n"

    current_mol_info = ""
    if request.smiles:
        mol = Chem.MolFromSmiles(request.smiles)
        if mol:
            mw = Descriptors.MolWt(mol)
            logp = Descriptors.MolLogP(mol)
            qed = QED.qed(mol)
            current_mol_info = f"""
Current molecule: {request.smiles}
Properties: MW={mw:.0f}, LogP={logp:.1f}, QED={qed:.2f}"""

    prompt = f"""You are a medicinal chemist helping design and optimize drug molecules through conversation.

{history_text}
{current_mol_info}

User: {request.message}

Respond with JSON:
{{
    "response": "Your conversational response explaining what you did and why",
    "smiles": "NEW_SMILES_IF_CHANGED_OR_EMPTY",
    "action": "modify|generate|evaluate|explain"
}}

Rules:
- If generating/modifying, the SMILES must be valid
- If just explaining/evaluating, set smiles to ""
- Be conversational but concise (2-3 sentences)
- Reference specific chemical reasoning"""

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post("http://localhost:11434/api/generate", json={
                "model": "gemma3:12b",
                "prompt": prompt,
                "system": "You are a medicinal chemist. Return valid JSON only.",
                "stream": False,
                "options": {"temperature": 0.3, "num_predict": 250},
            })
            
            raw = resp.json().get("response", "").strip()
            start = raw.find("{")
            end = raw.rfind("}") + 1
            
            if start >= 0 and end > start:
                data = json.loads(raw[start:end])
                new_smiles = data.get("smiles", "")
                
                # Validate if SMILES was generated
                valid = True
                properties = None
                if new_smiles:
                    mol = Chem.MolFromSmiles(new_smiles)
                    if mol:
                        new_smiles = Chem.MolToSmiles(mol)
                        properties = {
                            "mol_weight": round(Descriptors.MolWt(mol), 1),
                            "logp": round(Descriptors.MolLogP(mol), 2),
                            "qed": round(QED.qed(mol), 3),
                            "hbd": Descriptors.NumHDonors(mol),
                            "hba": Descriptors.NumHAcceptors(mol),
                        }
                    else:
                        valid = False
                        new_smiles = request.smiles  # Keep original
                
                return {
                    "response": data.get("response", ""),
                    "smiles": new_smiles,
                    "action": data.get("action", "explain"),
                    "valid": valid,
                    "properties": properties,
                }
    except Exception as e:
        return {"response": f"Error: {e}", "smiles": request.smiles, "action": "error", "valid": False}

    return {"response": "I couldn't process that request.", "smiles": request.smiles, "action": "error", "valid": False}
