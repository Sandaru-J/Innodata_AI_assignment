import asyncio
import gc
import logging
from pathlib import Path

import typer
from dotenv import load_dotenv

from src.config import get_settings
from src.logging_config import configure_logging
from src.metrics import MetricsTracker
from src.models import StyleGuideMode
from src.pipeline import proofread_many_with_safe_injection
from src.proofreader import Proofreader
from src.style_guide.direct import DirectStyleGuideProvider
from src.style_guide.rag import RagStyleGuideProvider
from src.token_usage import TokenUsage
from src.xml_handler import XMLHandler

app = typer.Typer(add_completion=False, help="Proofread XML paragraph elements with OpenAI.")


def validate_inputs(
    mode: StyleGuideMode,
    style_guide: Path | None,
    kb_path: Path | None,
) -> Path | None:
    if mode == StyleGuideMode.direct:
        if style_guide is None:
            raise typer.BadParameter("--style-guide is required when --mode direct")
        if not style_guide.exists():
            raise typer.BadParameter(f"Style guide not found: {style_guide}")
        return None

    settings = get_settings()
    resolved_kb_path = kb_path or Path(settings.chroma_persist_dir)
    if not resolved_kb_path.exists():
        raise typer.BadParameter(
            f"Knowledge base path not found: {resolved_kb_path}. "
            "Run build_kb.py first or pass --kb-path."
        )
    return resolved_kb_path


@app.command()
def main(
    xml_file: Path = typer.Argument(..., help="Path to the input XML file."),
    lang: str = typer.Option(..., "--lang", help="BCP-47 language tag, e.g. en or fr."),
    mode: StyleGuideMode = typer.Option(..., "--mode", help="Style guide mode: direct or kb."),
    style_guide: Path | None = typer.Option(
        None,
        "--style-guide",
        help="Path to the style guide .docx file (required for direct mode).",
    ),
    kb_path: Path | None = typer.Option(
        None,
        "--kb-path",
        help="Path to the ChromaDB directory (used for kb mode).",
    ),
    verbose: bool = typer.Option(False, "--verbose", help="Enable debug logging."),
) -> None:
    """Proofread <p> elements in an XML file and write a .corrected.xml output file."""
    load_dotenv()
    configure_logging(verbose)
    logger = logging.getLogger(__name__)
    logger.info("Starting proofread run: file=%s mode=%s lang=%s", xml_file, mode.value, lang)

    if not xml_file.exists():
        raise typer.BadParameter(f"XML file not found: {xml_file}")

    resolved_kb_path = validate_inputs(mode, style_guide, kb_path)
    settings = get_settings()
    tracker = MetricsTracker()
    token_usage = TokenUsage()

    handler = XMLHandler(xml_file)
    paragraphs = handler.extract_paragraphs()
    if not paragraphs:
        logger.warning("No <p> elements found in %s", xml_file)

    if mode == StyleGuideMode.direct:
        assert style_guide is not None
        style_provider = DirectStyleGuideProvider(style_guide)
    else:
        assert resolved_kb_path is not None
        style_provider = RagStyleGuideProvider(
            kb_path=resolved_kb_path,
            settings=settings,
            verbose=verbose,
            token_usage=token_usage,
        )

    proofreader = Proofreader(
        style_provider=style_provider,
        lang=lang,
        settings=settings,
        token_usage=token_usage,
    )
    paragraph_texts = [paragraph.text for paragraph in paragraphs]
    tracker.sample()

    error_lists = asyncio.run(proofread_many_with_safe_injection(proofreader, paragraph_texts))
    tracker.sample()

    corrections = {
        paragraph.index: errors
        for paragraph, errors in zip(paragraphs, error_lists, strict=True)
        if errors
    }
    paragraphs_with_errors = handler.apply_corrections(corrections)
    output_path = handler.write()
    tracker.sample()
    gc.collect()

    metrics = tracker.finish(
        input_file=str(xml_file),
        output_file=str(output_path),
        mode=mode.value,
        model=settings.openai_model,
        paragraph_count=len(paragraphs),
        paragraphs_with_errors=paragraphs_with_errors,
        token_usage=token_usage,
        chat_input_price_per_1m=settings.openai_input_price_per_1m,
        chat_cached_input_price_per_1m=settings.openai_cached_input_price_per_1m,
        chat_output_price_per_1m=settings.openai_output_price_per_1m,
        embedding_price_per_1m=settings.openai_embedding_price_per_1m,
    )
    typer.echo(metrics.render())
    logger.info("Proofread run completed: %s", metrics.render().replace("\n", " | "))


if __name__ == "__main__":
    app()
