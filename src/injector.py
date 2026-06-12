import logging
import re
from dataclasses import dataclass

from src.models import ProofreadError

logger = logging.getLogger(__name__)

ERROR_TAG_PATTERN = re.compile(r"<error\b[^>]*>|</error>")


@dataclass
class SpanMatch:
    start: int
    end: int
    error: ProofreadError


def escape_xml_attr(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def strip_error_tags(text: str) -> str:
    return ERROR_TAG_PATTERN.sub("", text)


def verify_length_invariant(original: str, annotated: str) -> bool:
    return strip_error_tags(annotated) == original


def _find_non_overlapping_spans(
    paragraph: str, errors: list[ProofreadError]
) -> list[SpanMatch]:
    candidates: list[SpanMatch] = []

    for error in errors:
        start = 0
        found = False
        while start <= len(paragraph):
            idx = paragraph.find(error.original, start)
            if idx == -1:
                break
            candidates.append(SpanMatch(idx, idx + len(error.original), error))
            found = True
            start = idx + 1
        if not found:
            logger.warning("Skipping error span not found in paragraph: %r", error.original)

    candidates.sort(key=lambda item: (-len(item.error.original), item.start))

    selected: list[SpanMatch] = []
    for candidate in candidates:
        if any(not (candidate.end <= span.start or candidate.start >= span.end) for span in selected):
            logger.warning(
                "Skipping overlapping error span: %r",
                candidate.error.original,
            )
            continue
        selected.append(candidate)

    selected.sort(key=lambda item: item.start, reverse=True)
    return selected


def build_error_tag(error: ProofreadError) -> str:
    attrs = [
        f'type="{escape_xml_attr(error.type.value)}"',
        f'correction="{escape_xml_attr(error.correction)}"',
    ]
    if error.reason.strip():
        attrs.append(f'reason="{escape_xml_attr(error.reason)}"')
    attr_str = " ".join(attrs)
    return f"<error {attr_str}>{error.original}</error>"


def inject_errors(paragraph: str, errors: list[ProofreadError]) -> str:
    if not errors:
        return paragraph

    deduped: list[ProofreadError] = []
    seen: set[tuple[str, str, str]] = set()
    for error in errors:
        key = (error.original, error.type.value, error.correction)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(error)

    spans = _find_non_overlapping_spans(paragraph, deduped)
    if not spans:
        return paragraph

    result = paragraph
    for span in spans:
        tag = build_error_tag(span.error)
        result = result[: span.start] + tag + result[span.end :]

    if not verify_length_invariant(paragraph, result):
        raise ValueError("Length invariant violated after error injection")

    return result
