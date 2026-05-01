from fastapi import APIRouter

from app.api import pipeline, variants, proteins, molecules, events, optimize, chat, patients, auth, search, voice
from app.api import molecules_viz, literature, trials, targets, projects

router = APIRouter()

router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(pipeline.router, prefix="/pipeline", tags=["pipeline"])
router.include_router(variants.router, prefix="/variants", tags=["variants"])
router.include_router(proteins.router, prefix="/proteins", tags=["proteins"])
router.include_router(molecules.router, prefix="/molecules", tags=["molecules"])
router.include_router(events.router, prefix="/events", tags=["events"])
router.include_router(optimize.router, prefix="/optimize", tags=["optimize"])
router.include_router(chat.router, prefix="/chat", tags=["chat"])
router.include_router(patients.router, prefix="/patients", tags=["patients"])
router.include_router(search.router, prefix="/search", tags=["search"])
router.include_router(voice.router, prefix="/voice", tags=["voice"])
router.include_router(molecules_viz.router, prefix="/mol", tags=["molecules"])
router.include_router(literature.router, prefix="/literature", tags=["literature"])
router.include_router(trials.router, prefix="/trials", tags=["trials"])
router.include_router(targets.router, prefix="/targets", tags=["targets"])
router.include_router(projects.router, prefix="/projects", tags=["projects"])

from app.api import mol_designer
router.include_router(mol_designer.router, prefix="/designer", tags=["designer"])

from app.api import retrosynthesis
router.include_router(retrosynthesis.router, prefix="/retrosynthesis", tags=["retrosynthesis"])

from app.api import export
router.include_router(export.router, prefix="/export", tags=["export"])

from app.api import chemspace
router.include_router(chemspace.router, prefix="/chemspace", tags=["chemspace"])

from app.api import benchmark
router.include_router(benchmark.router, prefix="/benchmark", tags=["benchmark"])
