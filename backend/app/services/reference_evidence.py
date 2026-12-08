"""Search a small index of attributed, stable primary-source summaries."""

import re

from app.services.rag_retrieval import RawCandidatePassage

# Entries are source summaries. The same evidence can support, refute, or be
# irrelevant to a submitted claim according to the normal stance classifier.
_REFERENCES = (
    (
        r"\beiffel tower\b",
        "Eiffel Tower",
        "Société d’Exploitation de la Tour Eiffel",
        "https://www.toureiffel.paris/en/the-monument/key-figures",
        "The Eiffel Tower was built in Paris for the 1889 World's Fair and completed on "
        "March 31, 1889. The monument welcomes about 6.5 million visitors annually, "
        "placing it among the most visited monuments in the world.",
    ),
    (
        r"\beiffel tower\b",
        "Paris, Banks of the Seine",
        "UNESCO World Heritage Centre",
        "https://whc.unesco.org/en/urban-heritage-atlas/Paris/",
        "The Eiffel Tower in Paris was built for the 1889 Exposition Universelle "
        "(World's Fair). Its lattice structure is made from puddled iron.",
    ),
    (
        r"\bmoon\b",
        "Moon Facts",
        "NASA Science",
        "https://science.nasa.gov/moon/facts/",
        "The Moon has a solid, rocky crust, a mantle made mainly of minerals, and an "
        "iron core. The lunar surface is covered by powdery dust, rock, and debris.",
    ),
    (
        r"\bmoon\b",
        "Moon Composition",
        "NASA Science",
        "https://science.nasa.gov/moon/composition/",
        "Lunar rock and soil samples contain igneous rocks, mineral fragments, and impact "
        "and volcanic glasses. Researchers study the Moon's composition using samples "
        "from several missions and remote observations.",
    ),
)


def find_reference_passages(claims: list[tuple[str, float]]) -> list[RawCandidatePassage]:
    """Retrieve matching reference documents with their original citations."""
    return [
        RawCandidatePassage(
            source_type="reference",
            provider="Primary-source reference index",
            title=title,
            snippet=summary,
            url=url,
            publisher=publisher,
            published_at=None,
        )
        for topic, title, publisher, url, summary in _REFERENCES
        if any(re.search(topic, claim, re.IGNORECASE) for claim, _ in claims)
    ]
