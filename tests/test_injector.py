from src.models import ErrorType, ProofreadError
from src.injector import inject_errors, strip_error_tags, verify_length_invariant


def test_inject_single_error():
    paragraph = "My name is john."
    errors = [
        ProofreadError(
            original="john",
            type=ErrorType.capitalization,
            correction="John",
            reason="Proper nouns should be capitalized.",
        )
    ]
    result = inject_errors(paragraph, errors)
    assert '<error type="capitalization" correction="John"' in result
    assert ">john</error>" in result
    assert verify_length_invariant(paragraph, result)


def test_no_errors_returns_original():
    paragraph = "The quarterly report was submitted on time."
    assert inject_errors(paragraph, []) == paragraph


def test_xml_attribute_escaping():
    paragraph = 'Use "quotes" & symbols.'
    errors = [
        ProofreadError(
            original='"quotes"',
            type=ErrorType.punctuation,
            correction="'quotes'",
            reason="Prefer single quotes.",
        )
    ]
    result = inject_errors(paragraph, errors)
    assert "correction=\"'quotes'\"" in result or "correction=\"&#39;quotes&#39;\"" in result
    assert verify_length_invariant(paragraph, result)


def test_overlapping_spans_prefers_longer_match():
    paragraph = "publicly-owned"
    errors = [
        ProofreadError(
            original="publicly",
            type=ErrorType.styleguide,
            correction="publicly",
            reason="Test",
        ),
        ProofreadError(
            original="publicly-owned",
            type=ErrorType.styleguide,
            correction="publicly owned",
            reason="Do not hyphenate ly adverbs.",
        ),
    ]
    result = inject_errors(paragraph, errors)
    assert result.count("<error") == 1
    assert verify_length_invariant(paragraph, result)


def test_strip_error_tags_restores_original():
    paragraph = "My name is john."
    errors = [
        ProofreadError(
            original="john",
            type=ErrorType.capitalization,
            correction="John",
            reason="Capitalize proper nouns.",
        )
    ]
    annotated = inject_errors(paragraph, errors)
    assert strip_error_tags(annotated) == paragraph
