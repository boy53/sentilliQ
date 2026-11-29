"""Protocol contract for the Geospatial Intelligence service."""

from collections.abc import Sequence
from typing import Protocol

from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NamedEntity
from shared.contracts.vision import GPSCoordinates


class GeolocationServiceProtocol(Protocol):
    """Domain service interface for geoparsing, disambiguation, and geocoding."""

    def analyze(
        self,
        *,
        entities: Sequence[NamedEntity] | None = None,
        user_text: str | None = None,
        ocr_text: str | None = None,
        exif_gps: GPSCoordinates | None = None,
    ) -> GeolocationResult:
        """Resolve geographical mentions and EXIF GPS into a GeolocationResult."""
