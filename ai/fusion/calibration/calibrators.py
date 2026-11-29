"""Logit temperature scaling and confidence-shrinkage probability calibrators."""

import math


def clamp_probability(prob: float, *, eps: float = 1e-6) -> float:
    """Clamp a probability cleanly into (eps, 1.0 - eps) to avoid log(0)."""
    return max(eps, min(1.0 - eps, float(prob)))


def logit(prob: float) -> float:
    """Compute log-odds logit(p) safely on clamped probability."""
    p = clamp_probability(prob)
    return math.log(p / (1.0 - p))


def sigmoid(value: float) -> float:
    """Compute numerically stable logistic sigmoid(z) in [0.0, 1.0]."""
    if value >= 0.0:
        exp_neg = math.exp(-value)
        return 1.0 / (1.0 + exp_neg)
    exp_pos = math.exp(value)
    return exp_pos / (1.0 + exp_pos)


def apply_temperature_scaling(score: float, temperature: float = 1.0) -> float:
    """Scale a risk probability in logit space by 1 / temperature."""
    if temperature <= 0.0:
        raise ValueError("temperature must be strictly positive.")
    bounded = max(0.0, min(1.0, float(score)))
    if abs(temperature - 1.0) < 1e-9:
        return round(bounded, 4)
    scaled = sigmoid(logit(bounded) / float(temperature))
    return round(max(0.0, min(1.0, scaled)), 4)


def apply_confidence_shrinkage(
    score: float,
    confidence: float,
    *,
    gamma: float = 0.0,
) -> float:
    """Pull uncertain module scores smoothly toward neutral 0.50 when gamma > 0."""
    bounded = max(0.0, min(1.0, float(score)))
    if gamma <= 0.0:
        return round(bounded, 4)
    conf = max(0.0, min(1.0, float(confidence)))
    alpha = conf**gamma
    blended = (alpha * bounded) + ((1.0 - alpha) * 0.50)
    return round(max(0.0, min(1.0, blended)), 4)


def calibrate_modality_score(
    raw_score: float,
    *,
    confidence: float,
    temperature: float = 1.0,
    shrinkage_gamma: float = 0.0,
) -> float:
    """Apply temperature scaling and optional confidence shrinkage to a module score."""
    temp_adjusted = apply_temperature_scaling(raw_score, temperature=temperature)
    return apply_confidence_shrinkage(temp_adjusted, confidence, gamma=shrinkage_gamma)
