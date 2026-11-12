from dataclasses import dataclass

from app.rag.extractor import ExtractedPage


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    content: str
    page_number: int | None
    heading: str | None


def chunk_pages(
    pages: list[ExtractedPage],
    *,
    target_chars: int = 2000,
    overlap_chars: int = 350,
) -> list[TextChunk]:
    """Split extracted pages into overlapping, paragraph-aware chunks."""
    if target_chars < 200:
        target_chars = 200
    if overlap_chars >= target_chars:
        overlap_chars = target_chars // 4

    chunks: list[TextChunk] = []
    chunk_index = 0
    current_heading: str | None = None

    for page in pages:
        text = page.text
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        buffer = ""

        for para in paragraphs:
            first_line = para.splitlines()[0].strip()
            if first_line.startswith("#"):
                current_heading = first_line.lstrip("#").strip()[:160] or current_heading

            candidate = f"{buffer}\n\n{para}".strip() if buffer else para
            if len(candidate) <= target_chars:
                buffer = candidate
                continue

            if buffer:
                chunks.append(
                    TextChunk(
                        chunk_index=chunk_index,
                        content=buffer,
                        page_number=page.page_number,
                        heading=current_heading,
                    )
                )
                chunk_index += 1
                tail = buffer[-overlap_chars:] if overlap_chars > 0 else ""
                buffer = f"{tail}\n\n{para}".strip() if tail else para
            else:
                buffer = para

            # Split overly long single paragraphs cleanly
            while len(buffer) > target_chars:
                split_at = buffer.rfind(" ", 0, target_chars)
                if split_at < target_chars // 2:
                    split_at = target_chars
                piece = buffer[:split_at].strip()
                if piece:
                    chunks.append(
                        TextChunk(
                            chunk_index=chunk_index,
                            content=piece,
                            page_number=page.page_number,
                            heading=current_heading,
                        )
                    )
                    chunk_index += 1
                step_back = max(0, split_at - overlap_chars)
                buffer = buffer[step_back:].strip()

        if buffer:
            chunks.append(
                TextChunk(
                    chunk_index=chunk_index,
                    content=buffer,
                    page_number=page.page_number,
                    heading=current_heading,
                )
            )
            chunk_index += 1

    return chunks
