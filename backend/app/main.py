import logging

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from . import project_details, service
from .pricing import router as pricing_router
from .config import get_settings
from .importers import ImportError_
from .schemas import (
    AnalysisResult,
    ExcelMapping,
    ExcelPreview,
    FindingReview,
    FindingReviewUpdate,
)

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


NO_FILE_MESSAGE = (
    "Es wurde keine Datei übermittelt. Bitte eine GAEB-XML-, GAEB-90- oder Excel-Datei auswählen."
)
INVALID_REQUEST_MESSAGE = "Die Anfrage enthält ungültige Angaben. Bitte die Eingaben prüfen."
INVALID_REVIEW_MESSAGE = (
    "Ungültige Bewertung: Status muss offen, bestätigt oder abgelehnt sein, "
    "Kommentar höchstens 2.000 Zeichen."
)
FINDING_NOT_FOUND_MESSAGE = "Der Befund wurde nicht gefunden."


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, error: RequestValidationError) -> JSONResponse:
    # Only the path and the location of the failing field are inspected, never a value.
    if request.url.path.endswith("/review"):
        return _german(422, INVALID_REVIEW_MESSAGE)
    if request.url.path.endswith(("/estimates", "/cost-recipes", "/details")):
        # Our own validators raise German messages; built-in (English) ones get the generic text.
        for problem in error.errors():
            message = str(problem.get("msg", ""))
            if message.startswith("Value error, "):
                return _german(422, message.removeprefix("Value error, "))
        return _german(422, INVALID_REQUEST_MESSAGE)
    if any("file" in problem.get("loc", ()) for problem in error.errors()):
        return _german(422, NO_FILE_MESSAGE)
    return _german(422, INVALID_REQUEST_MESSAGE)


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


def _parse_mapping(raw: str | None) -> ExcelMapping | None:
    if raw is None or not raw.strip():
        return None
    try:
        return ExcelMapping.model_validate_json(raw)
    except ValidationError as error:
        raise ImportError_(service.INVALID_MAPPING_MESSAGE) from error


async def _read_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_bytes
    # Read one byte more than allowed so an oversized upload is detected without buffering it all.
    return await file.read(limit + 1)


@app.post("/api/projects", response_model=AnalysisResult)
async def create_project(file: UploadFile, mapping: str | None = Form(None)) -> AnalysisResult:
    column_mapping = _parse_mapping(mapping)
    data = await _read_upload(file)
    return await run_in_threadpool(service.analyse_upload, file.filename, data, column_mapping)


@app.post("/api/excel/preview", response_model=ExcelPreview)
async def preview_excel_upload(
    file: UploadFile,
    sheet: str | None = Form(None),
    header_row: str | None = Form(None),
) -> ExcelPreview:
    row = service.parse_header_row(header_row)
    data = await _read_upload(file)
    return await run_in_threadpool(
        service.preview_upload, file.filename, data, sheet or None, row
    )


@app.get("/api/projects/{project_id}", response_model=AnalysisResult)
async def read_project(project_id: str) -> AnalysisResult:
    result = await run_in_threadpool(service.get_result, project_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Das Projekt wurde nicht gefunden.")
    return result


@app.put("/api/projects/{project_id}/findings/{finding_id}/review", response_model=FindingReview)
async def review_finding(
    project_id: str, finding_id: str, update: FindingReviewUpdate
) -> FindingReview:
    stored = await run_in_threadpool(service.review_finding, project_id, finding_id, update)
    if stored is None:
        raise HTTPException(status_code=404, detail=FINDING_NOT_FOUND_MESSAGE)
    return stored


@app.delete("/api/projects/{project_id}", status_code=204)
async def delete_project(project_id: str) -> Response:
    found = await run_in_threadpool(service.delete_project, project_id)
    if not found:
        raise HTTPException(status_code=404, detail="Das Projekt wurde nicht gefunden.")
    return Response(status_code=204)


# Pricing sprint (ADR 0012): Person C's project details and Person B's pricing endpoints.
# Mounted last so the existing upload/findings routes and response shapes stay unchanged.
project_details.setup(app)
pricing_router.setup(app)


@app.on_event("startup")
def _fill_price_catalogue() -> None:
    # Imports the tracked, user-authorised price inputs into the catalogue (idempotent, offline).
    from .pricing.bootstrap import ensure_catalogue

    ensure_catalogue()
