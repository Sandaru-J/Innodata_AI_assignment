from src.models import ErrorType, ProofreadError
from src.injector import inject_errors, verify_length_invariant


def test_length_invariant_multiple_errors():
    paragraph = (
        "The committe has decided to postpone the meeting untill next wednesday, "
        "when all members will be availble to attend."
    )
    errors = [
        ProofreadError(
            original="committe",
            type=ErrorType.spelling,
            correction="committee",
            reason="Misspelled word.",
        ),
        ProofreadError(
            original="untill",
            type=ErrorType.spelling,
            correction="until",
            reason="Misspelled word.",
        ),
        ProofreadError(
            original="wednesday",
            type=ErrorType.capitalization,
            correction="Wednesday",
            reason="Capitalize days of the week.",
        ),
        ProofreadError(
            original="availble",
            type=ErrorType.spelling,
            correction="available",
            reason="Misspelled word.",
        ),
    ]
    result = inject_errors(paragraph, errors)
    assert verify_length_invariant(paragraph, result)
    assert result.count("<error") == 4
