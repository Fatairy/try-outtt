import logging

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from . import service
from .config import get_settings
from .importers import ImportError_
from .schemas import AnalysisResult

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("boq.api")

# No CORS middleware: the Vite dev server proxies /api to this app.
app = FastAPI(title="LV-Prüfung", version="0.1.0")


def _german(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail})


@app.exception_handler(ImportError_)
async def import_error_handler(_: Request, error: ImportError_) -> JSONResponse:
    return _german(422, error.message_de)


@app.exception_handler(service.UploadTooLargeError)
async def too_large_handler(_: Request, error: service.UploadTooLargeError) -> JSONResponse:
    return _german(413, error.message_de)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, __: RequestValidationError) -> JSONResponse:
    return _german(422, "Es wurde keine Datei übermittelt. Bitte eine GAEB-XML-Datei auswählen.")


@app.exception_handler(Exception)
async def unexpected_error_handler(_: Request, error: Exception) -> JSONResponse:
    # Type only: the message could contain BoQ content.
    logger.error("unexpected_error type=%s", type(error).__name__)
    return _german(
        500, "Interner Fehler bei der Verarbeitung. Die Datei wurde nicht gespeichert."
    )


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/projects", response_model=AnalysisResult)
async def create_project(file: UploadFile) -> AnalysisResult:
    limit = get_settings().max_upload_bytes
    # Read one byte more than allowed so an oversized upload is detected without buffering it all.
    data = await file.read(limit + 1)
    return await run_in_threadpool(service.analyse_upload, file.filename, data)


@app.get("/api/projects/{project_id}", response_model=AnalysisResult)
async def read_project(project_id: str) -> AnalysisResult:
    result = await run_in_threadpool(service.get_result, project_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Das Projekt wurde nicht gefunden.")
    return result


@app.delete("/api/projects/{project_id}", status_code=204)
async def delete_project(project_id: str) -> Response:
    found = await run_in_threadpool(service.delete_project, project_id)
    if not found:
        raise HTTPException(status_code=404, detail="Das Projekt wurde nicht gefunden.")
    return Response(status_code=204)
