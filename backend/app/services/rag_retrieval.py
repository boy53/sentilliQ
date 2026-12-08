"""Dependency-free RAG helpers: claim scoring, query building, BM25 reranking, and synthesis."""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import urlsplit

from ai.base.fetch import ModelChecksumError
from shared.contracts.nlp import NamedEntity
from shared.contracts.verification import (
    ClaimVerificationItem,
    ClaimVerificationStatus,
    EvidencePassage,
    EvidenceSourceType,
    EvidenceVerdict,
    NewsStanceHint,
)

STOP_WORDS: frozenset[str] = frozenset(
    {
        "about",
        "after",
        "against",
        "all",
        "also",
        "although",
        "among",
        "and",
        "another",
        "any",
        "are",
        "around",
        "because",
        "been",
        "before",
        "being",
        "between",
        "both",
        "breaking",
        "but",
        "can",
        "could",
        "dear",
        "did",
        "does",
        "doing",
        "during",
        "each",
        "either",
        "even",
        "every",
        "few",
        "follow",
        "for",
        "from",
        "further",
        "get",
        "got",
        "had",
        "has",
        "have",
        "having",
        "hello",
        "her",
        "here",
        "hers",
        "herself",
        "him",
        "himself",
        "his",
        "how",
        "however",
        "into",
        "its",
        "itself",
        "just",
        "like",
        "made",
        "make",
        "many",
        "may",
        "might",
        "more",
        "most",
        "much",
        "must",
        "neither",
        "newsletter",
        "nor",
        "not",
        "now",
        "off",
        "often",
        "once",
        "one",
        "only",
        "other",
        "our",
        "ours",
        "out",
        "over",
        "own",
        "per",
        "same",
        "says",
        "said",
        "share",
        "she",
        "should",
        "since",
        "some",
        "subscribe",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "themselves",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "today",
        "told",
        "too",
        "two",
        "under",
        "until",
        "update",
        "very",
        "via",
        "was",
        "way",
        "welcome",
        "were",
        "what",
        "when",
        "where",
        "whether",
        "which",
        "while",
        "who",
        "whom",
        "whose",
        "why",
        "will",
        "with",
        "within",
        "without",
        "would",
        "you",
        "your",
        "yours",
        "yesterday",
        "tomorrow",
    }
)

_ABBREVIATIONS: tuple[tuple[str, str], ...] = (
    ("U.S.", "U<DOT>S<DOT>"),
    ("U.K.", "U<DOT>K<DOT>"),
    ("E.U.", "E<DOT>U<DOT>"),
    ("U.N.", "U<DOT>N<DOT>"),
    ("Dr.", "Dr<DOT>"),
    ("Mr.", "Mr<DOT>"),
    ("Mrs.", "Mrs<DOT>"),
    ("Ms.", "Ms<DOT>"),
    ("Prof.", "Prof<DOT>"),
    ("Sen.", "Sen<DOT>"),
    ("Rep.", "Rep<DOT>"),
    ("St.", "St<DOT>"),
    ("Fig.", "Fig<DOT>"),
    ("vs.", "vs<DOT>"),
    ("e.g.", "e<DOT>g<DOT>"),
    ("i.e.", "i<DOT>e<DOT>"),
)

_ASSERTION_VERBS: frozenset[str] = frozenset(
    {
        "allocated",
        "announced",
        "approved",
        "arrested",
        "banned",
        "blocked",
        "built",
        "caused",
        "charged",
        "claimed",
        "closed",
        "collapsed",
        "confirmed",
        "cut",
        "declared",
        "denied",
        "died",
        "discovered",
        "dropped",
        "elected",
        "enacted",
        "established",
        "exceeded",
        "failed",
        "fell",
        "founded",
        "funded",
        "increased",
        "investigated",
        "issued",
        "killed",
        "launched",
        "linked",
        "lost",
        "ordered",
        "passed",
        "published",
        "raised",
        "reached",
        "reduced",
        "rejected",
        "released",
        "reported",
        "resigned",
        "revealed",
        "rose",
        "ruled",
        "signed",
        "suspended",
        "tested",
        "triggered",
        "voted",
        "warned",
        "won",
    }
)

_ATTRIBUTION_PHRASES: tuple[str, ...] = (
    "according to",
    "data shows",
    "officials said",
    "officials confirmed",
    "records show",
    "report found",
    "study found",
    "ministry announced",
    "spokesperson",
    "court ruled",
)

_OPINION_PHRASES: tuple[str, ...] = (
    "i think",
    "in my opinion",
    "believe it or not",
    "subscribe",
    "click here",
    "follow us",
    "read more",
    "share this",
)

