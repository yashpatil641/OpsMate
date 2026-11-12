import uuid

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_project_member
from app.auth.permissions import ProjectContext
from app.core.config import Settings, get_settings
from app.db.models import Document
from app.db.session import get_db
from app.schemas.document import DocumentResponse
from app.services.documents_svc import (
    delete_document_service,
    get_document_service,
    list_documents_service,
    upload_and_index_document_service,
)

router = APIRouter(prefix="/projects/{project_id}/documents", tags=["documents"])


def _to_doc_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        project_id=doc.project_id,
        filename=doc.filename,
        content_type=doc.content_type,
        file_size_bytes=doc.file_size_bytes,
        status=doc.status,
        error_message=doc.error_message,
        chunk_count=doc.chunk_count,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.get("", response_model=list[DocumentResponse])
async def list_documents(
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentResponse]:
    docs = await list_documents_service(ctx, db)
    return [_to_doc_response(d) for d in docs]


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentResponse:
    raw_bytes = await file.read()
    doc = await upload_and_index_document_service(
        ctx,
        db,
        filename=file.filename or "runbook.txt",
        content_type=file.content_type or "text/plain",
        raw_bytes=raw_bytes,
        settings=settings,
    )
    return _to_doc_response(doc)


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: uuid.UUID,
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
) -> DocumentResponse:
    doc = await get_document_service(ctx, db, document_id)
    return _to_doc_response(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await delete_document_service(ctx, db, document_id)
