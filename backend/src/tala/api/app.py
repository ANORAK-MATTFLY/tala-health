"""FastAPI application and composition root.

`create_app()` wires the real adapters (Mammo-CLIP, Mammo-FM decoder, demo cases on disk). Tests pass their own
use cases instead, so they never load the model.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

from tala.api import presenters, schemas
from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.breast.domain.errors import NothingToAnalyse, TooManyImages, UnknownDemoCase
from tala.shared.config import Settings

log = logging.getLogger("tala")
MAX_UPLOAD_BYTES = 150 * 1024 * 1024


@dataclass(frozen=True)
class UseCases:
    analyze: AnalyzeMammograms
    demo_cases: RunDemoCase


def build_use_cases(settings: Settings) -> UseCases:
    from tala.breast.infrastructure.decoders import MammoFmDecoder
    from tala.breast.infrastructure.demo_cases import FileSystemDemoCaseCatalog
    from tala.breast.infrastructure.mammo_clip import MammoClipDetector
    from tala.breast.infrastructure.model_card import load_alert_policy

    started = time.time()
    detector = MammoClipDetector(settings.mammo_clip_weights, settings.mammo_clip_src, settings.cancer_head)
    log.info("Mammo-CLIP classifiers loaded in %.1fs", time.time() - started)
    analyze = AnalyzeMammograms(MammoFmDecoder(), detector, load_alert_policy(settings.model_card))
    return UseCases(analyze, RunDemoCase(FileSystemDemoCaseCatalog(settings.demo_cases_dir), analyze))


def _router(use_cases: UseCases) -> APIRouter:
    router = APIRouter(prefix="/api/breast")

    @router.post("/analyses", response_model=schemas.AnalysisOut)
    def analyze(files: Annotated[list[UploadFile], File()]):
        uploads = []
        for f in files:
            data = f.file.read(MAX_UPLOAD_BYTES + 1)
            if len(data) > MAX_UPLOAD_BYTES:
                raise HTTPException(413, detail={"message": f"{f.filename} dépasse 150 Mo."})
            uploads.append((f.filename or "image", data))
        try:
            return presenters.analysis(use_cases.analyze.execute(uploads))
        except TooManyImages as exc:
            raise HTTPException(422, detail={"message": str(exc)}) from exc
        except NothingToAnalyse as exc:
            raise HTTPException(422, detail={
                "message": str(exc), "files": [{"name": n, "problem": p} for n, p in exc.problems]}) from exc

    @router.get("/demo-cases", response_model=list[schemas.DemoCaseOut])
    def demo_cases():
        return [presenters.demo_case(c) for c in use_cases.demo_cases.list()]

    @router.post("/demo-cases/{case_id}/analyses", response_model=schemas.AnalysisOut)
    def run_demo_case(case_id: str):
        try:
            return presenters.analysis(use_cases.demo_cases.execute(case_id))
        except UnknownDemoCase as exc:
            raise HTTPException(404, detail={"message": str(exc)}) from exc

    return router


def create_app(settings: Settings | None = None, use_cases: UseCases | None = None) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = settings or Settings.from_env()
    use_cases = use_cases or build_use_cases(settings)
    app = FastAPI(title="TALA Health", docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
    app.include_router(_router(use_cases))

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    # The frontend is static files; mounted last so /api routes win.
    app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
    return app