_FALSE_RATING_HINTS: tuple[str, ...] = (
    "pants on fire",
    "mostly false",
    "half true",
    "partly false",
    "altered",
    "debunk",
    "disputed",
    "fabricated",
    "fake",
    "false",
    "hoax",
    "incorrect",
    "manipulated",
    "misattributed",
    "miscaptioned",
    "misleading",
    "no evidence",
    "satire",
    "unfounded",
    "untrue",
)

_TRUE_RATING_HINTS: tuple[str, ...] = (
    "mostly true",
    "accurate",
    "authentic",
    "confirmed",
    "correct",
    "factual",
    "true",
    "verified",
)

_NEGATED_FALSE_GUARDS: tuple[str, ...] = (
    "not false",
    "not fake",
    "not a hoax",
    "not fabricated",
    "not manipulated",
    "not misleading",
    "confirms claim is true",
    "confirmed true",
    "confirmed accurate",
)

_REFUTATION_CUES: tuple[str, ...] = (
    "claim is false",
    "claims are false",
    "is false",
    "is fake",
    "is a hoax",
    "hoax",
    "fabricated",
    "debunk",
    "disputed",
    "manipulated",
    "unfounded",
    "baseless",
    "misleading",
    "no evidence",
    "no scientific evidence",
    "did not happen",
    "never happened",
    "rumor",
    "fact check",
    "fact-check",
    "conspiracy theory",
    "conspiracy theories",
    "pseudoscience",
    "quackery",
    "discredited",
    "unproven",
)

_QUERY_NOISE_WORDS: frozenset[str] = frozenset(
    {
        "allegedly",
        "breaking",
        "claim",
        "claimed",
        "claims",
        "confirm",
        "confirmed",
        "confirms",
        "corrupt",
        "every",
        "exclusive",
        "expose",
        "exposed",
        "forever",
        "leaked",
        "media",
        "miracle",
        "new",
        "news",
        "official",
        "officials",
        "people",
        "photo",
        "report",
        "reported",
        "reports",
        "scientist",
        "scientists",
        "secret",
        "shocking",
        "silenced",
        "truth",
        "urgent",
        "video",
        "viral",
        "watch",
    }
)

_GENERIC_CORROBORATION_TERMS: frozenset[str] = frozenset(
    {
        "alleged",
        "allegedly",
        "break",
        "breaking",
        "claim",
        "confirm",
        "day",
        "event",
        "find",
        "found",
        "leak",
        "leaked",
        "make",
        "media",
        "new",
        "news",
        "official",
        "people",
        "photo",
        "post",
        "public",
        "report",
        "scientist",
        "show",
        "state",
        "story",
        "time",
        "truth",
        "update",
        "video",
        "viral",
        "year",
    }
)

_NEGATION_MARKERS: frozenset[str] = frozenset(
    {
        "not",
        "never",
        "no",
        "none",
        "neither",
        "without",
        "denied",
        "denies",
        "refuted",
        "refutes",
    }
)

_ANTONYM_PAIRS: tuple[tuple[frozenset[str], frozenset[str]], ...] = (
    (
        frozenset({"collapsed", "collapse", "destroyed", "closed", "closure", "shut"}),
        frozenset({"open", "opened", "normally", "normal", "intact", "operating", "operates"}),
    ),
    (
        frozenset({"banned", "ban", "prohibited", "outlawed", "halted", "suspended"}),
        frozenset({"allowed", "permitted", "approved", "legal", "active", "resumed"}),
    ),
    (
        frozenset({"died", "dead", "killed", "deceased"}),
        frozenset({"alive", "survived", "survives", "recovered"}),
    ),
    (
        frozenset({"increased", "rose", "surged", "spiked"}),
        frozenset({"decreased", "fell", "dropped", "declined"}),
    ),
)

_PRIORITY_SHORT_ACRONYMS: frozenset[str] = frozenset(
    {
        "AI",
        "BBC",
        "CDC",
        "CNN",
        "CO2",
        "EU",
        "FBI",
        "FDA",
        "GDP",
        "IMF",
        "NASA",
        "NATO",
        "UK",
        "UN",
        "US",
        "USA",
        "WHO",
        "WTO",
    }
)

_SOURCE_PRIOR: dict[EvidenceSourceType, float] = {
    "fact_check": 0.08,
    "wikipedia": 0.05,
    "news": 0.04,
}


@dataclass(slots=True)
class RawCandidatePassage:
    """Intermediate passage extracted from any retrieval provider before BM25 ranking."""

    source_type: EvidenceSourceType
    provider: str
    title: str
    snippet: str
    url: str | None
    publisher: str | None
    published_at: str | None
    rating: str | None = None
    explicit_stance: NewsStanceHint | None = None


def _normalize_token(token: str) -> str:
    low = token.lower()
    if len(low) <= 4 or low.isdigit():
        return low
    for suffix in ("ingly", "edly", "ies", "ing", "ied", "ed", "es", "s"):
        if low.endswith(suffix) and len(low) - len(suffix) >= 3:
            if suffix in {"ies", "ied"}:
                return low[:-3] + "y"
            return low[: -len(suffix)]
    return low


