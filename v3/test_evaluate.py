import pandas as pd
import pytest

from evaluate import choose_threshold, evaluate

WARNING_TIME = pd.Timestamp("2026-01-11 00:00")   # hour 240


def make_data(alarm_hours, motor_id="M011", hours=720, warning_hour=240):
    data = pd.DataFrame(
        {
            "motor_id": motor_id,
            "timestamp": pd.date_range("2026-01-01", periods=hours, freq="h"),
            "usable": True,
            "alarm": False,
        }
    )
    if warning_hour is not None:
        data.loc[warning_hour:, "usable"] = False
    data.loc[list(alarm_hours), "alarm"] = True

    return data


def one_fault(start="2026-01-05 00:00"):   # hour 96
    return pd.DataFrame(
        {
            "motor_id": ["M011"],
            "start_time": [pd.Timestamp(start)],
            "warning_time": [WARNING_TIME],
        }
    )


def test_an_alarm_after_the_start_detects_the_fault_with_its_lead_time():
    result = evaluate(make_data([230, 231]), one_fault())

    assert result["recall"] == 1
    assert result["median_lead_hours"] == 10
    assert result["false_alarms"] == 0


def test_an_alarm_before_the_fault_starts_is_false_not_a_detection():
    result = evaluate(make_data([50]), one_fault())

    assert result["recall"] == 0
    assert result["false_alarms"] == 1


def test_alarms_after_the_rules_warning_do_not_count():
    result = evaluate(make_data([300]), one_fault())

    assert result["detected"] == 0
    assert result["false_alarms"] == 0


def test_nearby_false_alarm_hours_count_as_one_alarm():
    healthy = make_data([10, 11, 12, 30, 100], motor_id="M012", warning_hour=None)

    result = evaluate(healthy, one_fault())

    assert result["false_alarms"] == 2                    # 10-30 and 100
    assert result["false_per_motor_month"] == pytest.approx(2)


def test_threshold_respects_the_false_alarm_budget():
    faulty = make_data([]).assign(score=0.1)
    faulty.loc[220:239, "score"] = 0.8
    healthy = make_data([], motor_id="M012", warning_hour=None).assign(score=0.1)
    healthy.loc[[5, 200, 400], "score"] = 0.5
    data = pd.concat([faulty, healthy], ignore_index=True)

    threshold = choose_threshold(data, one_fault(), max_false_per_motor_month=0.1)
    result = evaluate(data.assign(alarm=data["score"] >= threshold), one_fault())

    assert result["recall"] == 1
    assert result["false_alarms"] == 0
