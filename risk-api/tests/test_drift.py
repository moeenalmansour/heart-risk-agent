import numpy as np

from app.drift import DriftMonitor, build_reference, psi
from app.features import FEATURE_NAMES
from training.train import load_data


def reference():
    features, _ = load_data("data/heart.csv")
    return build_reference(features, FEATURE_NAMES)


def test_psi_is_zero_for_same_distribution():
    assert psi([0.5, 0.5], [0.5, 0.5]) == 0


def test_psi_grows_when_distribution_moves():
    assert psi([0.5, 0.5], [0.9, 0.1]) > 0.25


def test_no_scores_before_enough_samples(patient):
    monitor = DriftMonitor(reference(), min_samples=50)
    monitor.add(patient)
    assert monitor.scores() == {}


def test_training_like_traffic_has_low_drift():
    features, _ = load_data("data/heart.csv")
    monitor = DriftMonitor(reference(), window=300)
    for row in np.nan_to_num(features, nan=0):
        monitor.add(dict(zip(FEATURE_NAMES, row)))
    assert max(monitor.scores().values()) < 0.1


def test_old_patients_cause_drift(patient):
    monitor = DriftMonitor(reference())
    for _ in range(60):
        monitor.add({**patient, "age": 95})
    assert monitor.scores()["age"] > 0.25
