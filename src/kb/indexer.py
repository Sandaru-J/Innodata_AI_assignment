import logging
import time
from pathlib import Path

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from openai import OpenAI

from src.config import Settings, get_settings
from src.kb.chunker import chunk_style_guide
from src.models import StyleGuideChunk

logger = logging.getLogger(__name__)

COLLECTION_NAME = "style_guide"


class OpenAIEmbeddingFunction(EmbeddingFunction):
    def __init__(self, client: OpenAI, model: str) -> None:
        self.client = client
        self.model = model

    def __call__(self, input: Documents) -> Embeddings:
        response = self.client.embeddings.create(model=self.model, input=input)
        return [record.embedding for record in response.data]


def build_style_guide_index(
    style_guide_path: Path,
    output_dir: Path,
    settings: Settings | None = None,
    reset: bool = False,
) -> int:
    settings = settings or get_settings()
    client = OpenAI(api_key=settings.openai_api_key)
    chunks = chunk_style_guide(style_guide_path)
    if not chunks:
        raise ValueError(f"No chunks produced from style guide: {style_guide_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    chroma_client = chromadb.PersistentClient(path=str(output_dir))
    if reset:
        try:
            chroma_client.delete_collection(COLLECTION_NAME)
        except Exception:
            logger.debug("Collection %s did not exist; creating a new one.", COLLECTION_NAME)

    collection = chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=OpenAIEmbeddingFunction(
            client=client,
            model=settings.openai_embedding_model,
        ),
    )

    start = time.perf_counter()
    collection.upsert(
        ids=[chunk.id for chunk in chunks],
        documents=[chunk.text for chunk in chunks],
        metadatas=[
            {"section": chunk.section, "chunk_index": chunk.chunk_index}
            for chunk in chunks
        ],
    )
    elapsed = time.perf_counter() - start
    logger.info(
        "Indexed %s chunks into %s in %.2fs",
        len(chunks),
        output_dir,
        elapsed,
    )
    return len(chunks)


def get_style_guide_collection(
    kb_path: Path,
    settings: Settings | None = None,
    client: OpenAI | None = None,
):
    settings = settings or get_settings()
    client = client or OpenAI(api_key=settings.openai_api_key)
    chroma_client = chromadb.PersistentClient(path=str(kb_path))
    return chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=OpenAIEmbeddingFunction(
            client=client,
            model=settings.openai_embedding_model,
        ),
    )
