import time
from dataclasses import dataclass

import psutil

from src.token_usage import TokenUsage, calculate_cost_usd


@dataclass
class RunMetrics:
    input_file: str
    output_file: str
    mode: str
    model: str
    paragraph_count: int
    paragraphs_with_errors: int
    total_time_sec: float
    avg_time_per_paragraph_sec: float
    peak_memory_mb: float
    token_usage: TokenUsage
    chat_input_price_per_1m: float
    chat_cached_input_price_per_1m: float
    chat_output_price_per_1m: float
    embedding_price_per_1m: float

    def render(self) -> str:
        chat_in_cost, chat_cached_cost, chat_out_cost, embed_cost, total_cost = calculate_cost_usd(
            self.token_usage,
            chat_input_price_per_1m=self.chat_input_price_per_1m,
            chat_cached_input_price_per_1m=self.chat_cached_input_price_per_1m,
            chat_output_price_per_1m=self.chat_output_price_per_1m,
            embedding_price_per_1m=self.embedding_price_per_1m,
        )
        cache_line = ""
        if self.token_usage.chat_cached_input_tokens:
            cache_line = (
                f"Cached input tokens: {self.token_usage.chat_cached_input_tokens:,} | "
                f"cached input cost=${chat_cached_cost:.6f}\n"
            )
        return (
            f"File: {self.input_file}\n"
            f"Paragraphs: {self.paragraph_count} | With errors: {self.paragraphs_with_errors}\n"
            f"Mode: {self.mode} | Model: {self.model}\n"
            f"Total time: {self.total_time_sec:.2f}s | "
            f"Avg per paragraph: {self.avg_time_per_paragraph_sec:.2f}s\n"
            f"Peak memory: {self.peak_memory_mb:.1f} MB\n"
            f"Tokens: chat in={self.token_usage.chat_input_tokens:,} | "
            f"chat out={self.token_usage.chat_output_tokens:,} | "
            f"embeddings={self.token_usage.embedding_tokens:,} | "
            f"total={self.token_usage.total_tokens():,}\n"
            f"{cache_line}"
            f"API calls: chat={self.token_usage.chat_requests} | "
            f"embeddings={self.token_usage.embedding_requests}\n"
            f"Cost (USD): input=${chat_in_cost:.6f} | output=${chat_out_cost:.6f} | "
            f"embeddings=${embed_cost:.6f} | total=${total_cost:.6f}\n"
            f"Output: {self.output_file}"
        )


class MetricsTracker:
    def __init__(self) -> None:
        self.process = psutil.Process()
        self.start_time = time.perf_counter()
        self.peak_memory_mb = self._current_memory_mb()

    def _current_memory_mb(self) -> float:
        return self.process.memory_info().rss / (1024 * 1024)

    def sample(self) -> None:
        self.peak_memory_mb = max(self.peak_memory_mb, self._current_memory_mb())

    def finish(
        self,
        *,
        input_file: str,
        output_file: str,
        mode: str,
        model: str,
        paragraph_count: int,
        paragraphs_with_errors: int,
        token_usage: TokenUsage,
        chat_input_price_per_1m: float,
        chat_cached_input_price_per_1m: float,
        chat_output_price_per_1m: float,
        embedding_price_per_1m: float,
    ) -> RunMetrics:
        elapsed = time.perf_counter() - self.start_time
        avg = elapsed / paragraph_count if paragraph_count else 0.0
        return RunMetrics(
            input_file=input_file,
            output_file=output_file,
            mode=mode,
            model=model,
            paragraph_count=paragraph_count,
            paragraphs_with_errors=paragraphs_with_errors,
            total_time_sec=elapsed,
            avg_time_per_paragraph_sec=avg,
            peak_memory_mb=self.peak_memory_mb,
            token_usage=token_usage,
            chat_input_price_per_1m=chat_input_price_per_1m,
            chat_cached_input_price_per_1m=chat_cached_input_price_per_1m,
            chat_output_price_per_1m=chat_output_price_per_1m,
            embedding_price_per_1m=embedding_price_per_1m,
        )
