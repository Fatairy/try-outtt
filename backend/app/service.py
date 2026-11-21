"""Upload -> parse -> rules -> store. Logs only IDs, counts and durations, never BoQ content."""

import hashlib
import logging
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from .config import get_settings
from .database import Store
from .importers import ImportError_, parse_gaeb_xml
from .rules import run_rules
from .schemas import AnalysisResult, Finding, ImportIssue, Project

logger = logging.getLogger("boq.service")

ALLOWED_EXTENSIONS = (".x81", ".x83", ".x84", ".x86", ".xml")
MAX_FILENAME_LENGTH = 200


class UploadTooLargeError(Exception):
    def __init__(self, message_de: str):
        super().__init__(message_de)
        self.message_de = message_de


def get_store() -> Store:
    return Store(get_settings().database_path)


def display_filename(filename: str | None) -> str:
    """Base name only, without directories or control characters."""
    name = PurePosixPath((filename or "").replace("\\", "/")).name
    name = "".join(character for character in name if character.isprintable()).strip()
    return name[:MAX_FILENAME_LENGTH] or "unbenannt"


def _extension(name: str) -> str:
    return Path(name).suffix.lower()


def _unique_findings(findings: list[Finding]) -> list[Finding]:
    seen: set[str] = set()
    unique: list[Finding] = []
    for finding in findings:
        if finding.id not in seen:
            seen.add(finding.id)
            unique.append(finding)
    return unique


def analyse_upload(filename: str | None, data: bytes) -> AnalysisResult:
    settings = get_settings()
    name = display_filename(filename)
    limit_mb = settings.max_upload_bytes / (1024 * 1024)
    if len(data) > settings.max_upload_bytes:
        raise UploadTooLargeError(
            f"Die Datei ist größer als das Limit von {limit_mb:.0f} MB und wurde nicht verarbeitet."
        )
    extension = _extension(name)
    if extension not in ALLOWED_EXTENSIONS:
        raise ImportError_(
            "Dieses Dateiformat wird nicht unterstützt. Bitte eine GAEB-DA-XML-Datei "
            "(.x81, .x83, .x84, .x86 oder .xml) hochladen."
        )

    started = time.perf_counter()
    document = parse_gaeb_xml(data, name)
    parsed = time.perf_counter()

    failed_rules: list[str] = []

    def record_rule_failure(check_id: str, error: Exception) -> None:
        failed_rules.append(check_id)
        # Only the rule ID and exception type: the message could quote BoQ content.
        logger.error("rule_failed check_id=%s error=%s", check_id, type(error).__name__)

    findings = _unique_findings(run_rules(document, on_error=record_rule_failure))
    finished = time.perf_counter()

    import_log = document.import_log
    for check_id in failed_rules:
        import_log.warnings.append(
            ImportIssue(
                message=(
                    f"Die Regel {check_id} konnte nicht ausgeführt werden. "
                    "Die importierten Daten und die übrigen Ergebnisse bleiben erhalten."
                )
            )
        )

    project = Project(
        id=str(uuid.uuid4()),
        filename=name,
        exchange_phase=document.exchange_phase,
        source_sha256=hashlib.sha256(data).hexdigest(),
        created_at=datetime.now(UTC),
        import_log=import_log,
        preliminary_remarks=document.preliminary_remarks,
    )
    result = AnalysisResult(
        project=project, nodes=document.nodes, items=document.items, findings=findings
    )

    upload_dir = settings.upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)
    upload_path = upload_dir / f"{project.id}{extension}"
    upload_path.write_bytes(data)
    try:
        get_store().save(result, upload_path)
    except Exception:
        upload_path.unlink(missing_ok=True)
        raise

    logger.info(
        "project_analysed id=%s items=%d nodes=%d findings=%d parse_ms=%d rules_ms=%d",
        project.id,
        len(document.items),
        len(document.nodes),
        len(findings),
        round((parsed - started) * 1000),
        round((finished - parsed) * 1000),
    )
    return result


def get_result(project_id: str) -> AnalysisResult | None:
    return get_store().get(project_id)


def delete_project(project_id: str) -> bool:
    """Delete project, analysis and stored upload. False if the project does not exist."""
    found, upload_path = get_store().delete(project_id)
    if found and upload_path is not None:
        upload_dir = get_settings().upload_dir.resolve()
        # Only ever remove files inside the upload directory.
        if upload_path.resolve().is_relative_to(upload_dir):
            upload_path.unlink(missing_ok=True)
    return found