def tokenize_terms(text: str) -> list[str]:
    """Extract normalized index/query terms while keeping short acronyms and numbers."""
    tokens: list[str] = []
    for raw in re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)?", text):
        if raw.upper() in _PRIORITY_SHORT_ACRONYMS:
            tokens.append(raw.lower())
            continue
        if raw.isdigit() and len(raw) >= 2:
            tokens.append(raw)
            continue
        low = raw.lower()
        if len(low) < 3 or low in STOP_WORDS:
            continue
        tokens.append(_normalize_token(raw))
    return tokens


def _is_sentence_initial(text: str, pos: int) -> bool:
    prefix = text[:pos].rstrip()
    return not prefix or prefix[-1] in ".!?\n"


def extract_surface_query_tokens(
    text: str,
    *,
    title: str | None = None,
    entities: Sequence[NamedEntity] | None = None,
    max_terms: int = 7,
) -> list[str]:
    """Select clean search keywords prioritizing named entities, acronyms, and numbers."""
    ordered: list[str] = []
    seen_lower: set[str] = set()

    def _add_candidate(term: str, *, allow_noise: bool = False) -> None:
        cleaned = term.strip(".,:;!?\"'()[]{}")
        low = cleaned.lower()
        if not cleaned or low in seen_lower or low in STOP_WORDS:
            return
        if not allow_noise and low in _QUERY_NOISE_WORDS:
            return
        if cleaned.isdigit() or cleaned.upper() in _PRIORITY_SHORT_ACRONYMS or len(cleaned) >= 3:
            seen_lower.add(low)
            ordered.append(cleaned)

    if entities:
        sorted_entities = sorted(
            entities,
            key=lambda ent: (
                0 if ent.label in {"GPE", "LOC", "ORG", "PERSON", "EVENT"} else 1,
                ent.start_char,
            ),
        )
        for ent in sorted_entities:
            for part in re.findall(r"[A-Za-z0-9-]+", ent.text):
                _add_candidate(part, allow_noise=True)
                if len(ordered) >= max_terms:
                    return ordered

    if title:
        for part in re.findall(r"[A-Za-z0-9-]+", title):
            _add_candidate(part)
            if len(ordered) >= max_terms:
                return ordered

    for match in re.finditer(r"[A-Za-z0-9-]+", text):
        part = match.group(0)
        mid_sentence_proper = (
            len(part) >= 2 and part[0].isupper() and not _is_sentence_initial(text, match.start())
        )
        if mid_sentence_proper or part.upper() in _PRIORITY_SHORT_ACRONYMS or part.isdigit():
            _add_candidate(part)
            if len(ordered) >= max_terms:
                return ordered
    for part in re.findall(r"[A-Za-z0-9-]+", text):
        _add_candidate(part)
        if len(ordered) >= max_terms:
            return ordered
    return ordered


def split_candidate_sentences(text: str) -> list[str]:
    """Split text into clean sentences while protecting abbreviations and decimals."""
    cleaned = re.sub(r"https?://\S+", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return []

    protected = cleaned
    for abbr, token in _ABBREVIATIONS:
        protected = protected.replace(abbr, token)
    protected = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", protected)

    chunks = re.split(r"(?<=[.!?])\s+|\n+", protected)
    results: list[str] = []
    seen: set[str] = set()
    for raw in chunks:
        restored = raw.replace("<DOT>", ".").strip(" -•\t\r\n")
        if len(restored) < 20:
            continue
        if len(restored) > 300:
            restored = restored[:297].rstrip() + "..."
        key = restored.lower()
        if key not in seen:
            seen.add(key)
            results.append(restored)
    return results


def score_check_worthiness(
    sentence: str,
    entities: Sequence[NamedEntity] | None = None,
) -> float:
    """Estimate factual check-worthiness in [0.05, 0.99] using deterministic signals."""
    low = sentence.lower()
    words = re.findall(r"[A-Za-z0-9'-]+", sentence)
    word_count = len(words)
    score = 0.28

    if re.search(r"\d+(?:\.\d+)?%?|\$\d+|\b(?:19|20)\d{2}\b", sentence):
        score += 0.20

    proper_nouns = sum(
        1
        for idx, tok in enumerate(words)
        if (idx > 0 and tok[:1].isupper() and tok.lower() not in STOP_WORDS)
        or tok.upper() in _PRIORITY_SHORT_ACRONYMS
    )
    if entities:
        ent_hits = sum(1 for ent in entities if ent.text.lower() in low)
        proper_nouns = max(proper_nouns, ent_hits)
    score += min(0.22, proper_nouns * 0.08)

    normalized_words = {_normalize_token(w) for w in words} | {w.lower() for w in words}
    if normalized_words & _ASSERTION_VERBS:
        score += 0.22

    if any(phrase in low for phrase in _ATTRIBUTION_PHRASES):
        score += 0.12

    if 7 <= word_count <= 34:
        score += 0.08

    if sentence.strip().endswith("?") or any(phrase in low for phrase in _OPINION_PHRASES):
        score -= 0.26

    return round(min(0.99, max(0.05, score)), 4)


def extract_prioritized_claims(
    text: str,
    *,
    title: str | None = None,
    entities: Sequence[NamedEntity] | None = None,
    external_scores: dict[str, float] | None = None,
    limit: int = 3,
) -> list[tuple[str, float]]:
    """Extract and rank check-worthy claims cleanly without external API dependency."""
    candidates = split_candidate_sentences(text)
    if title and title.strip():
        clean_title = re.sub(r"\s+", " ", title).strip()
        if 15 <= len(clean_title) <= 220 and clean_title.lower() not in {
            c.lower() for c in candidates
        }:
            candidates.append(clean_title)
    if not candidates:
        fallback = re.sub(r"\s+", " ", (title or text)).strip()[:220]
        return [(fallback, score_check_worthiness(fallback, entities))] if fallback else []

    scored: list[tuple[str, float]] = []
    for sent in candidates:
        base_score = score_check_worthiness(sent, entities)
        if external_scores:
            ext = external_scores.get(sent.lower())
            if ext is None:
                for key, val in external_scores.items():
                    if key in sent.lower() or sent.lower() in key:
                        ext = val
                        break
            if ext is not None:
                base_score = round(min(0.99, max(base_score, (0.4 * base_score) + (0.6 * ext))), 4)
        scored.append((sent, base_score))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:limit]


