import re

from src.models import ProofreadError

QUOTE_NORMALIZATION = str.maketrans({
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u00a0": " ",
})


def normalize_for_match(text: str) -> str:
    text = text.translate(QUOTE_NORMALIZATION)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def resolve_original_span(paragraph_text: str, original: str) -> str | None:
    if original in paragraph_text:
        return original

    lowered = paragraph_text.lower()
    target = original.lower()
    start = lowered.find(target)
    if start != -1:
        return paragraph_text[start : start + len(original)]

    normalized_paragraph = normalize_for_match(paragraph_text)
    normalized_original = normalize_for_match(original)
    if not normalized_original:
        return None

    if normalized_original in normalized_paragraph:
        start = normalized_paragraph.index(normalized_original)
        end = start + len(normalized_original)
        return _map_normalized_span(paragraph_text, normalized_paragraph, start, end)

    collapsed_paragraph = normalized_paragraph.replace(" ", "")
    collapsed_original = normalized_original.replace(" ", "")
    if collapsed_original and collapsed_original in collapsed_paragraph:
        start = collapsed_paragraph.index(collapsed_original)
        end = start + len(collapsed_original)
        return _map_collapsed_span(paragraph_text, start, end)

    return None


def _map_normalized_span(
    original_text: str,
    normalized_text: str,
    start: int,
    end: int,
) -> str | None:
    original_index = 0
    normalized_index = 0
    span_start: int | None = None
    span_end: int | None = None

    while original_index < len(original_text) and normalized_index <= end:
        if normalized_index == start:
            span_start = original_index
        if normalized_index == end and span_start is not None:
            span_end = original_index
            break

        if original_text[original_index].isspace():
            while original_index < len(original_text) and original_text[original_index].isspace():
                original_index += 1
            if normalized_index < len(normalized_text) and normalized_text[normalized_index] == " ":
                normalized_index += 1
            continue

        original_char = original_text[original_index].translate(QUOTE_NORMALIZATION)
        if normalized_index < len(normalized_text) and original_char == normalized_text[normalized_index]:
            original_index += 1
            normalized_index += 1
            continue

        original_index += 1

    if span_start is not None and span_end is not None:
        return original_text[span_start:span_end]
    return None


def _map_collapsed_span(original_text: str, start: int, end: int) -> str | None:
    non_space_chars: list[tuple[int, str]] = []
    for index, char in enumerate(original_text):
        if not char.isspace():
            non_space_chars.append((index, char))

    if end > len(non_space_chars):
        return None

    span_start = non_space_chars[start][0]
    span_end = non_space_chars[end - 1][0] + 1
    return original_text[span_start:span_end]


def validate_errors(
    paragraph_text: str,
    errors: list[ProofreadError],
    strict: bool,
) -> tuple[list[ProofreadError], int]:
    validated: list[ProofreadError] = []
    dropped = 0

    for error in errors:
        resolved = resolve_original_span(paragraph_text, error.original)
        if resolved is None:
            dropped += 1
            if strict:
                raise ValueError(f"Invalid span from model: {error.original!r}")
            continue
        if resolved != error.original:
            error = error.model_copy(update={"original": resolved})
        validated.append(error)

    return validated, dropped


def assign_batch_errors(
    items: list[tuple[int, str, str]],
    batch_errors: list[tuple[int, list[ProofreadError]]],
    strict: bool,
) -> tuple[dict[int, list[ProofreadError]], int]:
    paragraph_map = {index: text for index, text, _ in items}
    output: dict[int, list[ProofreadError]] = {index: [] for index in paragraph_map}
    seen: dict[int, set[tuple[str, str]]] = {index: set() for index in paragraph_map}
    dropped = 0

    candidates: list[tuple[int, ProofreadError]] = []
    for paragraph_index, errors in batch_errors:
        for error in errors:
            candidates.append((paragraph_index, error))

    for preferred_index, error in candidates:
        assigned = False
        search_order = [preferred_index] + [
            index for index in paragraph_map if index != preferred_index
        ]
        for index in search_order:
            validated, _ = validate_errors(paragraph_map[index], [error], strict=False)
            if not validated:
                continue
            resolved_error = validated[0]
            key = (resolved_error.original, resolved_error.type.value)
            if key in seen[index]:
                assigned = True
                break
            seen[index].add(key)
            output[index].append(resolved_error)
            assigned = True
            break

        if not assigned:
            dropped += 1
            if strict:
                raise ValueError(f"Invalid span from model: {error.original!r}")

    return output, dropped
