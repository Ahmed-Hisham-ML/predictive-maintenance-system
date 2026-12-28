import pandas as pd

from rules import (
    CRITICAL,
    NORMAL,
    WARNING,
    classify_readings,
    detection_delays,
    get_level,
    motor_levels,
    overall_condition,
    summarize_motors,
    to_detected_faults,
)


def make_tables():
    motors = pd.DataFrame(
        {"id": ["M001"], "nominal_current": [10.0], "nominal_rpm": [1500.0]}
    )
    thresholds = pd.DataFrame(
        {
            "parameter": ["temperature", "vibration", "current", "rpm"],
            "warning": [75, 4, 1.10, 0.95],
            "critical": [90, 7, 1.30, 0.85],
            "basis": ["absolute", "absolute", "nominal_ratio", "nominal_ratio"],
            "direction": ["above", "above", "above", "below"],
        }
    )
    faults = pd.DataFrame(
        {
            "id": [1, 2, 3, 4],
            "name": ["HIGH_TEMPERATURE", "HIGH_VIBRATION",
                     "ABNORMAL_CURRENT", "LOW_RPM"],
            "parameter": ["temperature", "vibration", "current", "rpm"],
            "recommendation": ["cooling", "bearings", "load", "drive"],
        }
    )
    return motors, thresholds, faults


def make_readings(rows):
    """rows: list of (timestamp, temperature, vibration, current, rpm)."""
    return pd.DataFrame(
        [
            {
                "id": number,
                "motor_id": "M001",
                "timestamp": pd.Timestamp(timestamp),
                "temperature": temperature,
                "vibration": vibration,
                "current": current,
                "rpm": rpm,
                "operating_hours": 100.0,
            }
            for number, (timestamp, temperature, vibration, current, rpm)
            in enumerate(rows, start=1)
        ]
    )


def test_get_level_above_uses_strict_comparison():
    values = pd.Series([60, 75, 75.1, 90, 90.1])

    levels = get_level(values, 75, 90, "above")

    assert levels.tolist() == [NORMAL, NORMAL, WARNING, WARNING, CRITICAL]


def test_get_level_below_uses_strict_comparison():
    values = pd.Series([1.0, 0.95, 0.949, 0.85, 0.849])

    levels = get_level(values, 0.95, 0.85, "below")

    assert levels.tolist() == [NORMAL, NORMAL, WARNING, WARNING, CRITICAL]


def test_current_and_rpm_are_judged_against_nominal_values():
    motors, thresholds, _ = make_tables()
    # nominal current 10 A -> warning above 11 A, critical above 13 A
    # nominal rpm 1500   -> warning below 1425, critical below 1275
    readings = make_readings(
        [
            ("2026-01-01 00:00", 60, 2, 11.0, 1425),   # exactly on the limits
            ("2026-01-01 01:00", 60, 2, 11.01, 1424),  # just past warning
            ("2026-01-01 02:00", 60, 2, 13.01, 1274),  # just past critical
        ]
    )

    result = classify_readings(readings, motors, thresholds)

    assert result["current_level"].tolist() == [NORMAL, WARNING, CRITICAL]
    assert result["rpm_level"].tolist() == [NORMAL, WARNING, CRITICAL]


def test_condition_level_is_the_worst_parameter():
    motors, thresholds, _ = make_tables()
    readings = make_readings([("2026-01-01 00:00", 95, 5, 10, 1500)])

    result = classify_readings(readings, motors, thresholds)

    assert result["condition_level"].tolist() == [CRITICAL]


def test_current_condition_forgets_old_problems_but_history_does_not():
    motors, thresholds, faults = make_tables()
    readings = make_readings(
        [
            ("2026-01-01 00:00", 95, 2, 10, 1500),  # critical, long ago
            ("2026-01-05 00:00", 60, 2, 10, 1500),
            ("2026-01-05 12:00", 60, 2, 10, 1500),
        ]
    )
    classified = classify_readings(readings, motors, thresholds)

    ever = summarize_motors(classified, faults, hours=None)
    recent = summarize_motors(classified, faults, hours=24)

    assert ever.loc[0, "condition"] == "CRITICAL"
    assert ever.loc[0, "faults"] == ["HIGH_TEMPERATURE"]
    assert recent.loc[0, "condition"] == "NORMAL"
    assert recent.loc[0, "faults"] == []


def test_summary_names_faults_and_recommendations_in_parameter_order():
    motors, thresholds, faults = make_tables()
    readings = make_readings([("2026-01-01 00:00", 80, 8, 10, 1500)])
    classified = classify_readings(readings, motors, thresholds)

    summary = summarize_motors(classified, faults)

    assert summary.loc[0, "condition"] == "CRITICAL"
    assert summary.loc[0, "faults"] == ["HIGH_TEMPERATURE", "HIGH_VIBRATION"]
    assert summary.loc[0, "recommendations"] == ["cooling", "bearings"]
    assert overall_condition(summary) == "CRITICAL"


def test_motor_levels_window_is_relative_to_each_motors_last_reading():
    motors, thresholds, _ = make_tables()
    readings = make_readings(
        [
            ("2026-01-01 00:00", 80, 2, 10, 1500),
            ("2026-01-01 01:00", 60, 2, 10, 1500),
        ]
    )
    classified = classify_readings(readings, motors, thresholds)

    assert motor_levels(classified, hours=1).loc["M001", "temperature_level"] == NORMAL
    assert motor_levels(classified, hours=2).loc["M001", "temperature_level"] == WARNING


def test_detected_faults_have_a_row_per_reading_and_fault():
    motors, thresholds, faults = make_tables()
    readings = make_readings(
        [
            ("2026-01-01 00:00", 60, 2, 10, 1500),   # nothing
            ("2026-01-01 01:00", 80, 8, 10, 1500),   # warning + critical
        ]
    )
    classified = classify_readings(readings, motors, thresholds)

    detected = to_detected_faults(classified, faults)

    assert sorted(
        zip(detected["reading_id"], detected["fault_id"], detected["severity"])
    ) == [(2, 1, "warning"), (2, 2, "critical")]


def test_detection_delay_counts_hours_from_the_real_fault_start():
    motors, thresholds, _ = make_tables()
    readings = make_readings(
        [
            ("2026-01-01 00:00", 60, 2, 10, 1500),
            ("2026-01-01 03:00", 80, 2, 10, 1500),   # warning 3 h after start
            ("2026-01-01 06:00", 95, 2, 10, 1500),   # critical 6 h after start
        ]
    )
    classified = classify_readings(readings, motors, thresholds)
    truth = pd.DataFrame(
        {
            "motor_id": ["M001"],
            "parameter": ["temperature"],
            "fault": ["HIGH_TEMPERATURE"],
            "start_time": [pd.Timestamp("2026-01-01 00:00")],
        }
    )

    delays = detection_delays(classified, truth)

    assert delays.loc[0, "warning_hours"] == 3
    assert delays.loc[0, "critical_hours"] == 6
