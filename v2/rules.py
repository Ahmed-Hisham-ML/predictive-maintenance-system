import numpy as np
import pandas as pd

PARAMETERS = ["temperature", "vibration", "current", "rpm"]
LEVEL_COLUMNS = [f"{parameter}_level" for parameter in PARAMETERS]

# A level is a number so we can take the "worst" with max().
NORMAL, WARNING, CRITICAL = 0, 1, 2
LEVEL_NAMES = ["NORMAL", "WARNING", "CRITICAL"]


def get_level(values, warning, critical, direction):
    """Judge a whole column of values at once.

    Strict comparison, like V1: a value exactly on the limit is not past it.
    direction 'above': abnormal when higher than the limit (temperature).
    direction 'below': abnormal when lower than the limit (rpm).
    """
    if direction == "above":
        passed_critical = values > critical
        passed_warning = values > warning
    else:
        passed_critical = values < critical
        passed_warning = values < warning

    # The first condition that is true wins, so the worst case goes first.
    return np.select(
        [passed_critical, passed_warning],
        [CRITICAL, WARNING],
        default=NORMAL,
    )


def classify_readings(readings, motors, thresholds):
    """Add a *_level column per parameter, and condition_level (the worst)."""
    nominal = motors.rename(columns={"id": "motor_id"})[
        ["motor_id", "nominal_current", "nominal_rpm"]
    ]
    classified = readings.merge(nominal, on="motor_id")

    nominal_value = {
        "current": classified["nominal_current"],
        "rpm": classified["nominal_rpm"],
    }

    for rule in thresholds.itertuples():
        values = classified[rule.parameter]

        # Current and rpm are judged relative to the motor's nominal value.
        if rule.basis == "nominal_ratio":
            values = values / nominal_value[rule.parameter]

        classified[f"{rule.parameter}_level"] = get_level(
            values, rule.warning, rule.critical, rule.direction
        )

    classified["condition_level"] = classified[LEVEL_COLUMNS].max(axis=1)

    return classified


def motor_levels(classified, hours=None):
    """Worst level per motor and parameter.

    hours=None: look at the whole history (this is what V1 did).
    hours=24:   only the readings of the last 24 hours of each motor.
    """
    if hours is not None:
        latest = classified.groupby("motor_id")["timestamp"].transform("max")
        cutoff = latest - pd.Timedelta(hours=hours)
        classified = classified[classified["timestamp"] > cutoff]

    return classified.groupby("motor_id")[LEVEL_COLUMNS].max()


def summarize_motors(classified, faults, hours=None):
    """One row per motor: condition, faults and recommendations."""
    levels = motor_levels(classified, hours)
    by_parameter = faults.set_index("parameter")

    rows = []

    for motor_id, row in levels.iterrows():
        active = [
            parameter
            for parameter in PARAMETERS
            if row[f"{parameter}_level"] > NORMAL
        ]

        rows.append(
            {
                "motor_id": motor_id,
                "condition": LEVEL_NAMES[int(row.max())],
                "faults": [by_parameter.loc[p, "name"] for p in active],
                "recommendations": [
                    by_parameter.loc[p, "recommendation"] for p in active
                ],
            }
        )

    return pd.DataFrame(
        rows, columns=["motor_id", "condition", "faults", "recommendations"]
    )


def overall_condition(summary):
    if summary.empty:
        return "NORMAL"

    worst = max(LEVEL_NAMES.index(name) for name in summary["condition"])

    return LEVEL_NAMES[worst]


def motor_statistics(readings):
    """min / mean / max of every parameter, per motor."""
    return readings.groupby("motor_id")[PARAMETERS].agg(
        ["min", "mean", "max"]
    )


def to_detected_faults(classified, faults):
    """One row per (reading, fault) that is at least a warning."""
    fault_id = faults.set_index("parameter")["id"]
    pieces = []

    for parameter in PARAMETERS:
        level = classified[f"{parameter}_level"]
        hits = classified[level > NORMAL]

        pieces.append(
            pd.DataFrame(
                {
                    "reading_id": hits["id"].astype(int),
                    "fault_id": int(fault_id[parameter]),
                    "severity": np.where(
                        hits[f"{parameter}_level"] == CRITICAL,
                        "critical",
                        "warning",
                    ),
                }
            )
        )

    return pd.concat(pieces, ignore_index=True)


def _hours_since(start, moment):
    # moment is NaT when it never happened; then the result is nan.
    return (moment - start).total_seconds() / 3600


def detection_delays(classified, truth):
    """For each simulated fault: hours from its real start until the rules
    raised a warning, and until they raised a critical."""
    rows = []

    for fault in truth.itertuples():
        after = classified[
            (classified["motor_id"] == fault.motor_id)
            & (classified["timestamp"] >= fault.start_time)
        ]
        level = after[f"{fault.parameter}_level"]

        first_warning = after.loc[level >= WARNING, "timestamp"].min()
        first_critical = after.loc[level >= CRITICAL, "timestamp"].min()

        rows.append(
            {
                "motor_id": fault.motor_id,
                "fault": fault.fault,
                "warning_hours": _hours_since(fault.start_time, first_warning),
                "critical_hours": _hours_since(
                    fault.start_time, first_critical
                ),
            }
        )

    return pd.DataFrame(
        rows,
        columns=["motor_id", "fault", "warning_hours", "critical_hours"],
    )