def build_search_queries(
    text: str,
    *,
    title: str | None = None,
    entities: Sequence[NamedEntity] | None = None,
) -> tuple[str, list[str]]:
    """Construct clean news and Wikipedia queries preserving entities and acronyms."""
    query_text = re.sub(
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|"
        r"December) \d{1,2},? (?:19|20)\d{2}\b",
        "",
        text,
        flags=re.IGNORECASE,
    )
    news_terms = extract_surface_query_tokens(
        query_text, title=title, entities=entities, max_terms=7
    )
    news_query = " ".join(news_terms)

    wiki_queries: list[str] = []
    seen_wiki: set[str] = set()

    if entities:
        entity_phrases: list[str] = []
        for ent in sorted(
            entities,
            key=lambda e: 0 if e.label in {"ORG", "EVENT", "GPE", "PERSON", "FAC"} else 1,
        ):
            clean_ent = re.sub(r"\s+", " ", ent.text).strip()
            if len(clean_ent) >= 2 and clean_ent.lower() not in seen_wiki:
                seen_wiki.add(clean_ent.lower())
                entity_phrases.append(clean_ent)
            if len(entity_phrases) >= 2:
                break
        if entity_phrases:
            extra_topic = [
                t for t in news_terms if t.lower() not in " ".join(entity_phrases).lower()
            ][:2]
            wiki_queries.append(" ".join([*entity_phrases[:1], *extra_topic]).strip())
            if len(entity_phrases) >= 2:
                wiki_queries.append(" ".join(entity_phrases[:2]))

    if not wiki_queries and news_terms:
        wiki_queries.append(" ".join(news_terms[:4]))

    dedup_wiki: list[str] = []
    for query in wiki_queries:
        norm = query.strip()
        if norm and norm.lower() not in {q.lower() for q in dedup_wiki}:
            dedup_wiki.append(norm[:140])
    return news_query[:180], dedup_wiki[:2]


def chunk_extract_passages(
    extract: str,
    *,
    max_chars: int = 380,
    max_chunks: int = 3,
) -> list[str]:
    """Chunk longer article or Wikipedia extracts into coherent multi-sentence passages."""
    cleaned = re.sub(r"\s+", " ", extract).strip()
    if not cleaned:
        return []
    sentences = split_candidate_sentences(cleaned)
    if not sentences:
        return [cleaned[:max_chars]]

    chunks: list[str] = []
    buf: list[str] = []
    buf_len = 0
    for sent in sentences:
        projected = buf_len + (1 if buf else 0) + len(sent)
        if buf and projected > max_chars:
            chunks.append(" ".join(buf))
            buf = [sent]
            buf_len = len(sent)
            if len(chunks) >= max_chunks:
                break
        else:
            buf.append(sent)
            buf_len = projected
    if buf and len(chunks) < max_chunks:
        chunks.append(" ".join(buf))
    return chunks[:max_chunks]


def normalize_fact_check_rating(rating: str | None) -> NewsStanceHint:
    """Map publisher textual rating strings into corroborating / contradicting / related."""
    if not rating:
        return "related"
    low = rating.lower().strip()
    if any(guard in low for guard in _NEGATED_FALSE_GUARDS):
        return "corroborating"
    if any(hint in low for hint in _FALSE_RATING_HINTS):
        return "contradicting"
    if any(hint in low for hint in _TRUE_RATING_HINTS):
        return "corroborating"
    return "related"


