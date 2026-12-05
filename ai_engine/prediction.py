"""Evidence-based short-horizon risk estimates from recent metric history."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class RiskPrediction:
    metric: str
    risk_level: str
    risk_score: float
    time_horizon: str
    evidence: str
    uncertain: bool = True

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def predict_risk(
    metric: str,
    history: Sequence[float],
    threshold: float,
    *,
    interval_minutes: int = 5,
    horizon_minutes: int = 30,
) -> RiskPrediction:
    """Project a linear trend and report risk of crossing a supplied threshold."""
    values = np.asarray(history, dtype=float)
    if values.ndim != 1 or len(values) < 3 or not np.isfinite(values).all():
        raise ValueError("history must contain at least three finite values")
    if threshold <= 0 or interval_minutes <= 0 or horizon_minutes <= 0:
        raise ValueError("threshold and time intervals must be positive")

    x = np.arange(len(values), dtype=float)
    slope, intercept = np.polyfit(x, values, 1)
    steps = horizon_minutes / interval_minutes
    projected = max(0.0, float(intercept + slope * (x[-1] + steps)))
    ratio = projected / threshold
    score = float(np.clip(ratio, 0.0, 1.0))
    level = "high" if ratio >= 0.9 else "medium" if ratio >= 0.7 else "low"
    direction = "rising" if slope > 0 else "falling or stable"
    evidence = (
        f"Recent {metric} values are {direction} (trend {slope:.4g} per "
        f"{interval_minutes} min); projected {projected:.4g} against threshold "
        f"{threshold:.4g} in {horizon_minutes} min."
    )
    return RiskPrediction(
        metric=metric,
        risk_level=level,
        risk_score=score,
        time_horizon=f"next {horizon_minutes} minutes",
        evidence=evidence,
    )
