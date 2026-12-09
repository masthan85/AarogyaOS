import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from starlette.concurrency import run_in_threadpool

from app.core.context import Principal
from app.core.deps import TenantDb, require
from app.core.errors import AppError
from app.modules.documents import service
from app.modules.documents.extractor import ACCEPTED_TYPES, extractor_from_settings
from app.modules.documents.schemas import DocumentImportOut, ReviewIn

router = APIRouter(tags=["documents"])
Importer = Annotated[Principal, Depends(require("document:import"))]

# The first bytes of each accepted kind of file, so a mislabelled upload is refused before reading.
SIGNATURES = {
    "application/pdf": (b"%PDF-",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
}


class BadDocument(AppError):
    status_code = 415
    code = "unsupported_document"


@router.post(
    "/patients/{patient_id}/document-imports",
    response_model=DocumentImportOut,
    status_code=201,
    summary="Read an outside report into a proposal for review",
)
async def upload(
    patient_id: uuid.UUID,
    request: Request,
    db: TenantDb,
    principal: Importer,
    content_type: Annotated[str, Header()] = "",
) -> DocumentImportOut:
    """Send the file itself as the request body, with its Content-Type: a PDF, JPEG or PNG. The
    file is not kept: only what is read from it."""
    mime = content_type.split(";")[0].strip().lower()
    if mime not in ACCEPTED_TYPES:
        raise BadDocument("Send a PDF, JPEG or PNG file.")
    data = await request.body()
    if len(data) < 100 or not data.startswith(SIGNATURES[mime]):
        raise BadDocument("The file is empty or is not the kind it says it is.")
    settings = request.app.state.settings
    imp = await run_in_threadpool(
        service.create_import,
        db,
        principal,
        settings,
        extractor_from_settings(settings),
        patient_id,
        data,
        mime,
    )
    return DocumentImportOut.model_validate(imp)


@router.get("/patients/{patient_id}/document-imports", response_model=list[DocumentImportOut])
def list_imports(patient_id: uuid.UUID, db: TenantDb, _: Importer) -> list[DocumentImportOut]:
    return [DocumentImportOut.model_validate(i) for i in service.list_for_patient(db, patient_id)]


@router.get("/document-imports/{import_id}", response_model=DocumentImportOut)
def get_import(import_id: uuid.UUID, db: TenantDb, _: Importer) -> DocumentImportOut:
    return DocumentImportOut.model_validate(service.get_import(db, import_id))


@router.post("/document-imports/{import_id}/review", response_model=DocumentImportOut)
def review(
    import_id: uuid.UUID, body: ReviewIn, db: TenantDb, principal: Importer
) -> DocumentImportOut:
    """File the accepted items in the chart; the rest are left out. Nothing is filed otherwise."""
    imp = service.review(db, principal, import_id, body.accept, body.patient_confirmed)
    return DocumentImportOut.model_validate(imp)


@router.post("/document-imports/{import_id}/discard", response_model=DocumentImportOut)
def discard(import_id: uuid.UUID, db: TenantDb, principal: Importer) -> DocumentImportOut:
    return DocumentImportOut.model_validate(service.discard(db, principal, import_id))
