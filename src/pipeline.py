import asyncio
import gc
import logging

from src.injector import inject_errors
from src.models import ProofreadError
from src.proofreader import Proofreader

logger = logging.getLogger(__name__)


async def proofread_with_safe_injection(
    proofreader: Proofreader,
    paragraph_index: int,
    paragraph_text: str,
    style_context: str,
) -> list[ProofreadError]:
    errors = await proofreader.proofread_paragraph(paragraph_text, style_context)
    if not errors:
        return []

    try:
        inject_errors(paragraph_text, errors)
        return errors
    except ValueError:
        logger.warning("Injection failed for paragraph %s; retrying.", paragraph_index)

    retry_errors = await proofreader._call_single_model(paragraph_text, style_context, strict=True)
    if not retry_errors:
        return []

    try:
        inject_errors(paragraph_text, retry_errors)
        return retry_errors
    except ValueError:
        logger.error("Skipping paragraph %s after failed injection validation.", paragraph_index)
        return []


async def proofread_batch_with_safe_injection(
    proofreader: Proofreader,
    batch: list[tuple[int, str, str]],
) -> tuple[dict[int, list[ProofreadError]], int]:
    try:
        batch_output, dropped = await proofreader.proofread_batch(batch)
    except RuntimeError:
        batch_output = {}
        dropped = 0
        for index, text, context in batch:
            batch_output[index] = await proofread_with_safe_injection(
                proofreader,
                index,
                text,
                context,
            )
        return batch_output, dropped

    validated: dict[int, list[ProofreadError]] = {}
    text_by_index = {index: text for index, text, _ in batch}
    context_by_index = {index: context for index, _, context in batch}

    for index, text, context in batch:
        errors = batch_output.get(index, [])
        if not errors:
            validated[index] = []
            continue
        try:
            inject_errors(text, errors)
            validated[index] = errors
        except ValueError:
            logger.warning("Batch injection failed for paragraph %s; retrying individually.", index)
            validated[index] = await proofread_with_safe_injection(
                proofreader,
                index,
                text_by_index[index],
                context_by_index[index],
            )

    if proofreader.use_kb_fallback and (dropped > 0 or proofreader.settings.kb_individual_fallback):
        for index, text, context in batch:
            if validated.get(index):
                continue
            logger.info("Retrying paragraph %s individually after incomplete batch results.", index)
            validated[index] = await proofread_with_safe_injection(
                proofreader,
                index,
                text,
                context,
            )

    return validated, dropped


async def proofread_many_with_safe_injection(
    proofreader: Proofreader,
    paragraph_texts: list[str],
) -> list[list[ProofreadError]]:
    if not paragraph_texts:
        return []

    style_contexts = proofreader.style_provider.prefetch_contexts(paragraph_texts)
    indexed_items = [
        (index, text, style_contexts[index] if index < len(style_contexts) else "")
        for index, text in enumerate(paragraph_texts)
    ]

    batch_size = max(1, proofreader.settings.batch_size)
    batches = [
        indexed_items[start : start + batch_size]
        for start in range(0, len(indexed_items), batch_size)
    ]

    semaphore = asyncio.Semaphore(proofreader.settings.max_concurrent_requests)
    ordered_results: list[list[ProofreadError] | None] = [None] * len(paragraph_texts)

    async def run_batch(batch: list[tuple[int, str, str]]) -> None:
        async with semaphore:
            batch_output, _ = await proofread_batch_with_safe_injection(proofreader, batch)
            for index, _, _ in batch:
                ordered_results[index] = batch_output.get(index, [])

    await asyncio.gather(*(run_batch(batch) for batch in batches))
    gc.collect()
    return [errors or [] for errors in ordered_results]
