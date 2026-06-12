import re
from pathlib import Path

from src.models import StyleGuideChunk
from src.style_guide.loader import load_docx_paragraphs

MAX_CHUNK_CHARS = 3200


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return slug or "section"


def _append_chunk(
    chunks: list[StyleGuideChunk],
    section: str,
    lines: list[str],
    part_index: int = 0,
) -> None:
    body = "\n".join(lines).strip()
    if not body:
        return
    section_slug = _slugify(section)
    chunks.append(
        StyleGuideChunk(
            id=f"{section_slug}_{part_index}_{len(chunks)}",
            text=f"{section}\n{body}",
            section=section,
            chunk_index=part_index,
        )
    )


def _flush_section(
    chunks: list[StyleGuideChunk],
    section: str,
    lines: list[str],
) -> None:
    if not lines:
        return

    body = "\n".join(lines).strip()
    if not body:
        return

    if len(body) <= MAX_CHUNK_CHARS:
        _append_chunk(chunks, section, lines)
        return

    part_lines: list[str] = []
    part_index = 0
    for line in lines:
        candidate = "\n".join(part_lines + [line])
        if part_lines and len(candidate) > MAX_CHUNK_CHARS:
            _append_chunk(chunks, section, part_lines, part_index)
            part_index += 1
            part_lines = [line]
        else:
            part_lines.append(line)
    if part_lines:
        _append_chunk(chunks, section, part_lines, part_index)


def _chunk_by_headings(paragraphs) -> list[StyleGuideChunk]:
    chunks: list[StyleGuideChunk] = []
    current_section = "General"
    current_lines: list[str] = []

    for paragraph in paragraphs:
        if paragraph.is_heading:
            _flush_section(chunks, current_section, current_lines)
            current_section = paragraph.text
            current_lines = []
            continue
        current_lines.append(paragraph.text)

    _flush_section(chunks, current_section, current_lines)
    return chunks


def _chunk_by_size(paragraphs) -> list[StyleGuideChunk]:
    chunks: list[StyleGuideChunk] = []
    current_lines: list[str] = []
    section_index = 0

    for paragraph in paragraphs:
        candidate = "\n".join(current_lines + [paragraph.text])
        if current_lines and len(candidate) > MAX_CHUNK_CHARS:
            _append_chunk(
                chunks,
                f"Section {section_index + 1}",
                current_lines,
            )
            section_index += 1
            current_lines = [paragraph.text]
        else:
            current_lines.append(paragraph.text)

    if current_lines:
        _append_chunk(chunks, f"Section {section_index + 1}", current_lines)
    return chunks


def chunk_style_guide(style_guide_path: Path) -> list[StyleGuideChunk]:
    paragraphs = load_docx_paragraphs(style_guide_path)
    if not paragraphs:
        return []

    if any(paragraph.is_heading for paragraph in paragraphs):
        chunks = _chunk_by_headings(paragraphs)
    else:
        chunks = _chunk_by_size(paragraphs)

    return chunks
