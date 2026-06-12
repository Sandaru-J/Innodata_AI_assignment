import re
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from src.injector import inject_errors
from src.models import ProofreadError

ERROR_ELEMENT_PATTERN = re.compile(
    r'<error type="([^"]+)" correction="([^"]+)"(?: reason="([^"]+)")?>(.*?)</error>',
    re.DOTALL,
)


@dataclass
class ParagraphNode:
    element: etree._Element
    text: str
    index: int


def populate_paragraph_element(element: etree._Element, annotated: str) -> None:
    for child in list(element):
        element.remove(child)
    element.text = None

    if "<error " not in annotated:
        element.text = annotated
        return

    matches = list(ERROR_ELEMENT_PATTERN.finditer(annotated))
    if not matches:
        element.text = annotated
        return

    cursor = 0
    element.text = None
    last_error: etree._Element | None = None

    for match in matches:
        prefix = annotated[cursor : match.start()]
        if prefix:
            if last_error is None:
                element.text = (element.text or "") + prefix
            else:
                last_error.tail = (last_error.tail or "") + prefix

        error_element = etree.SubElement(element, "error")
        error_element.set("type", match.group(1))
        error_element.set("correction", match.group(2))
        if match.group(3):
            error_element.set("reason", match.group(3))
        error_element.text = match.group(4)
        last_error = error_element
        cursor = match.end()

    suffix = annotated[cursor:]
    if suffix:
        if last_error is None:
            element.text = (element.text or "") + suffix
        else:
            last_error.tail = (last_error.tail or "") + suffix


class XMLHandler:
    def __init__(self, input_path: Path) -> None:
        self.input_path = input_path
        self.parser = etree.XMLParser(remove_blank_text=False, strip_cdata=False)
        self.tree = etree.parse(str(input_path), self.parser)
        self.root = self.tree.getroot()
        self.paragraphs = self._extract_paragraphs()

    def _extract_paragraphs(self) -> list[ParagraphNode]:
        paragraphs: list[ParagraphNode] = []
        for index, element in enumerate(self.root.xpath(".//p")):
            text = "".join(element.itertext())
            paragraphs.append(ParagraphNode(element=element, text=text, index=index))
        return paragraphs

    def extract_paragraphs(self) -> list[ParagraphNode]:
        return self.paragraphs

    def apply_corrections(self, corrections: dict[int, list[ProofreadError]]) -> int:
        changed = 0
        for paragraph in self.paragraphs:
            errors = corrections.get(paragraph.index, [])
            if not errors:
                continue

            try:
                annotated = inject_errors(paragraph.text, errors)
            except ValueError:
                continue

            if annotated == paragraph.text:
                continue

            populate_paragraph_element(paragraph.element, annotated)
            changed += 1
        return changed

    def output_path(self) -> Path:
        return self.input_path.with_name(f"{self.input_path.stem}.corrected.xml")

    def write(self, output_path: Path | None = None) -> Path:
        destination = output_path or self.output_path()
        self.tree.write(
            str(destination),
            encoding="UTF-8",
            xml_declaration=True,
            pretty_print=False,
        )
        return destination
