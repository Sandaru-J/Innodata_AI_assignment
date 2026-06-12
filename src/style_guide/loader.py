from pathlib import Path

from docx import Document

from src.models import DocxParagraph

HEADING_STYLE_HINTS = ("Heading", "Head", "Title")


def _is_heading(paragraph) -> bool:
    style_name = paragraph.style.name if paragraph.style else ""
    if any(hint in style_name for hint in HEADING_STYLE_HINTS):
        return True

    text = paragraph.text.strip()
    if not text:
        return False

    if paragraph.runs and all(run.bold for run in paragraph.runs if run.text.strip()):
        if len(text) < 80 and text == text.title():
            return True

    return False


def load_docx_paragraphs(style_guide_path: Path) -> list[DocxParagraph]:
    document = Document(str(style_guide_path))
    paragraphs: list[DocxParagraph] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        paragraphs.append(
            DocxParagraph(
                text=text,
                is_heading=_is_heading(paragraph),
            )
        )
    return paragraphs


def load_docx_full_text(style_guide_path: Path) -> str:
    paragraphs = load_docx_paragraphs(style_guide_path)
    return "\n\n".join(item.text for item in paragraphs)
