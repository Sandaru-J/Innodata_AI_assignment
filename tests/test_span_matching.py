from src.models import ErrorType, ProofreadError
from src.span_matching import assign_batch_errors


def test_assign_batch_errors_redistributes_wrong_index():
    items = [
        (0, "The Biden administration issued an order.", "rules"),
        (1, "Data under HIPPA guidelines applies here.", "rules"),
    ]
    batch_errors = [
        (
            0,
            [
                ProofreadError(
                    original="HIPPA",
                    type=ErrorType.spelling,
                    correction="HIPAA",
                    reason="Use HIPAA.",
                )
            ],
        )
    ]
    output, dropped = assign_batch_errors(items, batch_errors, strict=False)
    assert dropped == 0
    assert len(output[1]) == 1
    assert output[1][0].original == "HIPPA"
    assert output[0] == []
