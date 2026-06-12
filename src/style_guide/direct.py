import hashlib
from pathlib import Path

from src.style_guide.loader import load_docx_full_text


class DirectStyleGuideProvider:
    def __init__(self, style_guide_path: Path) -> None:
        self.style_guide_path = style_guide_path.resolve()
        self._context = load_docx_full_text(style_guide_path)

    def uses_shared_style_context(self) -> bool:
        return True

    def get_shared_style_context(self) -> str:
        return self._context

    def get_prompt_cache_key(self) -> str:
        stat = self.style_guide_path.stat()
        digest = hashlib.sha256(
            f"{self.style_guide_path}:{stat.st_mtime_ns}:{stat.st_size}".encode()
        ).hexdigest()[:16]
        return f"style-guide-{digest}"

    def prefetch_contexts(self, paragraph_texts: list[str]) -> list[str]:
        return ["" for _ in paragraph_texts]

    def get_context(self, paragraph_text: str) -> str:
        return self._context
