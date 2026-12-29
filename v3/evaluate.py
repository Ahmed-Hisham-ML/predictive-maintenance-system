import numpy as np
import pandas as pd

HOURS_PER_MONTH = 720
SAME_ALARM_GAP = pd.Timedelta(hours=24)   # alarms closer than this are one alarm


def evaluate(data, events):
    """Grade a set of alarms.

    data:   one row per motor-hour, with motor_id, timestamp, usable and
            alarm (True when the model raises its hand).
    events: one row per fault, with motor_id, start_time, warning_time
            (and optionally kind).
    """
    events = events[
        events["motor_id"].isin(data["motor_id"]) & events["warning_time"].notna()
    ]
    rows = data[data["usable"]].merge(
        events[["motor_id", "start_time"]], on="motor_id", how="left"
    )
    alarm = rows["alarm"].astype(bool)
    # healthy time: healthy motors, and faulty motors before the fault starts
    healthy = rows["start_time"].isna() | (rows["timestamp"] < rows["start_time"])

    # Alarms during healthy time are false. Nearby hours count once.
    false_rows = rows[alarm & healthy].sort_values(["motor_id", "timestamp"])
    gap = false_rows.groupby("motor_id")["timestamp"].diff()
    false_alarms = int((gap.isna() | (gap > SAME_ALARM_GAP)).sum())
    motor_months = healthy.sum() / HOURS_PER_MONTH

    # A fault is detected if there is an alarm after it starts and before the
    # rules' own warning (rows from the warning on are not usable).
    first_alarm = rows[alarm & ~healthy].groupby("motor_id")["timestamp"].min()
    by_motor = events.set_index("motor_id")
    lead = (by_motor["warning_time"] - first_alarm).dropna()
    lead_hours = lead.dt.total_seconds() / 3600

    faults = len(events)
    detected = len(lead_hours)

    result = {
        "faults": faults,
        "detected": detected,
        "recall": detected / faults if faults else 0.0,
        "median_lead_hours": float(lead_hours.median()) if detected else 0.0,
        "false_alarms": false_alarms,
        "false_per_motor_month": float(false_alarms / motor_months)
        if motor_months
        else 0.0,
        "precision": detected / (detected + false_alarms)
        if detected + false_alarms
        else 0.0,
    }

    if "kind" in events.columns:
        for kind, group in events.groupby("kind"):
            found = group["motor_id"].isin(lead_hours.index).sum()
            result[f"recall_{kind}"] = float(found / len(group))

    return result


def choose_threshold(data, events, max_false_per_motor_month=0.1):
    """Pick the alarm threshold for a model (on the VALIDATION motors only).

    data needs a score column. Among the thresholds that keep false alarms
    under the budget, take the one that finds most faults, then earliest.
    """
    shares = 1 - np.logspace(-4, -0.3, 60)
    candidates = np.unique(data.loc[data["usable"], "score"].quantile(shares))

    best_key, best_threshold = None, None

    for threshold in candidates:
        result = evaluate(data.assign(alarm=data["score"] >= threshold), events)

        if result["false_per_motor_month"] > max_false_per_motor_month:
            continue

        key = (result["recall"], result["median_lead_hours"])

        if best_key is None or key > best_key:
            best_key, best_threshold = key, float(threshold)

    return best_threshold
