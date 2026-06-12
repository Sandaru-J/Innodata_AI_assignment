from src.span_matching import resolve_original_span


def test_resolve_original_span_exact_match():
    assert resolve_original_span("My name is john.", "john") == "john"


def test_resolve_original_span_case_insensitive():
    paragraph = "The Biden administration issued an order."
    assert resolve_original_span(paragraph, "the Biden administration") == "The Biden administration"


def test_resolve_original_span_without_space():
    paragraph = "The committee will convene at 3:30PM to discuss."
    assert resolve_original_span(paragraph, "3:30 PM") == "3:30PM"
