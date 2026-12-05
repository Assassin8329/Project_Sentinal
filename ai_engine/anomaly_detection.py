"""Isolation Forest based anomaly detection for numeric metric windows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


@dataclass(frozen=True)
class AnomalyResult:
    is_anomaly: bool
    score: float
    confidence: float


class AnomalyDetector:
    """Fit on known-normal windows, then score new windows from 0 to 1."""

    def __init__(self, contamination: float = 0.05, random_state: int = 42) -> None:
        if not 0 < contamination <= 0.5:
            raise ValueError("contamination must be in (0, 0.5]")
        self.scaler = StandardScaler()
        self.model = IsolationForest(
            contamination=contamination, random_state=random_state
        )
        self._fitted = False

    def fit(self, training_data: Sequence[Sequence[float]]) -> "AnomalyDetector":
        values = self._validate(training_data)
        self.model.fit(self.scaler.fit_transform(values))
        self._fitted = True
        return self

    def predict(self, window: Sequence[float]) -> AnomalyResult:
        if not self._fitted:
            raise RuntimeError("fit the detector on baseline data before prediction")
        values = self._validate([window])
        scaled = self.scaler.transform(values)
        # IsolationForest decision_function is positive for inliers. Convert its
        # negative values to a bounded anomaly score; confidence is distance from 0.
        decision = float(self.model.decision_function(scaled)[0])
        is_anomaly = int(self.model.predict(scaled)[0]) == -1
        score = float(np.clip(0.5 - decision, 0.0, 1.0))
        confidence = float(np.clip(abs(decision) / 0.5, 0.0, 1.0))
        return AnomalyResult(is_anomaly, score, confidence)

    @staticmethod
    def _validate(values: Sequence[Sequence[float]]) -> np.ndarray:
        array = np.asarray(values, dtype=float)
        if array.ndim != 2 or array.shape[0] == 0 or array.shape[1] == 0:
            raise ValueError("metric data must be a non-empty 2D array")
        if not np.isfinite(array).all():
            raise ValueError("metric data must contain only finite numbers")
        return array
