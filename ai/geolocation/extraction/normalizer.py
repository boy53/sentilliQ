"""Toponym normalization, plausibility filtering, and geographic alias tables."""

import re
import unicodedata

COUNTRY_NAME_TO_ISO2: dict[str, str] = {
    "united states": "US",
    "united states of america": "US",
    "usa": "US",
    "us": "US",
    "u.s.": "US",
    "u.s.a.": "US",
    "america": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "u.k.": "GB",
    "great britain": "GB",
    "britain": "GB",
    "england": "GB",
    "scotland": "GB",
    "wales": "GB",
    "united arab emirates": "AE",
    "uae": "AE",
    "u.a.e.": "AE",
    "switzerland": "CH",
    "france": "FR",
    "germany": "DE",
    "canada": "CA",
    "ukraine": "UA",
    "russia": "RU",
    "russian federation": "RU",
    "china": "CN",
    "india": "IN",
    "pakistan": "PK",
    "israel": "IL",
    "palestine": "PS",
    "egypt": "EG",
    "japan": "JP",
    "australia": "AU",
    "brazil": "BR",
    "mexico": "MX",
    "spain": "ES",
    "italy": "IT",
    "turkey": "TR",
    "turkiye": "TR",
    "türkiye": "TR",
    "iran": "IR",
    "syria": "SY",
    "lebanon": "LB",
    "jordan": "JO",
    "georgia": "GE",
    "poland": "PL",
    "netherlands": "NL",
    "belgium": "BE",
    "sweden": "SE",
    "norway": "NO",
    "south korea": "KR",
    "north korea": "KP",
    "taiwan": "TW",
    "saudi arabia": "SA",
    "south africa": "ZA",
    "nigeria": "NG",
    "kenya": "KE",
    "argentina": "AR",
    "chile": "CL",
    "colombia": "CO",
    "indonesia": "ID",
    "philippines": "PH",
    "vietnam": "VN",
    "thailand": "TH",
    "greece": "GR",
    "austria": "AT",
    "ireland": "IE",
    "portugal": "PT",
    "new zealand": "NZ",
    "singapore": "SG",
}

ISO2_TO_COUNTRY_NAME: dict[str, str] = {
    "US": "United States",
    "GB": "United Kingdom",
    "AE": "United Arab Emirates",
    "CH": "Switzerland",
    "FR": "France",
    "DE": "Germany",
    "CA": "Canada",
    "UA": "Ukraine",
    "RU": "Russia",
    "CN": "China",
    "IN": "India",
    "PK": "Pakistan",
    "IL": "Israel",
    "PS": "Palestine",
    "EG": "Egypt",
    "JP": "Japan",
    "AU": "Australia",
    "BR": "Brazil",
    "MX": "Mexico",
    "ES": "Spain",
    "IT": "Italy",
    "TR": "Turkey",
    "IR": "Iran",
    "SY": "Syria",
    "LB": "Lebanon",
    "JO": "Jordan",
    "GE": "Georgia",
    "PL": "Poland",
    "NL": "Netherlands",
    "BE": "Belgium",
    "SE": "Sweden",
    "NO": "Norway",
    "KR": "South Korea",
    "KP": "North Korea",
    "TW": "Taiwan",
    "SA": "Saudi Arabia",
    "ZA": "South Africa",
    "NG": "Nigeria",
    "KE": "Kenya",
    "AR": "Argentina",
    "CL": "Chile",
    "CO": "Colombia",
    "ID": "Indonesia",
    "PH": "Philippines",
    "VN": "Vietnam",
    "TH": "Thailand",
    "GR": "Greece",
    "AT": "Austria",
    "IE": "Ireland",
    "PT": "Portugal",
    "NZ": "New Zealand",
    "SG": "Singapore",
}

US_STATE_NAMES: dict[str, str] = {
    "alabama": "Alabama",
    "alaska": "Alaska",
    "arizona": "Arizona",
    "arkansas": "Arkansas",
    "california": "California",
    "colorado": "Colorado",
    "connecticut": "Connecticut",
    "delaware": "Delaware",
    "florida": "Florida",
    "georgia": "Georgia",
    "hawaii": "Hawaii",
    "idaho": "Idaho",
    "illinois": "Illinois",
    "indiana": "Indiana",
    "iowa": "Iowa",
    "kansas": "Kansas",
    "kentucky": "Kentucky",
    "louisiana": "Louisiana",
    "maine": "Maine",
    "maryland": "Maryland",
    "massachusetts": "Massachusetts",
    "michigan": "Michigan",
    "minnesota": "Minnesota",
    "mississippi": "Mississippi",
    "missouri": "Missouri",
    "montana": "Montana",
    "nebraska": "Nebraska",
    "nevada": "Nevada",
    "new hampshire": "New Hampshire",
    "new jersey": "New Jersey",
    "new mexico": "New Mexico",
    "new york": "New York",
    "north carolina": "North Carolina",
    "north dakota": "North Dakota",
    "ohio": "Ohio",
    "oklahoma": "Oklahoma",
    "oregon": "Oregon",
    "pennsylvania": "Pennsylvania",
    "rhode island": "Rhode Island",
    "south carolina": "South Carolina",
    "south dakota": "South Dakota",
    "tennessee": "Tennessee",
    "texas": "Texas",
    "utah": "Utah",
    "vermont": "Vermont",
    "virginia": "Virginia",
    "washington": "Washington",
    "west virginia": "West Virginia",
    "wisconsin": "Wisconsin",
    "wyoming": "Wyoming",
}