def _has_antonym_conflict(claim_words: set[str], passage_words: set[str]) -> bool:
    for left, right in _ANTONYM_PAIRS:
        if (claim_words & left and passage_words & right) or (
            claim_words & right and passage_words & left
        ):
            return True
    return False


def _infer_proper_noun_terms(claim_text: str, entities: Sequence[NamedEntity] | None) -> set[str]:
    inferred: set[str] = set()
    if entities:
        for ent in entities:
            inferred.update(tokenize_terms(ent.text))
    for match in re.finditer(r"[A-Za-z0-9-]+", claim_text):
        word = match.group(0)
        if (
            len(word) >= 2
            and word[0].isupper()
            and not _is_sentence_initial(claim_text, match.start())
        ):
            inferred.update(tokenize_terms(word))
    return inferred


def classify_stance(
    claim_or_query: str,
    passage_text: str,
    *,
    entities: Sequence[NamedEntity] | None = None,
    source_type: EvidenceSourceType = "news",
) -> NewsStanceHint:
    """Classify passage stance with negation, antonym, and background-context guards."""
    haystack = re.sub(r"\s+", " ", passage_text).lower().strip()
    if not haystack:
        return "related"

    negated_false = any(guard in haystack for guard in _NEGATED_FALSE_GUARDS)
    if not negated_false and any(cue in haystack for cue in _REFUTATION_CUES):
        return "contradicting"

    claim_terms = set(tokenize_terms(claim_or_query))
    entity_terms = _infer_proper_noun_terms(claim_or_query, entities)
    passage_terms = set(tokenize_terms(passage_text))
    shared_terms = claim_terms & passage_terms
    substantive_shared = shared_terms - _GENERIC_CORROBORATION_TERMS
    overlap = len(shared_terms)
    if overlap < 2:
        return "related"

    claim_raw_words = set(re.findall(r"[a-z]+", claim_or_query.lower()))
    passage_raw_words = set(re.findall(r"[a-z]+", haystack))
    if _has_antonym_conflict(claim_raw_words, passage_raw_words):
        return "contradicting"

    claim_neg = bool(claim_raw_words & _NEGATION_MARKERS)
    passage_neg = bool(passage_raw_words & _NEGATION_MARKERS)
    if not negated_false and claim_neg != passage_neg and overlap >= 3:
        return "contradicting"

    # Only block corroboration when both claim and passage cite a single conflicting event year.
    claim_years = set(re.findall(r"\b(?:19|20)\d{2}\b", claim_or_query))
    passage_years = set(re.findall(r"\b(?:19|20)\d{2}\b", passage_text))
    if len(claim_years) == 1 and len(passage_years) == 1 and claim_years != passage_years:
        return "related"

    # Require substantive domain overlap (exclude generic words like 'leaked'/'confirm').
    if len(substantive_shared) < 2:
        return "related"

    # Distinguish encyclopedic entity mentions from predicate/event corroboration.
    predicate_terms = (claim_terms - entity_terms) - _GENERIC_CORROBORATION_TERMS
    predicate_hits = len(predicate_terms & passage_terms)
    if source_type == "wikipedia":
        if (len(substantive_shared) >= 3 and predicate_hits >= 2) or (
            len(substantive_shared) >= 4 and predicate_hits >= 1
        ):
            return "corroborating"
        return "related"

    if predicate_terms and predicate_hits == 0:
        return "related"

    substantive_claim_count = max(1, len(claim_terms - _GENERIC_CORROBORATION_TERMS))
    coverage = len(substantive_shared) / substantive_claim_count
    if len(substantive_shared) < 3 and coverage < 0.22:
        return "related"

    return "corroborating"


