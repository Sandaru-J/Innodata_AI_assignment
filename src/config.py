from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str
    openai_model: str = "gpt-5-nano"
    openai_embedding_model: str = "text-embedding-3-small"
    chroma_persist_dir: str = "./chroma_db"
    rag_top_k: int = 8
    rag_core_sections_max: int = 6
    kb_individual_fallback: bool = True
    max_concurrent_requests: int = 4
    batch_size: int = 4
    embedding_batch_size: int = 16
    openai_input_price_per_1m: float = 0.05
    openai_cached_input_price_per_1m: float = 0.025
    openai_output_price_per_1m: float = 0.40
    openai_embedding_price_per_1m: float = 0.02
    prompt_cache_enabled: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
