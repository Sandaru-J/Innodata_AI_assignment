from dataclasses import dataclass


@dataclass
class TokenUsage:
    chat_input_tokens: int = 0
    chat_cached_input_tokens: int = 0
    chat_output_tokens: int = 0
    embedding_tokens: int = 0
    chat_requests: int = 0
    embedding_requests: int = 0

    def add_chat_usage(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        cached_tokens: int = 0,
    ) -> None:
        self.chat_input_tokens += prompt_tokens
        self.chat_cached_input_tokens += cached_tokens
        self.chat_output_tokens += completion_tokens
        self.chat_requests += 1

    def add_embedding_usage(self, total_tokens: int) -> None:
        self.embedding_tokens += total_tokens
        self.embedding_requests += 1

    def chat_uncached_input_tokens(self) -> int:
        return max(self.chat_input_tokens - self.chat_cached_input_tokens, 0)

    def total_tokens(self) -> int:
        return self.chat_input_tokens + self.chat_output_tokens + self.embedding_tokens


def calculate_cost_usd(
    usage: TokenUsage,
    *,
    chat_input_price_per_1m: float,
    chat_output_price_per_1m: float,
    chat_cached_input_price_per_1m: float,
    embedding_price_per_1m: float = 0.0,
) -> tuple[float, float, float, float, float]:
    uncached_input_tokens = usage.chat_uncached_input_tokens()
    chat_input_cost = (uncached_input_tokens / 1_000_000) * chat_input_price_per_1m
    chat_cached_input_cost = (
        usage.chat_cached_input_tokens / 1_000_000
    ) * chat_cached_input_price_per_1m
    chat_output_cost = (usage.chat_output_tokens / 1_000_000) * chat_output_price_per_1m
    embedding_cost = (usage.embedding_tokens / 1_000_000) * embedding_price_per_1m
    total_cost = chat_input_cost + chat_cached_input_cost + chat_output_cost + embedding_cost
    return chat_input_cost, chat_cached_input_cost, chat_output_cost, embedding_cost, total_cost
