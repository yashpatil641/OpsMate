import io
import re
from dataclasses import dataclass

from pypdf import PdfReader

from app.core.security import redact_secrets


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int | None
    text: str


class ExtractionError(ValueError):
    """Raised when a document cannot be safely parsed or exceeds text limits."""


def _normalize_text(text: str) -> str:
    # Normalize CRLF, strip trailing spaces per line, collapse excessive blank lines
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def extract_document_pages(
    *,
    filename: str,
    raw_bytes: bytes,
    max_chars: int,
) -> tuple[list[ExtractedPage], bool]:
    """Extract text pages from PDF, Markdown, or TXT and redact secrets.

    Returns (pages, found_secrets).
    """
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    pages: list[ExtractedPage] = []
    found_any_secret = False
    total_chars = 0

    if ext == "pdf":
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
        except Exception as exc:
            raise ExtractionError(f"Invalid or unreadable PDF file: {exc}") from exc

        for idx, page in enumerate(reader.pages, start=1):
            raw_text = page.extract_text() or ""
            cleaned = _normalize_text(raw_text)
            if not cleaned:
                continue
            redacted, found_secret = redact_secrets(cleaned)
            found_any_secret = found_any_secret or found_secret
            total_chars += len(redacted)
            if total_chars > max_chars:
                raise ExtractionError(
                    f"Extracted text exceeds maximum allowed limit ({max_chars} characters)."
                )
            pages.append(ExtractedPage(page_number=idx, text=redacted))
    elif ext in ("md", "txt"):
        decoded = raw_bytes.decode("utf-8", errors="replace")
        cleaned = _normalize_text(decoded)
        if cleaned:
            redacted, found_secret = redact_secrets(cleaned)
            found_any_secret = found_secret
            if len(redacted) > max_chars:
                raise ExtractionError(
                    f"Extracted text exceeds maximum allowed limit ({max_chars} characters)."
                )
            pages.append(ExtractedPage(page_number=None, text=redacted))
    else:
        raise ExtractionError(f"Unsupported file extension '.{ext}'. Allowed: .pdf, .md, .txt.")

    if not pages:
        raise ExtractionError("Document contains no extractable text.")

    return pages, found_any_secret
