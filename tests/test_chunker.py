from pathlib import Path

from src.kb.chunker import chunk_style_guide

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_chunk_style_guide_produces_sections():
    chunks = chunk_style_guide(PROJECT_ROOT / "Style Guide.docx")
    assert chunks
    sections = {chunk.section for chunk in chunks}
    assert any("Date" in section for section in sections)
    assert all(chunk.text.strip() for chunk in chunks)
    assert all(chunk.id for chunk in chunks)
