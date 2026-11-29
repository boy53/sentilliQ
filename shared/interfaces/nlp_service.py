"""Protocol contract for the NLP linguistic credibility, bias, and NER service."""

from typing import Protocol

from shared.contracts.nlp import NLPResult


class NLPServiceProtocol(Protocol):
    """Domain service interface invoked by orchestrators and backend workers."""

    def analyze(self, *, user_text: str | None, ocr_text: str | None = None) -> NLPResult:
        """Analyze user and/or OCR text and return a validated NLPResult."""
