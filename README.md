# Helix

A unified pipeline that takes a **genetic variant** and returns **ranked therapeutic candidates** with 3D structure visualization — wiring together open-source tools that already exist but have never been connected end-to-end.

> **Status:** early / experimental. The science layers are real (AlphaFold, REINVENT4, AutoDock Vina, RDKit). The glue is in active development.

## Why this exists

Every ingredient of a modern drug-discovery pipeline is free and open:

- **Variant interpretation** — AlphaMissense, ClinVar, gnomAD
- **Protein structure** — AlphaFold DB, PDB
- **Molecular generation** — REINVENT4 (AstraZeneca, RL)
- **Docking** — AutoDock Vina + Meeko
- **Scoring** — RDKit (Lipinski/QED/SA), ADMETlab, SwissADME

A grad student studying a rare-disease variant today has to glue six command-line tools together by hand. This project is the glue.

## Architecture

```
genetic variant
      │
      ▼
┌────────────────┐
│ 1. Interpret   │  AlphaMissense + ClinVar + gnomAD
└────────────────┘
      │
      ▼
┌────────────────┐
│ 2. Structure   │  AlphaFold DB → NGL viewer
└────────────────┘
      │
      ▼
┌────────────────┐
│ 3. Generate +  │  REINVENT4 RL ⇄ AutoDock Vina
│    Dock        │  (the feedback loop)
└────────────────┘
      │
      ▼
┌────────────────┐
│ 4. Score       │  RDKit + ADMET + drug-likeness
└────────────────┘
      │
      ▼
ranked candidates + 3D viz + report
```

## Quick start

> Requires: Python 3.10+, Node 18+, ~10 GB free disk for tool installs.

```bash
# 1. Install third-party tools (REINVENT4, p2rank, etc.)
bash scripts/install-tools.sh

# 2. Backend
cd backend
pip install -e .
uvicorn app.main:app --reload

# 3. Frontend
cd frontend
npm install
npm run dev
```

ADFRsuite must be installed manually — it has an academic-only license. The install script will print instructions.

## Repo layout

```
backend/    FastAPI service — variant ingestion, job orchestration, scoring
frontend/   React + Vite — molecule designer, 3D viewer, candidate dashboard
scripts/    install-tools.sh and dev helpers
tests/      pytest + playwright e2e
```

## Contributing

Contributions welcome — especially:

- Additional scoring functions (ADMET predictors, off-target liability)
- New variant data sources
- Improved generation policies
- Documentation, examples, tutorials

Open an issue before starting a non-trivial PR so we can align on direction.

## License

MIT — see [LICENSE](LICENSE).

Third-party tools retain their own licenses (Apache 2.0, MIT, academic-only). The install script never auto-downloads anything restrictive; it points you to the source.

## Disclaimer

This is research software. **Nothing here is a medical or treatment recommendation.** Generated molecules are starting points for further computational analysis and laboratory validation, not drug candidates ready for clinical use.