def compute_bm25_scores(
    query_terms: list[str],
    documents: Sequence[str],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Compute Okapi BM25 relevance scores across a small retrieved passage corpus."""
    if not query_terms or not documents:
        return [0.0 for _ in documents]

    tokenized_docs = [tokenize_terms(doc) for doc in documents]
    doc_count = len(tokenized_docs)
    avgdl = sum(len(doc) for doc in tokenized_docs) / max(1, doc_count)
    if avgdl <= 0.0:
        return [0.0 for _ in documents]

    df: Counter[str] = Counter()
    for doc in tokenized_docs:
        df.update(set(doc))

    unique_q = list(dict.fromkeys(query_terms))
    scores: list[float] = []
    for doc_tokens in tokenized_docs:
        tf = Counter(doc_tokens)
        dl = len(doc_tokens)
        total = 0.0
        for term in unique_q:
            freq = tf.get(term, 0)
            if freq <= 0:
                continue
            n_q = df.get(term, 0)
            idf = math.log(1.0 + (doc_count - n_q + 0.5) / (n_q + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / avgdl))
            total += idf * ((freq * (k1 + 1.0)) / max(1e-9, denom))
        scores.append(total)
    return scores


logger = logging.getLogger(__name__)


class _NLIStanceScoreProtocol(Protocol):
    stance: NewsStanceHint


class NLIStancePredictorProtocol(Protocol):
    """Structural protocol for batched NLI cross-encoder stance scoring."""

    def is_available(self) -> bool: ...

    def predict_stance_batch(
        self, pairs: Sequence[tuple[str, str]]
    ) -> Sequence[_NLIStanceScoreProtocol]: ...


def _jaccard_similarity(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


_YEAR = re.compile(r"\b(?:18|19|20)\d{2}\b")


def evidence_date_weight(claim: str, passage: str, published_at: str | None) -> float:
    """Keep earlier editions as background when checking a dated recent event."""
    now = datetime.now(UTC).year
    claim_years = {int(year) for year in _YEAR.findall(claim)}
    recent_years = {year for year in claim_years if now - 2 <= year <= now + 2}
    if not recent_years:
        return 1.0
    published_year = _YEAR.match(published_at or "")
    if published_year and int(published_year[0]) < min(recent_years) - 1:
        return 0.25
    passage_years = {int(year) for year in _YEAR.findall(passage)}
    if passage_years and not passage_years.intersection(recent_years):
        if max(passage_years) < min(recent_years) - 1 or len(passage_years) == 1:
            return 0.25
    return 1.0


def rerank_evidence_passages(
    claims: list[tuple[str, float]],
    candidates: Sequence[RawCandidatePassage],
    *,
    entities: Sequence[NamedEntity] | None = None,
    limit: int = 8,
    nli_classifier: NLIStancePredictorProtocol | None = None,
) -> list[EvidencePassage]:
    """Score retrieved passages via BM25 + entity coverage, deduplicate via MMR, and assign IDs."""
    if not candidates or not claims:
        return []

    corpus_texts = [f"{cand.title} {cand.snippet}" for cand in candidates]
    claim_term_sets = [tokenize_terms(claim_text) for claim_text, _ in claims]
    entity_terms = {tok for ent in (entities or ()) for tok in tokenize_terms(ent.text)}

    per_claim_bm25 = [compute_bm25_scores(q_terms, corpus_texts) for q_terms in claim_term_sets]

    scored_rows: list[tuple[float, int, NewsStanceHint, RawCandidatePassage]] = []
    for cand_idx, cand in enumerate(candidates):
        doc_text = corpus_texts[cand_idx]
        doc_terms = set(tokenize_terms(doc_text))
        best_claim_idx = 0
        best_raw_score = -1.0

        for claim_idx, q_terms in enumerate(claim_term_sets):
            if not q_terms:
                continue
            bm25_raw = per_claim_bm25[claim_idx][cand_idx]
            bm25_norm = bm25_raw / (bm25_raw + 2.2) if bm25_raw > 0 else 0.0
            q_set = set(q_terms)
            coverage = len(q_set & doc_terms) / max(1, len(q_set))
            ent_cov = (
                len(entity_terms & doc_terms) / max(1, len(entity_terms))
                if entity_terms
                else coverage
            )
            prior = _SOURCE_PRIOR.get(cand.source_type, 0.03)
            claim_weight = 0.05 * claims[claim_idx][1]
            combined = min(
                0.99,
                (0.55 * bm25_norm) + (0.24 * coverage) + (0.11 * ent_cov) + prior + claim_weight,
            )
            if cand.source_type == "reference" and len(q_set & doc_terms) >= 1:
                combined = max(0.42, combined)
            if cand.source_type in {"news", "fact_check"}:
                weight = evidence_date_weight(claims[claim_idx][0], doc_text, cand.published_at)
                if weight < 1.0:
                    # Older editions may be displayed after eligible evidence.
                    combined = min(0.27, max(0.25, combined * 0.40)) if combined >= 0.40 else 0.0
            if combined > best_raw_score:
                best_raw_score = combined
                best_claim_idx = claim_idx

        best_claim_text = claims[best_claim_idx][0]
        if (
            cand.source_type in {"news", "fact_check"}
            and evidence_date_weight(best_claim_text, doc_text, cand.published_at) < 1.0
        ):
            stance = "related"
        elif cand.explicit_stance is not None:
            stance = cand.explicit_stance
        else:
            stance = classify_stance(
                best_claim_text,
                doc_text,
                entities=entities,
                source_type=cand.source_type,
            )

        final_score = round(max(0.05, best_raw_score), 4)
        if final_score < 0.25 and cand.source_type != "fact_check":
            continue
        scored_rows.append((final_score, best_claim_idx, stance, cand))

    scored_rows.sort(key=lambda row: row[0], reverse=True)

    # MMR-style duplicate suppression across high-overlap titles/snippets.
    selected: list[tuple[float, int, NewsStanceHint, RawCandidatePassage]] = []
    selected_term_sets: list[tuple[set[str], str | None]] = []
    for row in scored_rows:
        cand_terms = set(tokenize_terms(f"{row[3].title} {row[3].snippet}"))
        publisher = row[3].publisher
        if any(
            _jaccard_similarity(cand_terms, prev) >= (0.72 if publisher == old_pub else 0.90)
            for prev, old_pub in selected_term_sets
        ):
            continue
        selected.append(row)
        selected_term_sets.append((cand_terms, publisher))
        if len(selected) >= limit:
            break

    stance_confidences: dict[int, float] = {}
    # Refine stance on final non-explicit passages with local NLI cross-encoder when available.
    if nli_classifier is not None and selected:
        try:
            if nli_classifier.is_available():
                nli_indices: list[int] = []
                nli_pairs: list[tuple[str, str]] = []
                for idx, (_score, claim_idx, _stance, cand) in enumerate(selected):
                    if cand.explicit_stance is not None:
                        continue
                    title_clean = cand.title.strip()
                    snippet_clean = cand.snippet.strip()
                    premise = (
                        title_clean
                        if not snippet_clean or snippet_clean == title_clean
                        else f"{title_clean}. {snippet_clean}"
                    )
                    claim = claims[claim_idx][0]
                    if (
                        cand.source_type == "news"
                        and evidence_date_weight(claim, premise, cand.published_at) < 1.0
                    ):
                        continue
                    shared = set(tokenize_terms(claim)) & set(tokenize_terms(premise))
                    if len(shared) < 2 and cand.source_type != "reference":
                        continue
                    nli_indices.append(idx)
                    nli_pairs.append((premise, claim))

                if nli_pairs:
                    nli_results = nli_classifier.predict_stance_batch(nli_pairs)
                    if len(nli_results) == len(nli_indices):
                        for pos, nli_score in zip(nli_indices, nli_results, strict=True):
                            rel_score, claim_idx, _old_stance, cand = selected[pos]
                            strength = getattr(nli_score, "confidence", 0.0)
                            selected[pos] = (rel_score, claim_idx, nli_score.stance, cand)
                            if nli_score.stance != "related" and strength:
                                stance_confidences[pos] = strength
        except ModelChecksumError:
            raise
        except Exception as exc:
            logger.warning(
                "NLI stance refinement failed cleanly; keeping heuristic stance.",
                extra={"error_type": type(exc).__name__},
            )

    passages: list[EvidencePassage] = []
    for idx, (rel_score, claim_idx, stance, cand) in enumerate(selected, start=1):
        passages.append(
            EvidencePassage(
                id=f"E{idx}",
                source_type=cand.source_type,
                provider=cand.provider,
                title=cand.title[:500],
                snippet=cand.snippet[:1000],
                url=cand.url[:2048] if cand.url else None,
                publisher=cand.publisher[:255] if cand.publisher else None,
                published_at=cand.published_at[:64] if cand.published_at else None,
                relevance_score=rel_score,
                stance_confidence=stance_confidences.get(idx - 1),
                stance=stance,
                matched_claim_index=claim_idx,
                rating=cand.rating[:255] if cand.rating else None,
            )
        )
    return passages


def _decisive_confidence(claim: str, passages: Sequence[EvidencePassage]) -> float | None:
    """Estimate confidence from direct stance strength and independent publishers."""
    claim_terms = set(tokenize_terms(claim))
    by_publisher: dict[str, float] = {}
    for passage in passages:
        if not passage.url or passage.relevance_score < 0.32:
            continue
        host = urlsplit(passage.url).hostname
        if not host:
            continue
        publisher = (passage.publisher or host.removeprefix("www.")).casefold()
        if passage.source_type == "fact_check":
            match = re.match(r'Claim checked: "([^"]+)"', passage.snippet)
            checked_terms = set(tokenize_terms(match[1] if match else passage.title))
            if (
                normalize_fact_check_rating(passage.rating) == passage.stance
                and _jaccard_similarity(claim_terms, checked_terms) >= 0.72
            ):
                return round(min(0.95, 0.76 + 0.20 * passage.relevance_score), 4)
        strength = passage.stance_confidence
        if passage.source_type == "reference" and strength is not None and strength >= 0.78:
            return round(min(0.95, 0.50 + 0.45 * strength), 4)
        if strength is None:
            strength = passage.relevance_score
        if strength >= 0.50:
            by_publisher[publisher] = max(by_publisher.get(publisher, 0.0), strength)
    strongest = sorted(by_publisher.values(), reverse=True)[:3]
    if len(strongest) < 2:
        return None
    return round(min(0.95, 0.48 + 0.42 * sum(strongest) / len(strongest)), 4)


def evaluate_claims_and_synthesize(
    claims: list[tuple[str, float]],
    passages: Sequence[EvidencePassage],
) -> tuple[list[ClaimVerificationItem], EvidenceVerdict, float | None, str | None]:
    """Aggregate passage stances per claim and synthesize a strictly grounded RAG summary."""
    if not claims:
        return [], "unverified", None, None

    claim_items: list[ClaimVerificationItem] = []
    refuted_count = 0
    contested_count = 0
    supported_count = 0
    decisive_scores: list[float] = []

    for claim_idx, (claim_text, cw_score) in enumerate(claims):
        linked = [p for p in passages if p.matched_claim_index == claim_idx]
        sup = [p for p in linked if p.stance == "corroborating" and p.relevance_score >= 0.32]
        con = [p for p in linked if p.stance == "contradicting" and p.relevance_score >= 0.32]
        rel = [p for p in linked if p not in sup and p not in con]
        support_score = _decisive_confidence(claim_text, sup)
        refute_score = _decisive_confidence(claim_text, con)

        if support_score is not None and refute_score is not None:
            c_status: ClaimVerificationStatus = "contested"
            contested_count += 1
        elif refute_score is not None:
            c_status = "refuted"
            refuted_count += 1
            decisive_scores.append(refute_score)
        elif support_score is not None:
            c_status = "supported"
            supported_count += 1
            decisive_scores.append(support_score)
        else:
            c_status = "unverified"

        evidence_ids = list(dict.fromkeys(p.id for p in [*sup[:1], *con[:1], *linked]))[:4]
        refs = ", ".join(f"[{eid}]" for eid in evidence_ids)
        if c_status == "refuted":
            rationale = (
                f"Directly contradicted by the strongest cited evidence ({refs})."
                if refs
                else "Contradicted by retrieved fact-check/news evidence."
            )
        elif c_status == "contested":
            rationale = (
                f"Conflicting signals across retrieved evidence ({refs}): "
                f"{len(sup)} supporting vs. {len(con)} contradicting."
            )
        elif c_status == "supported":
            rationale = f"Directly supported by the strongest cited evidence ({refs})."
        elif sup or con:
            rationale = f"Potential evidence ({refs}) lacks sufficiently strong corroboration."
        elif refs:
            rationale = (
                f"Retrieved background/related coverage ({refs}), but none directly "
                "confirmed or refuted the core assertion."
            )
        else:
            rationale = "No directly matching external evidence passages were retrieved."

        claim_items.append(
            ClaimVerificationItem(
                claim_text=claim_text[:1000],
                check_worthiness=cw_score,
                status=c_status,
                supporting_count=len(sup),
                contradicting_count=len(con),
                related_count=len(rel),
                evidence_ids=evidence_ids,
                rationale=rationale[:600],
            )
        )

    if contested_count > 0 or (refuted_count > 0 and supported_count > 0):
        overall: EvidenceVerdict = "contested"
    elif refuted_count > 0:
        overall = "refuted"
    elif supported_count == len(claim_items) and supported_count > 0:
        overall = "supported"
    elif supported_count > 0:
        overall = "partially_supported"
    else:
        overall = "unverified"

    if not passages:
        return (
            claim_items,
            overall,
            None,
            (
                f"Extracted {len(claim_items)} claim(s), but external retrieval returned no "
                "matching passages to corroborate or refute them."
            ),
        )

    confidence = min(decisive_scores) if overall in {"supported", "refuted"} else None

    lead_refs = ", ".join(f"[{p.id}]" for p in passages[:3])
    providers = ", ".join(dict.fromkeys(p.provider for p in passages[:4]))
    top_p = passages[0]
    lead_note = (
        f"Top match [{top_p.id}] ({top_p.publisher or top_p.provider}"
        + (f", rated '{top_p.rating}'" if top_p.rating else f", stance: {top_p.stance}")
        + f"): {top_p.title}"
    )

    if overall == "refuted":
        verdict_phrase = "Retrieved sources refute or contradict the primary claim(s)"
    elif overall == "contested":
        verdict_phrase = "Retrieved sources present conflicting evidence across claims"
    elif overall == "supported":
        verdict_phrase = "Retrieved sources corroborate the extracted claim(s)"
    elif overall == "partially_supported":
        verdict_phrase = "Retrieved sources corroborate at least one extracted claim"
    else:
        verdict_phrase = "Retrieved sources provide background context without direct confirmation"

    summary = (
        f"{verdict_phrase} across {len(passages)} ranked passage(s) from {providers} "
        f"({lead_refs}). {lead_note}."
        + (
            " Evidence confidence weighs direct stance strength and independent publishers "
            "or a directly matched fact-check or authoritative reference."
            if confidence is not None
            else ""
        )
    )[:1500]
    return claim_items, overall, confidence, summary
