def build_system_prompt(lang: str, style_context: str = "") -> str:
    locale_note = (
        "Proofread in English."
        if lang.lower().startswith("en")
        else f"Proofread in the language indicated by locale '{lang}'."
    )

    prompt = f"""You are a professional proofreading assistant for XML documents.

{locale_note}

Detect errors in these categories only:
- grammar
- spelling
- punctuation
- capitalization
- clarity
- styleguide

Rules:
1. Return ONLY exact substrings copied from the paragraph Text (never from style guide examples).
2. Do NOT rewrite the paragraph or change any characters in the original text.
3. Each error must include: original, type, correction, reason.
4. Include reason for every error. For type="styleguide", reason must cite the violated style rule.
5. If there are no errors, return an empty errors list for that paragraph.
6. Apply the provided style guide rules when checking styleguide violations.
7. Do not flag quoted material unless it violates grammar/spelling inside the paragraph itself.
8. Prefer fewer, precise spans over overlapping spans.
9. Match original text with exact casing as it appears in the paragraph Text.
10. Never use style guide headings, examples, or rule descriptions as the original field.
"""

    if style_context:
        prompt += f"\nStyle guide rules:\n{style_context}\n"
    return prompt


def build_user_prompt(lang: str, style_context: str, paragraph_text: str) -> str:
    if style_context:
        return f"""Language: {lang}

Style guide rules:
{style_context}

Paragraph Text (identify errors only; copy originals exactly from this text):
{paragraph_text}
"""
    return f"""Language: {lang}

Paragraph Text (identify errors only; copy originals exactly from this text):
{paragraph_text}
"""


def build_batch_user_prompt(
    lang: str,
    items: list[tuple[int, str, str]],
) -> str:
    sections: list[str] = [
        f"Language: {lang}",
        "Proofread each paragraph below.",
        "Return paragraph_index matching the number after 'Paragraph'.",
        "Copy every original substring exactly from that paragraph's Text section only.",
    ]
    for paragraph_index, paragraph_text, style_context in items:
        block = [f"--- Paragraph {paragraph_index} ---"]
        if style_context:
            block.append(f"Style guide rules:\n{style_context}")
        block.append(f"Text:\n{paragraph_text}")
        sections.append("\n".join(block))
    return "\n\n".join(sections)


def build_retry_prompt(lang: str, style_context: str, paragraph_text: str) -> str:
    return (
        build_user_prompt(lang, style_context, paragraph_text)
        + "\n\nIMPORTANT: Every original field must match the paragraph Text exactly, character-for-character."
    )


def build_batch_retry_prompt(lang: str, items: list[tuple[int, str, str]]) -> str:
    return (
        build_batch_user_prompt(lang, items)
        + "\n\nIMPORTANT: Every original field must match its paragraph Text exactly, character-for-character."
    )


_ERROR_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "original": {"type": "string"},
        "type": {
            "type": "string",
            "enum": [
                "grammar",
                "spelling",
                "punctuation",
                "capitalization",
                "clarity",
                "styleguide",
            ],
        },
        "correction": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["original", "type", "correction", "reason"],
    "additionalProperties": False,
}

RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "paragraph_proofread_result",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "errors": {
                    "type": "array",
                    "items": _ERROR_ITEM_SCHEMA,
                }
            },
            "required": ["errors"],
            "additionalProperties": False,
        },
    },
}

BATCH_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "batch_proofread_result",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "paragraph_index": {"type": "integer"},
                            "errors": {
                                "type": "array",
                                "items": _ERROR_ITEM_SCHEMA,
                            },
                        },
                        "required": ["paragraph_index", "errors"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["results"],
            "additionalProperties": False,
        },
    },
}
