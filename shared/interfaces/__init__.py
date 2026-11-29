"""Shared typing.Protocol service interfaces."""

from shared.interfaces.fusion_service import FusionServiceProtocol
from shared.interfaces.geo_service import GeolocationServiceProtocol
from shared.interfaces.geocoder import (
    CachedGeocodeEntry,
    GeocodeCandidateRecord,
    GeocodingCacheProtocol,
)
from shared.interfaces.nlp_service import NLPServiceProtocol
from shared.interfaces.ocr_service import OCRServiceProtocol
from shared.interfaces.video_sampler import SampledVideoBundle, VideoFrameSamplerProtocol
from shared.interfaces.vision_service import SampledFrame, VisionServiceProtocol

__all__ = [
    "CachedGeocodeEntry",
    "FusionServiceProtocol",
    "GeocodeCandidateRecord",
    "GeocodingCacheProtocol",
    "GeolocationServiceProtocol",
    "NLPServiceProtocol",
    "OCRServiceProtocol",
    "SampledFrame",
    "SampledVideoBundle",
    "VideoFrameSamplerProtocol",
    "VisionServiceProtocol",
]
