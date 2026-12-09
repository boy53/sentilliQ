"""Text normalization, conservative UI-chrome stripping, and token counting."""

import re
import unicodedata

from shared.contracts.enums import InputType
from shared.contracts.ocr import BoundingBox

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACE_RE = re.compile(r"[ \t\r\f\v]+")
_ALPHA_TOKEN_RE = re.compile(r"[A-Za-z]+")

_CLOCK_ONLY_RE = re.compile(
    r"^(?:\d{1,2}:\d{2}(?:\s?[APap][Mm])?|\d{1,2}\.\d{2}\s?[APap][Mm])$"
)
_LEADING_CLOCK_RE = re.compile(
    r"^(?:\d{1,2}:\d{2}(?:\s?[APap][Mm])?|\d{1,2}\.\d{2}\s?[APap][Mm])\s+(?=\S)"
)
_CARRIER_BADGE_RE = re.compile(r"^(?:5G|4G|3G|LTE|VoLTE|Wi-?Fi)$", re.IGNORECASE)
_BATTERY_BADGE_RE = re.compile(r"^\d{1,3}%$")
_SOCIAL_ACTION_RE = re.compile(
    r"^(?:reply|replies|retweet|retweets|repost|reposts|quote|quotes|like|likes|"
    r"share|shares|bookmark|follow|following|subscribe|subscribed|sponsored|promoted|"
    r"translate post|see translation|view all(?:\s+\d+)?\s+comments?|"
    r"add a comment\.{0,3})$",
    re.IGNORECASE,
)
_COMPOSITE_UI_TOKEN_RE = re.compile(
    r"\b(?:\d+(?:[.,]\d+)?[KkMmBb]?\s+(?:likes?|retweets?|reposts?|views?|comments?|"
    r"shares?|replies|followers|following)|"
    r"(?:likes?|retweets?|reposts?|views?|comments?|shares?|replies|followers|following)\s+\d+(?:[.,]\d+)?[KkMmBb]?|"
    r"\d+\s*(?:s|m|h|d|w|mo|yr|sec|secs|min|mins|hr|hrs|days?)(?:\s+ago)?|"
    r"reply|replies|retweets?|reposts?|quotes?|likes?|shares?|bookmark|subscribe[sd]?|"
    r"sponsored|promoted|follow(?:ing)?)\b",
    re.IGNORECASE,
)
_TRAILING_COMPOSITE_UI_RE = re.compile(
    r"(?:\s+[-|•·]?\s*(?:\d+(?:[.,]\d+)?[KkMmBb]?\s+(?:likes?|retweets?|reposts?|views?|comments?|shares?|replies|followers|following)|"
    r"(?:likes?|retweets?|reposts?|views?|comments?|shares?|replies|followers|following)\s+\d+(?:[.,]\d+)?[KkMmBb]?|"
    r"reply|replies|retweets?|reposts?|quotes?|likes?|shares?|bookmark|subscribe[sd]?|sponsored|promoted|follow(?:ing)?)){2,}$"
    r"|(?:\s+[-|•·]?\s*(?:\d+(?:[.,]\d+)?[KkMmBb]?\s+(?:likes?|retweets?|reposts?|views?|comments?|shares?|replies|followers|following)|"
    r"(?:likes?|retweets?|reposts?|views?|comments?|shares?|replies|followers|following)\s+\d+(?:[.,]\d+)?[KkMmBb]?))+$",
    re.IGNORECASE,
)
_ENGAGEMENT_COUNT_RE = re.compile(
    r"^\d+(?:[.,]\d+)?[KkMmBb]?\s+(?:likes?|retweets?|reposts?|views?|comments?|"
    r"shares?|replies|followers|following)$",
    re.IGNORECASE,
)
_RELATIVE_TIME_RE = re.compile(
    r"^\d+\s*(?:s|m|h|d|w|mo|yr|sec|secs|min|mins|hr|hrs|days?|hrs?)"
    r"(?:\s+ago)?$",
    re.IGNORECASE,
)
_TRAILING_ACTION_RE = re.compile(
    r"(?:\s+[-|•·]?\s*(?:reply|retweet|repost|like|share|sponsored|promoted))+$",
    re.IGNORECASE,
)


def normalize_ocr_text(text: str) -> str:
    """Apply Unicode NFC normalization and collapse control/repeated whitespace."""
    normalized = unicodedata.normalize("NFC", text)
    normalized = _CTRL_RE.sub(" ", normalized)
    normalized = normalized.replace("\u200b", "").replace("\ufeff", "")
    normalized = _SPACE_RE.sub(" ", normalized)
    return normalized.strip()


def is_ui_chrome_region(
    text: str,
    *,
    bbox: BoundingBox,
    image_width: int,
    image_height: int,
    input_type: InputType,
) -> bool:
    """Return True when a standalone box represents social-media or device UI chrome."""
    cleaned = normalize_ocr_text(text)
    if not cleaned:
        return True

    if _CLOCK_ONLY_RE.match(cleaned):
        return True
    if _CARRIER_BADGE_RE.match(cleaned):
        return True
    if _SOCIAL_ACTION_RE.match(cleaned):
        return True
    if _ENGAGEMENT_COUNT_RE.match(cleaned):
        return True
    if _RELATIVE_TIME_RE.match(cleaned):
        return True
    if _COMPOSITE_UI_TOKEN_RE.search(cleaned):
        remainder = _COMPOSITE_UI_TOKEN_RE.sub(" ", cleaned).strip(" -|•·.,:/\\()[]{}")
        if not remainder:
            return True

    # Only treat bare percentage tokens (e.g. "98%") as battery chrome in the top bar.
    if (
        input_type in {InputType.SCREENSHOT, InputType.IMAGE}
        and image_height > 0
        and image_width > 0
        and len(cleaned) <= 4
        and _BATTERY_BADGE_RE.match(cleaned)
        and (bbox.y_max / float(image_height)) <= 0.12
    ):
        return True

    return False


def strip_inline_ui_chrome(text: str) -> tuple[str, int]:
    """Strip obvious leading clock stamps or trailing social UI chrome from a line."""
    cleaned = normalize_ocr_text(text)
    if not cleaned:
        return "", 0

    stripped_count = 0
    candidate = _LEADING_CLOCK_RE.sub("", cleaned, count=1).strip()
    if candidate != cleaned:
        stripped_count += 1
        cleaned = candidate

    candidate = _TRAILING_COMPOSITE_UI_RE.sub("", cleaned).strip()
    if candidate and candidate != cleaned:
        stripped_count += 1
        cleaned = candidate

    candidate = _TRAILING_ACTION_RE.sub("", cleaned).strip()
    if candidate and candidate != cleaned:
        stripped_count += 1
        cleaned = candidate

    return cleaned, stripped_count


def count_alphabetic_tokens(text: str) -> int:
    """Count ASCII alphabetic word tokens to align with NLP short-text guardrails."""
    return len(_ALPHA_TOKEN_RE.findall(text))
