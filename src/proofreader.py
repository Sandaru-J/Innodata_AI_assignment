import asyncio
import gc
import logging
from typing import Protocol

from openai import AsyncOpenAI, OpenAIError

from src.config import Settings, get_settings
from src.models import BatchProofreadResult, ParagraphProofreadResult, ProofreadError
from src.prompts import (
    BATCH_RESPONSE_FORMAT,
    RESPONSE_FORMAT,
    build_batch_retry_prompt,
    build_batch_user_prompt,
    build_retry_prompt,
    build_system_prompt,
    build_user_prompt,
)
from src.span_matching import assign_batch_errors, validate_errors
from src.token_usage import TokenUsage

logger = logging.getLogger(__name__)


def _extract_cached_tokens(usage) -> int:
    if usage is None:
        return 0
    details = getattr(usage, "prompt_tokens_details", None)
    if details is None:
        return 0
    return int(getattr(details, "cached_tokens", 0) or 0)


class StyleGuideProvider(Protocol):
    def uses_shared_style_context(self) -> bool: ...
    def get_shared_style_context(self) -> str: ...
    def prefetch_contexts(self, paragraph_texts: list[str]) -> list[str]: ...
    def get_context(self, paragraph_text: str) -> str: ...


class Proofreader:
    def __init__(
        self,
        style_provider: StyleGuideProvider,
        lang: str,
        settings: Settings | None = None,
        token_usage: TokenUsage | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.style_provider = style_provider
        self.lang = lang
        self.client = AsyncOpenAI(api_key=self.settings.openai_api_key)
        self.token_usage = token_usage or TokenUsage()
        shared_context = (
            style_provider.get_shared_style_context()
            if style_provider.uses_shared_style_context()
            else ""
        )
        self.system_prompt = build_system_prompt(lang, shared_context)
        self.use_kb_fallback = not style_provider.uses_shared_style_context()
        self.prompt_cache_key = self._resolve_prompt_cache_key()

    def _resolve_prompt_cache_key(self) -> str | None:
        if not self.settings.prompt_cache_enabled:
            return None
        if not self.style_provider.uses_shared_style_context():
            return None
        getter = getattr(self.style_provider, "get_prompt_cache_key", None)
        if callable(getter):
            return getter()
        return "direct-style-guide"

    def _chat_completion_kwargs(self) -> dict:
        if not self.prompt_cache_key:
            return {}
        return {"prompt_cache_key": self.prompt_cache_key}

    def _record_chat_usage(self, usage) -> None:
        if usage is None:
            return
        self.token_usage.add_chat_usage(
            usage.prompt_tokens,
            usage.completion_tokens,
            cached_tokens=_extract_cached_tokens(usage),
        )

    async def proofread_paragraph(
        self,
        paragraph_text: str,
        style_context: str = "",
    ) -> list[ProofreadError]:
        try:
            return await self._call_single_model(paragraph_text, style_context, strict=False)
        except ValueError:
            logger.warning("Retrying paragraph proofread with stricter prompt.")
            return await self._call_single_model(paragraph_text, style_context, strict=True)

    async def _call_single_model(
        self,
        paragraph_text: str,
        style_context: str,
        strict: bool,
    ) -> list[ProofreadError]:
        user_prompt = (
            build_retry_prompt(self.lang, style_context, paragraph_text)
            if strict
            else build_user_prompt(self.lang, style_context, paragraph_text)
        )

        try:
            response = await self.client.chat.completions.create(
                model=self.settings.openai_model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=RESPONSE_FORMAT,
                **self._chat_completion_kwargs(),
            )
        except OpenAIError as exc:
            raise RuntimeError(f"OpenAI request failed: {exc}") from exc

        self._record_chat_usage(response.usage)

        content = response.choices[0].message.content
        if not content:
            return []

        result = ParagraphProofreadResult.model_validate_json(content)
        validated, _ = validate_errors(paragraph_text, result.errors, strict=strict)
        return validated

    async def _call_batch_model(
        self,
        items: list[tuple[int, str, str]],
        strict: bool,
    ) -> tuple[dict[int, list[ProofreadError]], int]:
        user_prompt = (
            build_batch_retry_prompt(self.lang, items)
            if strict
            else build_batch_user_prompt(self.lang, items)
        )

        try:
            response = await self.client.chat.completions.create(
                model=self.settings.openai_model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=BATCH_RESPONSE_FORMAT,
                **self._chat_completion_kwargs(),
            )
        except OpenAIError as exc:
            raise RuntimeError(f"OpenAI batch request failed: {exc}") from exc

        self._record_chat_usage(response.usage)

        content = response.choices[0].message.content
        if not content:
            return {index: [] for index, _, _ in items}, 0

        batch_result = BatchProofreadResult.model_validate_json(content)
        raw_batch = [(item.paragraph_index, item.errors) for item in batch_result.results]
        return assign_batch_errors(items, raw_batch, strict=strict)

    async def proofread_batch(
        self,
        items: list[tuple[int, str, str]],
    ) -> tuple[dict[int, list[ProofreadError]], int]:
        if len(items) == 1:
            index, text, context = items[0]
            errors = await self.proofread_paragraph(text, context)
            return {index: errors}, 0

        try:
            return await self._call_batch_model(items, strict=False)
        except ValueError:
            logger.warning("Retrying batch proofread with stricter prompt.")
            return await self._call_batch_model(items, strict=True)

    async def proofread_many(
        self,
        paragraph_texts: list[str],
    ) -> list[list[ProofreadError]]:
        if not paragraph_texts:
            return []

        style_contexts = self.style_provider.prefetch_contexts(paragraph_texts)
        indexed_items = [
            (index, text, style_contexts[index] if index < len(style_contexts) else "")
            for index, text in enumerate(paragraph_texts)
        ]

        batch_size = max(1, self.settings.batch_size)
        batches = [
            indexed_items[start : start + batch_size]
            for start in range(0, len(indexed_items), batch_size)
        ]

        semaphore = asyncio.Semaphore(self.settings.max_concurrent_requests)
        ordered_results: list[list[ProofreadError] | None] = [None] * len(paragraph_texts)

        async def run_batch(batch: list[tuple[int, str, str]]) -> None:
            async with semaphore:
                batch_output, _ = await self.proofread_batch(batch)
                for index, _, _ in batch:
                    ordered_results[index] = batch_output.get(index, [])

        await asyncio.gather(*(run_batch(batch) for batch in batches))
        gc.collect()
        return [errors or [] for errors in ordered_results]
