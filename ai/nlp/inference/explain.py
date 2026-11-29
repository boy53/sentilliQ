"""Leave-one-sentence-out occlusion attribution for predictive credibility outputs."""

from ai.nlp.models.loader import SequenceClassifierProtocol
from ai.nlp.models.model_card import NLPModelCard
from ai.nlp.preprocessing.text import PreparedText, split_sentences
from shared.contracts.nlp import EvidenceSpan


def sentence_occlusion_spans(
    classifier: SequenceClassifierProtocol,
    card: NLPModelCard,
    prepared: PreparedText,
    base_p_fake: float,
    *,
    max_sentences: int = 8,
    top_k: int = 5,
) -> list[EvidenceSpan]:
    """Identify sentences whose removal lowers P(fake), returned as EvidenceSpan items."""
    if card.task != "credibility" or card.label_polarity is None:
        return []

    sentences = split_sentences(prepared.text)
    if len(sentences) < 2:
        return []

    candidate_sentences = sentences[:max_sentences]
    occluded_texts: list[str] = []
    for sent in candidate_sentences:
        prefix = prepared.text[: sent.start].rstrip()
        suffix = prepared.text[sent.end :].lstrip()
        combined = f"{prefix} {suffix}".strip() if (prefix and suffix) else (prefix or suffix)
        occluded_texts.append(combined)

    batch_probs = classifier.predict_proba(occluded_texts)
    fake_indices = [
        idx for idx, label in enumerate(card.labels) if card.label_polarity[label] == "fake"
    ]

    scored: list[tuple[float, int]] = []
    for idx, probs in enumerate(batch_probs):
        p_fake_without = sum(float(probs[i]) for i in fake_indices)
        delta = base_p_fake - p_fake_without
        if delta > 0.01:
            scored.append((delta, idx))

    scored.sort(key=lambda item: item[0], reverse=True)

    spans: list[EvidenceSpan] = []
    for delta, idx in scored[:top_k]:
        sent = candidate_sentences[idx]
        spans.append(
            EvidenceSpan(
                text=sent.text[:2000],
                start_char=sent.start,
                end_char=sent.end,
                impact_score=round(min(1.0, max(0.0, delta)), 4),
                signal_type="misinformation_risk",
                source=prepared.source_for_span(sent.start, sent.end),
            )
        )
    return spans
