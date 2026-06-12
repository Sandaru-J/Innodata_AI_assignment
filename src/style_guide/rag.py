import logging
import re
from pathlib import Path

from openai import OpenAI

from src.config import Settings, get_settings
from src.embeddings import create_embeddings
from src.kb.indexer import get_style_guide_collection

logger = logging.getLogger(__name__)

CORE_SECTION_KEYWORDS = (
    "dates",
    "time",
    "numbers",
    "hyphen",
    "preferred word",
    "capitalization",
    "hot spots",
    "symbols",
)

KEYWORD_QUERY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("dates", re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan\.|Feb\.|Mar\.|Apr\.|Aug\.|Sep\.|Sept\.|Oct\.|Nov\.|Dec\.)\b|\b19\d{2}s?\b|\b20\d{2}\b", re.I)),
    ("time", re.compile(r"\b\d{1,2}:\d{2}\s*(?:a\.m\.|p\.m\.|AM|PM)\b|\b\d{1,2}:\d{2}(?:AM|PM)\b", re.I)),
    ("numbers", re.compile(r"\$[\d,]+|\b\d{1,3}(?:,\d{3})+\b|\bmillion\b|\bbillion\b", re.I)),
    ("hyphenation", re.compile(r"\b\w+-\w+\b|\bthird party\b|\bthird-party\b|\bpublicly owned\b|\bpublicly-owned\b", re.I)),
    ("preferred words", re.compile(r"\bHIPPA\b|\bHIPAA\b|\bhealthcare\b|\bhealth care\b|\badvisor\b|\badviser\b|\bwebsite\b|\bweb site\b|\bnonprofit\b|\bnon profit\b|\bnon-profit\b", re.I)),
]


from src.token_usage import TokenUsage


class RagStyleGuideProvider:
    def __init__(
        self,
        kb_path: Path,
        settings: Settings | None = None,
        verbose: bool = False,
        token_usage: TokenUsage | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.verbose = verbose
        self.kb_path = kb_path
        self.token_usage = token_usage
        self._client = OpenAI(api_key=self.settings.openai_api_key)
        self.collection = get_style_guide_collection(kb_path, self.settings, self._client)
        self._context_cache: list[str] = []
        self._core_documents = self._load_core_documents()

    def uses_shared_style_context(self) -> bool:
        return False

    def get_shared_style_context(self) -> str:
        return ""

    def _load_core_documents(self) -> list[str]:
        try:
            payload = self.collection.get(include=["documents", "metadatas"])
        except Exception:
            logger.debug("Unable to preload core style guide sections.")
            return []

        documents = payload.get("documents") or []
        metadatas = payload.get("metadatas") or []
        core_docs: list[str] = []
        seen: set[str] = set()

        for document, metadata in zip(documents, metadatas, strict=False):
            section = str(metadata.get("section", "")).lower()
            preview = document[:120].lower()
            if not any(keyword in section or keyword in preview for keyword in CORE_SECTION_KEYWORDS):
                continue
            if document in seen:
                continue
            seen.add(document)
            core_docs.append(document)

        return core_docs[: self.settings.rag_core_sections_max]

    def _keyword_queries(self, paragraph_text: str) -> list[str]:
        queries: list[str] = []
        for label, pattern in KEYWORD_QUERY_PATTERNS:
            if pattern.search(paragraph_text):
                queries.append(label)
        return queries

    def _merge_documents(self, *document_groups: list[str]) -> str:
        merged: list[str] = []
        seen: set[str] = set()
        for group in document_groups:
            for document in group:
                if not document or document in seen:
                    continue
                seen.add(document)
                merged.append(document)
        if not merged:
            return "No style guide rules retrieved."
        return "\n\n".join(f"{index}. {doc}" for index, doc in enumerate(merged, start=1))

    def prefetch_contexts(self, paragraph_texts: list[str]) -> list[str]:
        if not paragraph_texts:
            self._context_cache = []
            return []

        embeddings = create_embeddings(
            paragraph_texts,
            settings=self.settings,
            client=self._client,
            token_usage=self.token_usage,
        )
        results = self.collection.query(
            query_embeddings=embeddings,
            n_results=self.settings.rag_top_k,
            include=["documents", "metadatas"],
        )
        documents = results.get("documents") or []
        metadatas = results.get("metadatas") or []

        contexts: list[str] = []
        for index, paragraph_text in enumerate(paragraph_texts):
            docs = documents[index] if index < len(documents) else []
            meta = metadatas[index] if index < len(metadatas) else []
            keyword_docs: list[str] = []
            for query in self._keyword_queries(paragraph_text):
                keyword_results = self.collection.query(
                    query_texts=[query],
                    n_results=2,
                    include=["documents"],
                )
                keyword_docs.extend(keyword_results.get("documents", [[]])[0])

            if self.verbose and meta:
                sections = [item.get("section", "unknown") for item in meta]
                logger.info(
                    "Paragraph %s retrieved sections: %s",
                    index,
                    ", ".join(sections),
                )

            contexts.append(
                self._merge_documents(self._core_documents, docs, keyword_docs)
            )

        self._context_cache = contexts
        return contexts

    def get_context(self, paragraph_text: str, index: int | None = None) -> str:
        if index is not None and 0 <= index < len(self._context_cache):
            return self._context_cache[index]

        results = self.collection.query(
            query_texts=[paragraph_text],
            n_results=self.settings.rag_top_k,
            include=["documents"],
        )
        documents = results.get("documents", [[]])[0]
        keyword_docs: list[str] = []
        for query in self._keyword_queries(paragraph_text):
            keyword_results = self.collection.query(
                query_texts=[query],
                n_results=2,
                include=["documents"],
            )
            keyword_docs.extend(keyword_results.get("documents", [[]])[0])
        return self._merge_documents(self._core_documents, documents, keyword_docs)
