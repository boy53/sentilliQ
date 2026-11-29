"""Geodesic distance error and Acc@km evaluation helpers for ai/geolocation."""

from collections.abc import Sequence
from dataclasses import dataclass

from ai.geolocation.resolution.disambiguator import geodesic_distance_km


@dataclass(frozen=True, slots=True)
class GeoparsingEvalSummary:
    """Aggregate offline geoparsing accuracy and coordinate error statistics."""

    total_items: int
    resolved_items: int
    mean_error_km: float | None
    median_error_km: float | None
    accuracy_at_25km: float
    accuracy_at_161km: float


def compute_geoparsing_metrics(
    predictions: Sequence[tuple[float, float] | None],
    references: Sequence[tuple[float, float]],
) -> GeoparsingEvalSummary:
    """Evaluate predicted (lat, lon) pairs against gold coordinates in kilometers."""
    if len(predictions) != len(references):
        raise ValueError("predictions and references must have equal length.")
    total = len(references)
    if total == 0:
        return GeoparsingEvalSummary(
            total_items=0,
            resolved_items=0,
            mean_error_km=None,
            median_error_km=None,
            accuracy_at_25km=0.0,
            accuracy_at_161km=0.0,
        )

    errors: list[float] = []
    within_25 = 0
    within_161 = 0
    for pred, ref in zip(predictions, references, strict=True):
        if pred is None:
            continue
        dist = geodesic_distance_km(pred[0], pred[1], ref[0], ref[1])
        errors.append(dist)
        if dist <= 25.0:
            within_25 += 1
        if dist <= 161.0:
            within_161 += 1

    if not errors:
        return GeoparsingEvalSummary(
            total_items=total,
            resolved_items=0,
            mean_error_km=None,
            median_error_km=None,
            accuracy_at_25km=0.0,
            accuracy_at_161km=0.0,
        )

    sorted_err = sorted(errors)
    mid = len(sorted_err) // 2
    median_val = (
        sorted_err[mid]
        if len(sorted_err) % 2 == 1
        else 0.5 * (sorted_err[mid - 1] + sorted_err[mid])
    )
    return GeoparsingEvalSummary(
        total_items=total,
        resolved_items=len(errors),
        mean_error_km=round(sum(errors) / float(len(errors)), 3),
        median_error_km=round(median_val, 3),
        accuracy_at_25km=round(within_25 / float(total), 4),
        accuracy_at_161km=round(within_161 / float(total), 4),
    )