AMBIGUOUS_BARE_TOPONYMS: frozenset[str] = frozenset(
    {
        "alexandria",
        "arlington",
        "cambridge",
        "clinton",
        "columbia",
        "franklin",
        "georgia",
        "jordan",
        "london",
        "madison",
        "paris",
        "portland",
        "richmond",
        "salem",
        "springfield",
        "tripoli",
        "valencia",
        "victoria",
        "washington",
    }
)

_PLACE_ABBREV_EXPANSIONS: dict[str, str] = {
    "u.s.": "United States",
    "u.s": "United States",
    "u.s.a.": "United States",
    "u.s.a": "United States",
    "usa": "United States",
    "u.k.": "United Kingdom",
    "u.k": "United Kingdom",
    "uk": "United Kingdom",
    "u.a.e.": "United Arab Emirates",
    "u.a.e": "United Arab Emirates",
    "uae": "United Arab Emirates",
    "nyc": "New York City",
    "washington dc": "Washington, D.C.",
    "washington d.c.": "Washington, D.C.",
    "washington d.c": "Washington, D.C.",
}

_NON_PLACE_STOPWORDS: frozenset[str] = frozenset(
    {
        "abroad",
        "ai",
        "api",
        "city",
        "country",
        "cpu",
        "csv",
        "dl",
        "downtown",
        "earth",
        "global",
        "gpu",
        "here",
        "home",
        "html",
        "http",
        "https",
        "internet",
        "json",
        "like",
        "likes",
        "llm",
        "local",
        "ml",
        "nationwide",
        "nlp",
        "ocr",
        "online",
        "pdf",
        "rag",
        "reply",
        "repost",
        "retweet",
        "saas",
        "sdk",
        "share",
        "sponsored",
        "sql",
        "state",
        "there",
        "today",
        "tomorrow",
        "ui",
        "uri",
        "url",
        "ux",
        "world",
        "yaml",
        "yesterday",
    }
)

_SPACE_RE = re.compile(r"\s+")
_POSSESSIVE_RE = re.compile(r"(?:'s|\u2019s)$", re.IGNORECASE)
_LEADING_THE_RE = re.compile(r"^the\s+", re.IGNORECASE)
_URL_RE = re.compile(r"(?:https?://|www\.)", re.IGNORECASE)
_HANDLE_OR_TAG_RE = re.compile(r"^[#@]\S+")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_HAS_ALPHA_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
_NUMERIC_OR_CLOCK_RE = re.compile(r"^[\d\s:%.,+\-/()]+$")


def normalize_place_name(raw_name: str) -> str:
    """Clean punctuation/possessives and expand canonical place abbreviations."""
    cleaned = unicodedata.normalize("NFC", raw_name).strip()
    cleaned = cleaned.strip("\"'`()[]{}<>.,;:!?")
    cleaned = _SPACE_RE.sub(" ", cleaned).strip()
    if not cleaned:
        return ""

    cleaned = _POSSESSIVE_RE.sub("", cleaned).strip()
    cleaned = _LEADING_THE_RE.sub("", cleaned).strip()
    cleaned = cleaned.strip("\"'`.,;:!?")
    cleaned = _SPACE_RE.sub(" ", cleaned).strip()
    if not cleaned:
        return ""

    lowered = cleaned.lower()
    if lowered in _PLACE_ABBREV_EXPANSIONS:
        return _PLACE_ABBREV_EXPANSIONS[lowered]
    return cleaned


def is_plausible_location_mention(raw_text: str) -> bool:
    """Reject URLs, handles, hashtags, numeric/clock tokens, and non-place words."""
    normalized = normalize_place_name(raw_text)
    if len(normalized) < 2 or len(normalized) > 200:
        return False
    if _URL_RE.search(normalized) or _HANDLE_OR_TAG_RE.match(raw_text.strip()):
        return False
    if _EMAIL_RE.match(normalized):
        return False
    if _NUMERIC_OR_CLOCK_RE.match(normalized):
        return False
    if not _HAS_ALPHA_RE.search(normalized):
        return False
    if normalized.lower() in _NON_PLACE_STOPWORDS:
        return False
    return True


def infer_country_iso2(text: str) -> str | None:
    """Resolve an exact country name or alias to an uppercase ISO-2 code if unambiguous."""
    key = normalize_place_name(text).lower()
    if not key:
        return None
    if key == "georgia":
        # Ambiguous between sovereign country Georgia (GE) and US state Georgia.
        return None
    return COUNTRY_NAME_TO_ISO2.get(key)


def make_geocode_cache_key(
    normalized_name: str,
    *,
    qualifier: str | None = None,
    country_bias: str | None = None,
) -> str:
    """Build deterministic lowercase cache key for geocoding lookups."""
    norm_place = normalize_place_name(normalized_name).lower()
    norm_qual = normalize_place_name(qualifier or "").lower()
    norm_cc = (country_bias or "").strip().upper()
    return f"{norm_place}|{norm_qual}|{norm_cc}"
