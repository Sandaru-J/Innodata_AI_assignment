from openai import OpenAI

from src.config import Settings, get_settings
from src.token_usage import TokenUsage


def create_embeddings(
    texts: list[str],
    settings: Settings | None = None,
    client: OpenAI | None = None,
    token_usage: TokenUsage | None = None,
) -> list[list[float]]:
    if not texts:
        return []

    settings = settings or get_settings()
    client = client or OpenAI(api_key=settings.openai_api_key)
    embeddings: list[list[float]] = []

    for start in range(0, len(texts), settings.embedding_batch_size):
        batch = texts[start : start + settings.embedding_batch_size]
        response = client.embeddings.create(
            model=settings.openai_embedding_model,
            input=batch,
        )
        if token_usage is not None and response.usage is not None:
            token_usage.add_embedding_usage(response.usage.total_tokens)
        embeddings.extend(record.embedding for record in response.data)

    return embeddings
