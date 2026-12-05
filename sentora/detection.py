"""Anomaly detection over service telemetry.

Two layers: a z-score per metric is the primary, explainable trigger, and an
Isolation Forest (from ``ai_engine``) scores whole samples to catch unusual
combinations of metrics that no single threshold would flag. A hard rule covers
total outages. Alerts need consecutive confirmations to ignore normal jitter.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ai_engine.anomaly_detection import AnomalyDetector
from sentora.collector import FEATURES, Sample

MIN_STD = {"latency_ms": 15.0, "error_rate": 0.03, "memory_mb": 8.0, "cpu_pct": 10.0, "rps": 1.0}
Z_LIMIT = 4.0


@dataclass
class Anomaly:
    service: str
    kind: str  # outage | degradation
    severity: str  # critical | warning
    score: float
    deviations: dict[str, float] = field(default_factory=dict)  # metric -> z-score
    evidence: str = ""
    ts: float = 0.0


class ServiceDetector:
    def __init__(self, confirm: int = 3) -> None:
        self.confirm = confirm
        self.model: AnomalyDetector | None = None
        self.mean: np.ndarray | None = None
        self.std: np.ndarray | None = None
        self._streak = 0

    @property
    def trained(self) -> bool:
        return self.model is not None

    def fit(self, samples: list[Sample]) -> None:
        good = [s for s in samples if s.up and s.ready]
        if len(good) < 10:
            raise ValueError("need at least 10 healthy samples to learn a baseline")
        data = np.array([s.vector() for s in good], dtype=float)
        self.mean = data.mean(axis=0)
        floor = np.array([MIN_STD[f] for f in FEATURES])
        floor[FEATURES.index("rps")] = max(1.0, 0.5 * self.mean[FEATURES.index("rps")])  # traffic varies in relative terms
        self.std = np.maximum(data.std(axis=0), floor)
        self.model = AnomalyDetector(contamination=0.02).fit(data)
        self._streak = 0

    def z_scores(self, s: Sample) -> dict[str, float]:
        z = (np.array(s.vector()) - self.mean) / self.std
        return {f: float(v) for f, v in zip(FEATURES, z)}

    def evaluate(self, s: Sample) -> Anomaly | None:
        if not self.trained:
            return None
        if not s.up:
            self._streak += 1
            if self._streak >= self.confirm:
                return Anomaly(s.service, "outage", "critical", 1.0, {},
                               f"{s.service} is not responding to health probes", s.ts)
            return None
        z = self.z_scores(s)
        hot = {k: v for k, v in z.items() if v >= Z_LIMIT}
        # A traffic surge on its own is not an incident; it only explains an impact that is also present.
        impact = {k: v for k, v in hot.items() if k != "rps"}
        result = self.model.predict(s.vector())
        failing = not s.ready
        multivariate = result.is_anomaly and max(v for k, v in z.items() if k != "rps") >= 2.5
        if impact or multivariate or failing:
            self._streak += 1
        else:
            self._streak = 0
            return None
        if self._streak < self.confirm:
            return None
        parts = [f"{k} is {v:.1f} sigma above baseline" for k, v in sorted(hot.items(), key=lambda kv: -kv[1])]
        if failing:
            parts.append("requests are failing")
        severity = "critical" if (failing and s.error_rate > 0.5) or len(hot) >= 3 else "warning"
        return Anomaly(s.service, "degradation", severity, result.score, hot,
                       f"{s.service}: " + "; ".join(parts), s.ts)

    def reset(self) -> None:
        self._streak = 0
