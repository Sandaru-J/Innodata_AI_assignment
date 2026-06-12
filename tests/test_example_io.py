from pathlib import Path

from lxml import etree

from src.models import ErrorType, ProofreadError
from src.xml_handler import XMLHandler, populate_paragraph_element


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_example_clean_paragraph_unchanged():
    handler = XMLHandler(PROJECT_ROOT / "example_input.xml")
    paragraphs = handler.extract_paragraphs()
    assert len(paragraphs) == 4

    clean_index = 3
    corrections = {
        clean_index: [],
    }
    changed = handler.apply_corrections(corrections)
    assert changed == 0

    output_path = handler.write(PROJECT_ROOT / "tests" / "_tmp_example_output.xml")
    output_tree = etree.parse(str(output_path))
    output_paragraphs = output_tree.getroot().xpath(".//p")
    original_text = "".join(output_paragraphs[clean_index].itertext())
    assert original_text == paragraphs[clean_index].text
    output_path.unlink(missing_ok=True)


def test_populate_paragraph_element_creates_error_nodes():
    element = etree.Element("p")
    annotated = (
        'The firm reported approximately '
        '<error type="styleguide" correction="$2 million" reason="Spell out million.">'
        "$2,000,000"
        "</error> in revenue."
    )
    populate_paragraph_element(element, annotated)
    errors = element.findall("error")
    assert len(errors) == 1
    assert errors[0].get("type") == "styleguide"
    assert errors[0].text == "$2,000,000"


def test_inject_example_errors_structure():
    handler = XMLHandler(PROJECT_ROOT / "example_input.xml")
    paragraphs = handler.extract_paragraphs()
    first = paragraphs[0]
    errors = [
        ProofreadError(
            original="committe",
            type=ErrorType.spelling,
            correction="committee",
            reason="Misspelling.",
        )
    ]
    corrections = {0: errors}
    handler.apply_corrections(corrections)
    output_path = handler.write(PROJECT_ROOT / "tests" / "_tmp_example_partial.xml")
    tree = etree.parse(str(output_path))
    error_nodes = tree.getroot().xpath(".//p[1]/error")
    assert len(error_nodes) >= 1
    assert error_nodes[0].get("type") == "spelling"
    output_path.unlink(missing_ok=True)
