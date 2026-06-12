import logging
from pathlib import Path

import typer
from dotenv import load_dotenv

from src.config import get_settings
from src.kb.indexer import build_style_guide_index
from src.logging_config import configure_logging

app = typer.Typer(add_completion=False, help="Build a ChromaDB knowledge base from a style guide.")


@app.command()
def main(
    style_guide: Path = typer.Option(..., "--style-guide", help="Path to the style guide .docx file."),
    output: Path = typer.Option(
        Path("./chroma_db"),
        "--output",
        help="Directory where the ChromaDB index will be stored.",
    ),
    reset: bool = typer.Option(
        False,
        "--reset",
        help="Delete and rebuild the style_guide collection.",
    ),
    verbose: bool = typer.Option(False, "--verbose", help="Enable debug logging."),
) -> None:
    """Chunk a style guide docx file and index it into ChromaDB."""
    load_dotenv()
    configure_logging(verbose)
    logger = logging.getLogger(__name__)
    logger.info("Starting KB build: style_guide=%s output=%s reset=%s", style_guide, output, reset)

    if not style_guide.exists():
        raise typer.BadParameter(f"Style guide not found: {style_guide}")

    settings = get_settings()
    chunk_count = build_style_guide_index(
        style_guide_path=style_guide,
        output_dir=output,
        settings=settings,
        reset=reset,
    )
    typer.echo(f"Indexed {chunk_count} chunks into {output}")
    logger.info("Indexed %s chunks into %s", chunk_count, output)


if __name__ == "__main__":
    app()
