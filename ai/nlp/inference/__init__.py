"""NLP inference predictors."""

from ai.nlp.inference.nli_stance import (
    NLIStanceClassifierProtocol,
    NLIStanceScores,
    TransformersNLIStanceClassifier,
)

__all__ = [
    "NLIStanceClassifierProtocol",
    "NLIStanceScores",
    "TransformersNLIStanceClassifier",
]
