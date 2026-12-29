"""Data drift: compare the patients we receive now with the patients the model was trained on.

We use the Population Stability Index (PSI) for each feature:
  PSI < 0.1  no change,  0.1 - 0.25  small change,  > 0.25  big change (alert).
"""

import json
from collections import deque
from pathlib import Path

import numpy as np

MAX_CATEGORIES = 10
NUMBER_OF_BINS = 10
EPSILON = 1e-4


def build_reference(features: np.ndarray, names: list[str]) -> dict:
    """Save how each feature was spread in the training data."""
    reference = {}
    for index, name in enumerate(names):
        column = features[:, index]
        column = column[~np.isnan(column)]
        values = np.unique(column)
        if len(values) <= MAX_CATEGORIES:
            counts = np.array([(column == value).sum() for value in values])
            reference[name] = {"categories": values.tolist(), "expected": _share(counts)}
        else:
            edges = np.unique(np.quantile(column, np.linspace(0, 1, NUMBER_OF_BINS + 1)))
            counts, _ = np.histogram(column, bins=edges)
            reference[name] = {"edges": edges.tolist(), "expected": _share(counts)}
    return reference


def _share(counts: np.ndarray) -> list[float]:
    return (counts / counts.sum()).tolist()


def _actual_share(feature: dict, values: np.ndarray) -> np.ndarray:
    if "categories" in feature:
        counts = np.array([(values == category).sum() for category in feature["categories"]])
    else:
        edges = feature["edges"]
        counts, _ = np.histogram(np.clip(values, edges[0], edges[-1]), bins=edges)
    return counts / max(len(values), 1)


def psi(expected: np.ndarray, actual: np.ndarray) -> float:
    expected = np.clip(np.asarray(expected), EPSILON, None)
    actual = np.clip(np.asarray(actual), EPSILON, None)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


class DriftMonitor:
    """Keeps the last `window` patients and computes PSI for every feature."""

    def __init__(self, reference: dict, window: int = 200, min_samples: int = 50):
        self.reference = reference
        self.patients = deque(maxlen=window)
        self.min_samples = min_samples

    def add(self, patient: dict):
        self.patients.append(patient)

    def scores(self) -> dict[str, float]:
        if len(self.patients) < self.min_samples:
            return {}
        result = {}
        for name, feature in self.reference.items():
            values = np.array([patient[name] for patient in self.patients], dtype=float)
            result[name] = round(psi(feature["expected"], _actual_share(feature, values)), 4)
        return result


def load_monitor(path: str) -> DriftMonitor | None:
    if not Path(path).exists():
        return None
    return DriftMonitor(json.loads(Path(path).read_text()))
