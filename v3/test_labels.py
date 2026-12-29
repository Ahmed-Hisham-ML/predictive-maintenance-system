import pandas as pd

from labels import fault_events, make_labels
from rules import CRITICAL, NORMAL, WARNING


def hourly(motor_id, levels, start="2026-01-01 00:00"):
    """Readings every hour; `levels` is the main parameter's level for each."""
    times = pd.date_range(start, periods=len(levels), freq="h")

    return pd.DataFrame(
        {
            "motor_id": motor_id,
            "timestamp": times,
            "vibration_level": levels,
        }
    )


def truth_row(motor_id, start):
    return pd.DataFrame(
        {
            "motor_id": [motor_id],
            "parameter": ["vibration"],
            "start_time": [pd.Timestamp(start)],
        }
    )


def test_event_finds_the_first_warning_after_the_start():
    # a spike at hour 2 (before the fault starts at hour 10) must not count
    levels = [NORMAL] * 100
    levels[2] = WARNING
    levels[50] = WARNING
    classified = hourly("M011", levels)

    events = fault_events(classified, truth_row("M011", "2026-01-01 10:00"))

    assert events.loc[0, "warning_time"] == pd.Timestamp("2026-01-03 02:00")


def test_label_is_one_only_in_the_horizon_before_the_warning():
    levels = [NORMAL] * 100
    levels[60:] = [WARNING] * 40
    classified = hourly("M011", levels)
    events = fault_events(classified, truth_row("M011", "2026-01-01 10:00"))

    labelled = make_labels(classified, events, horizon_hours=24)

    positives = labelled[labelled["label"] == 1]

    assert len(positives) == 24
    assert positives["timestamp"].min() == pd.Timestamp("2026-01-02 12:00")  # hour 36
    assert positives["timestamp"].max() == pd.Timestamp("2026-01-03 11:00")  # hour 59
    # from the warning on there is nothing left to predict
    assert not labelled.loc[60:, "usable"].any()
    assert labelled.loc[:59, "usable"].all()


def test_nothing_is_positive_before_the_fault_really_starts():
    # the warning comes only 5 hours after the start (a sudden fault)
    levels = [NORMAL] * 100
    levels[35:] = [CRITICAL] * 65
    classified = hourly("M011", levels)
    events = fault_events(classified, truth_row("M011", "2026-01-02 06:00"))  # hour 30

    labelled = make_labels(classified, events, horizon_hours=24)

    positives = labelled[labelled["label"] == 1]

    assert len(positives) == 5
    assert positives["timestamp"].min() == pd.Timestamp("2026-01-02 06:00")


def test_healthy_motors_have_only_usable_negatives():
    classified = pd.concat(
        [hourly("M011", [NORMAL] * 50), hourly("M012", [NORMAL] * 50)],
        ignore_index=True,
    )
    events = fault_events(classified, truth_row("M011", "2026-01-01 10:00"))

    labelled = make_labels(classified, events)

    healthy = labelled[labelled["motor_id"] == "M012"]

    assert (healthy["label"] == 0).all()
    assert healthy["usable"].all()


def test_a_fault_that_never_warns_is_ignored():
    classified = hourly("M011", [NORMAL] * 50)
    events = fault_events(classified, truth_row("M011", "2026-01-01 10:00"))

    labelled = make_labels(classified, events)

    assert pd.isna(events.loc[0, "warning_time"])
    assert (labelled["label"] == 0).all()
    assert labelled["usable"].all()
