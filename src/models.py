from enum import Enum

from pydantic import BaseModel, Field, model_validator


class ErrorType(str, Enum):
    grammar = "grammar"
    spelling = "spelling"
    punctuation = "punctuation"
    capitalization = "capitalization"
    clarity = "clarity"
    styleguide = "styleguide"


class ProofreadError(BaseModel):
    original: str = Field(min_length=1)
    type: ErrorType
    correction: str
    reason: str = Field(default="", description="Brief explanation of the error.")

    @model_validator(mode="after")
    def styleguide_requires_reason(self) -> "ProofreadError":
        if self.type == ErrorType.styleguide and not self.reason.strip():
            raise ValueError("styleguide errors must include a reason")
        return self


class ParagraphProofreadResult(BaseModel):
    errors: list[ProofreadError] = Field(default_factory=list)


class BatchParagraphResult(BaseModel):
    paragraph_index: int = Field(ge=0)
    errors: list[ProofreadError] = Field(default_factory=list)


class BatchProofreadResult(BaseModel):
    results: list[BatchParagraphResult] = Field(default_factory=list)


class StyleGuideMode(str, Enum):
    direct = "direct"
    kb = "kb"


class DocxParagraph(BaseModel):
    text: str
    is_heading: bool = False


class StyleGuideChunk(BaseModel):
    id: str
    text: str
    section: str
    chunk_index: int = 0
