import math
import uuid
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import ProjectContext
from app.core.config import Settings
from app.db.base import utcnow
from app.db.models import Document, DocumentChunk
from app.providers.embeddings import EmbeddingConfigError, EmbeddingProvider, get_embedding_provider
from app.rag.chunker import chunk_pages
from app.rag.extractor import ExtractionError, extract_document_pages
from app.schemas.document import DocumentChunkResult

ALLOWED_EXTENSIONS = {"pdf", "md", "txt"}
ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "text/markdown",
    "text/x-markdown",
    "text/plain",
    "application/octet-stream",  # some browsers/curl omit explicit MIME for .md
}


def _safe_display_filename(filename: str) -> str:
    base = Path(filename or "runbook.txt").name.strip()
    return (base[:200] or "runbook.txt")


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


async def list_documents_service(ctx: ProjectContext, db: AsyncSession) -> list[Document]:
    stmt = (
        select(Document)
        .where(Document.project_id == ctx.project_id)
        .order_by(desc(Document.created_at))
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_document_service(
    ctx: ProjectContext, db: AsyncSession, document_id: uuid.UUID
) -> Document:
    doc = (
        await db.execute(
            select(Document).where(
                Document.id == document_id, Document.project_id == ctx.project_id
            )
        )
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


async def delete_document_service(
    ctx: ProjectContext, db: AsyncSession, document_id: uuid.UUID
) -> None:
    doc = await get_document_service(ctx, db, document_id)
    storage_file = Path(doc.storage_path)
    await db.delete(doc)
    await db.commit()
    try:
        if storage_file.exists() and storage_file.is_file():
            storage_file.unlink()
    except OSError:
        pass


async def upload_and_index_document_service(
    ctx: ProjectContext,
    db: AsyncSession,
    *,
    filename: str,
    content_type: str,
    raw_bytes: bytes,
    settings: Settings,
    embedding_provider: EmbeddingProvider | None = None,
) -> Document:
    safe_name = _safe_display_filename(filename)
    ext = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Allowed extensions: .pdf, .md, .txt.",
        )

    clean_ct = (content_type or "text/plain").split(";")[0].strip().lower()
    if clean_ct not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{clean_ct}'.",
        )

    if len(raw_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(raw_bytes) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size ({settings.max_upload_size_bytes} bytes).",
        )

    # Randomized storage path — never use user filename on disk
    project_upload_dir = settings.upload_path / str(ctx.project_id)
    project_upload_dir.mkdir(parents=True, exist_ok=True)
    storage_path = project_upload_dir / f"{uuid.uuid4().hex}.{ext}"
    storage_path.write_bytes(raw_bytes)

    doc = Document(
        project_id=ctx.project_id,
        uploaded_by_user_id=ctx.user_id,
        filename=safe_name,
        content_type=clean_ct,
        storage_path=str(storage_path),
        file_size_bytes=len(raw_bytes),
        status="processing",
        chunk_count=0,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    try:
        pages, found_secret = extract_document_pages(
            filename=safe_name,
            raw_bytes=raw_bytes,
            max_chars=settings.max_extracted_text_chars,
        )
        chunks = chunk_pages(
            pages,
            target_chars=settings.chunk_target_chars,
            overlap_chars=settings.chunk_overlap_chars,
        )
        if not chunks:
            raise ExtractionError("No chunks produced from document text.")

        provider = embedding_provider or get_embedding_provider(settings)
        vectors = await provider.embed_texts([c.content for c in chunks])

        for chunk, vec in zip(chunks, vectors, strict=True):
            db.add(
                DocumentChunk(
                    project_id=ctx.project_id,
                    document_id=doc.id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    page_number=chunk.page_number,
                    chunk_metadata={
                        "heading": chunk.heading,
                        "secrets_redacted": found_secret,
                    },
                    embedding=vec,
                )
            )

        doc.status = "ready"
        doc.chunk_count = len(chunks)
        doc.error_message = (
            "Secret-like patterns were detected and redacted prior to indexing."
            if found_secret
            else None
        )
        doc.updated_at = utcnow()
        await db.commit()
        await db.refresh(doc)
        return doc
    except (ExtractionError, EmbeddingConfigError) as exc:
        doc.status = "failed"
        doc.error_message = str(exc)[:1000]
        doc.updated_at = utcnow()
        await db.commit()
        await db.refresh(doc)
        return doc
    except Exception as exc:
        doc.status = "failed"
        doc.error_message = f"Document indexing failed: {type(exc).__name__}"
        doc.updated_at = utcnow()
        await db.commit()
        await db.refresh(doc)
        return doc


async def search_runbooks_service(
    ctx: ProjectContext,
    db: AsyncSession,
    *,
    query: str,
    service_hint: str | None = None,
    top_k: int = 5,
    settings: Settings,
    embedding_provider: EmbeddingProvider | None = None,
) -> list[DocumentChunkResult]:
    """Retrieve project-scoped document chunks matching the query."""
    clean_query = query.strip()
    if not clean_query:
        return []

    bounded_k = max(1, min(top_k, 10))
    provider = embedding_provider or get_embedding_provider(settings)
    query_text = f"{service_hint.strip()} {clean_query}" if service_hint else clean_query
    query_vec = await provider.embed_query(query_text)

    dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"

    if dialect_name == "postgresql":
        distance_expr = DocumentChunk.embedding.cosine_distance(query_vec).label("distance")
        stmt = (
            select(DocumentChunk, Document.filename, distance_expr)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.project_id == ctx.project_id,
                Document.project_id == ctx.project_id,
                Document.status == "ready",
            )
            .order_by(distance_expr.asc())
            .limit(bounded_k * 2)
        )
        rows = (await db.execute(stmt)).all()
        scored = [
            (
                chunk,
                filename,
                max(0.0, 1.0 - float(distance)),
            )
            for chunk, filename, distance in rows
        ]
    else:
        stmt = (
            select(DocumentChunk, Document.filename)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.project_id == ctx.project_id,
                Document.project_id == ctx.project_id,
                Document.status == "ready",
            )
        )
        rows = (await db.execute(stmt)).all()
        scored = [
            (chunk, filename, _cosine_similarity(query_vec, chunk.embedding))
            for chunk, filename in rows
        ]

    # Small optional relevance boost if service_hint appears in document name or chunk text
    if service_hint and service_hint.strip():
        hint = service_hint.strip().lower()
        boosted = []
        for chunk, filename, score in scored:
            bonus = 0.05 if (hint in filename.lower() or hint in chunk.content.lower()) else 0.0
            boosted.append((chunk, filename, min(1.0, score + bonus)))
        scored = boosted

    scored.sort(key=lambda item: item[2], reverse=True)
    top = scored[:bounded_k]

    return [
        DocumentChunkResult(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_name=filename,
            page_number=chunk.page_number,
            chunk_index=chunk.chunk_index,
            content=chunk.content[:2200],
            score=round(float(score), 4),
        )
        for chunk, filename, score in top
    ]
