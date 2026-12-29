import numpy as np
import pandas as pd
import pytest

from features import FEATURE_COLUMNS, add_features

MOTORS = pd.DataFrame(
    {
        "id": ["M011", "M012"],
        "nominal_current": [10.0, 8.0],
        "nominal_rpm": [1500.0, 3000.0],
    }
)


def make_readings(motor_id, hours, seed=0):
    rng = np.random.default_rng(seed)

    return pd.DataFrame(
        {
            "motor_id": motor_id,
            "timestamp": pd.date_range("2026-01-01", periods=hours, freq="h"),
            "temperature": rng.normal(60, 1, hours),
            "vibration": rng.normal(2, 0.2, hours),
            "current": rng.normal(8, 0.1, hours),
            "rpm": rng.normal(1480, 5, hours),
        }
    )


def test_features_never_look_into_the_future():
    readings = make_readings("M011", 200)
    changed = readings.copy()
    changed.loc[150:, ["temperature", "vibration", "current", "rpm"]] += 1000

    before = add_features(readings, MOTORS)
    after = add_features(changed, MOTORS)

    pd.testing.assert_frame_equal(
        before.loc[:149, FEATURE_COLUMNS], after.loc[:149, FEATURE_COLUMNS]
    )


def test_one_motor_does_not_affect_another():
    alone = add_features(make_readings("M011", 100), MOTORS)
    together = add_features(
        pd.concat([make_readings("M011", 100), make_readings("M012", 100, seed=1)]),
        MOTORS,
    )

    pd.testing.assert_frame_equal(
        alone[FEATURE_COLUMNS],
        together.loc[together["motor_id"] == "M011", FEATURE_COLUMNS],
    )


def test_a_rise_shows_up_as_change_and_difference_from_usual():
    readings = make_readings("M011", 200)
    readings["vibration"] = 2.0
    readings.loc[150:, "vibration"] = 3.0

    result = add_features(readings, MOTORS)

    assert result.loc[149, "vibration_change_24h"] == pytest.approx(0)
    assert result.loc[149, "vibration_vs_usual"] == pytest.approx(0)
    assert result.loc[160, "vibration_change_24h"] == pytest.approx(1)
    assert result.loc[199, "vibration_vs_usual"] == pytest.approx(1)


def test_current_and_rpm_are_shares_of_nominal():
    result = add_features(make_readings("M011", 40), MOTORS)

    assert result.loc[0, "current_now"] == pytest.approx(result.loc[0, "current"] / 10)
    assert result.loc[0, "rpm_now"] == pytest.approx(result.loc[0, "rpm"] / 1500)


def test_only_the_first_29_hours_are_empty():
    result = add_features(make_readings("M011", 100), MOTORS)

    complete = result[FEATURE_COLUMNS].notna().all(axis=1)

    assert not complete.iloc[:29].any()
    assert complete.iloc[29:].all()
