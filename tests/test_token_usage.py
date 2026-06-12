from src.token_usage import TokenUsage, calculate_cost_usd


def test_calculate_cost_usd():
    usage = TokenUsage(
        chat_input_tokens=1_000_000,
        chat_output_tokens=100_000,
        embedding_tokens=50_000,
    )
    input_cost, cached_cost, output_cost, embed_cost, total = calculate_cost_usd(
        usage,
        chat_input_price_per_1m=0.05,
        chat_cached_input_price_per_1m=0.025,
        chat_output_price_per_1m=0.40,
        embedding_price_per_1m=0.02,
    )
    assert input_cost == 0.05
    assert cached_cost == 0.0
    assert abs(output_cost - 0.04) < 1e-9
    assert abs(embed_cost - 0.001) < 1e-9
    assert abs(total - 0.091) < 1e-9


def test_calculate_cost_usd_with_cached_input():
    usage = TokenUsage(
        chat_input_tokens=10_000,
        chat_cached_input_tokens=8_000,
        chat_output_tokens=2_000,
    )
    input_cost, cached_cost, output_cost, embed_cost, total = calculate_cost_usd(
        usage,
        chat_input_price_per_1m=0.05,
        chat_cached_input_price_per_1m=0.025,
        chat_output_price_per_1m=0.40,
        embedding_price_per_1m=0.02,
    )
    assert abs(input_cost - (2_000 / 1_000_000 * 0.05)) < 1e-9
    assert abs(cached_cost - (8_000 / 1_000_000 * 0.025)) < 1e-9
    assert abs(output_cost - (2_000 / 1_000_000 * 0.40)) < 1e-9
    assert embed_cost == 0.0
