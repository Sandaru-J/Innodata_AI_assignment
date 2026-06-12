from pathlib import Path

from lxml import etree

from src.models import ErrorType, ProofreadError
from src.xml_handler import XMLHandler


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "edge_case_input.xml"


def _write_tmp(handler: XMLHandler, name: str) -> Path:
    output_path = PROJECT_ROOT / "tests" / f"_tmp_{name}.xml"
    handler.write(output_path)
    return output_path


def test_extracts_all_paragraphs_including_nested():
    handler = XMLHandler(FIXTURE)
    paragraphs = handler.extract_paragraphs()

    assert len(paragraphs) == 6
    assert "Price < $100" in paragraphs[0].text
    assert "Outer wrapper before" in paragraphs[1].text
    assert "Inner nested paragraph" in paragraphs[1].text
    assert paragraphs[2].text.strip() == "Inner nested paragraph with plain text."
    assert "misspeling" in paragraphs[3].text
    assert "bold" in paragraphs[4].text and "italic" in paragraphs[4].text


def test_cdata_paragraph_round_trips_when_unchanged():
    handler = XMLHandler(FIXTURE)
    output_path = _write_tmp(handler, "edge_cdata")
    try:
        content = output_path.read_text(encoding="utf-8")
        assert "<![CDATA[Price < $100 & \"free\" shipping applies.]]>" in content

        tree = etree.parse(str(output_path))
        cdata_paragraph = tree.getroot().xpath(".//p")[0]
        assert "".join(cdata_paragraph.itertext()) == "Price < $100 & \"free\" shipping applies."
    finally:
        output_path.unlink(missing_ok=True)


def test_nested_paragraphs_proofread_independently():
    handler = XMLHandler(FIXTURE)
    paragraphs = handler.extract_paragraphs()

    inner_index = 2
    corrections = {
        inner_index: [
            ProofreadError(
                original="plain",
                type=ErrorType.clarity,
                correction="plain",
                reason="Placeholder correction span for test.",
            )
        ]
    }
    handler.apply_corrections(corrections)
    output_path = _write_tmp(handler, "edge_nested")
    try:
        inner_p = paragraphs[inner_index].element
        inner_errors = inner_p.findall("error")
        assert len(inner_errors) == 1
        assert inner_errors[0].text == "plain"

        outer_p = paragraphs[1].element
        assert outer_p.findall("error") == []
        assert outer_p.find("p") is not None
    finally:
        output_path.unlink(missing_ok=True)


def test_blockquote_nested_paragraph_can_be_corrected():
    handler = XMLHandler(FIXTURE)
    paragraphs = handler.extract_paragraphs()
    blockquote_index = 3

    corrections = {
        blockquote_index: [
            ProofreadError(
                original="misspeling",
                type=ErrorType.spelling,
                correction="misspelling",
                reason="Misspelled word.",
            )
        ]
    }
    handler.apply_corrections(corrections)
    output_path = _write_tmp(handler, "edge_blockquote")
    try:
        tree = etree.parse(str(output_path))
        error_nodes = tree.getroot().xpath(".//blockquote//p/error")
        assert len(error_nodes) == 1
        assert error_nodes[0].get("type") == "spelling"
        assert error_nodes[0].text == "misspeling"
    finally:
        output_path.unlink(missing_ok=True)


def test_inline_markup_preserved_when_paragraph_unchanged():
    handler = XMLHandler(FIXTURE)
    output_path = _write_tmp(handler, "edge_inline_unchanged")
    try:
        tree = etree.parse(str(output_path))
        inline_p = tree.getroot().xpath(".//p[.//b]")[0]
        assert inline_p.find("b") is not None
        assert inline_p.find("b").text == "bold"
        assert inline_p.find("i") is not None
        assert inline_p.find("i").text == "italic"
    finally:
        output_path.unlink(missing_ok=True)


def test_inline_markup_dropped_when_paragraph_is_corrected():
    """Known limitation: correcting a <p> with inline children flattens markup."""
    handler = XMLHandler(FIXTURE)
    inline_index = 4

    corrections = {
        inline_index: [
            ProofreadError(
                original="bold",
                type=ErrorType.clarity,
                correction="bold",
                reason="Test injection on inline-markup paragraph.",
            )
        ]
    }
    handler.apply_corrections(corrections)
    output_path = _write_tmp(handler, "edge_inline_corrected")
    try:
        tree = etree.parse(str(output_path))
        inline_p = tree.getroot().xpath(".//p[.//error]")[-1]
        assert inline_p.find("b") is None
        assert inline_p.find("i") is None
        assert inline_p.find("error") is not None
        assert inline_p.find("error").text == "bold"
    finally:
        output_path.unlink(missing_ok=True)


def test_clean_paragraph_unchanged():
    handler = XMLHandler(FIXTURE)
    clean_index = 5
    assert handler.extract_paragraphs()[clean_index].text == "No errors in this clean paragraph."

    handler.apply_corrections({})
    output_path = _write_tmp(handler, "edge_clean")
    try:
        tree = etree.parse(str(output_path))
        paragraphs = tree.getroot().xpath(".//p")
        assert "".join(paragraphs[clean_index].itertext()) == "No errors in this clean paragraph."
    finally:
        output_path.unlink(missing_ok=True)
