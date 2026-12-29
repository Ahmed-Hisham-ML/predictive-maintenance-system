import pandas as pd

PARAMETERS = ["temperature", "vibration", "current", "rpm"]
USUAL_HOURS = 72    # the first 3 days show what is "usual" for a motor

FEATURE_COLUMNS = [
    f"{parameter}_{name}"
    for parameter in PARAMETERS
    for name in ("now", "mean_6h", "std_24h", "change_24h", "vs_usual")
]


def usual_value(series):
    # Average of the motor's first 3 days (during those days: the average so
    # far). It only ever uses the past.
    first_days = series.iloc[:USUAL_HOURS].expanding().mean()

    return first_days.reindex(series.index).ffill()


def add_features(readings, motors):
    """Add the model's inputs to hourly readings.

    Every feature of a reading uses only that reading and EARLIER ones of the
    same motor. The first 29 hours of a motor have empty (NaN) features,
    because there is not enough history yet.
    """
    nominal = motors.rename(columns={"id": "motor_id"})[
        ["motor_id", "nominal_current", "nominal_rpm"]
    ]
    data = readings.merge(nominal, on="motor_id")
    data = data.sort_values(["motor_id", "timestamp"]).reset_index(drop=True)

    for parameter in PARAMETERS:
        value = data[parameter]

        # Make motors comparable: current and rpm as a share of nominal.
        if parameter in ("current", "rpm"):
            value = value / data[f"nominal_{parameter}"]

        by_motor = value.groupby(data["motor_id"])
        mean_6h = by_motor.transform(lambda s: s.rolling(6).mean())
        mean_24h = by_motor.transform(lambda s: s.rolling(24).mean())
        std_24h = by_motor.transform(lambda s: s.rolling(24).std())
        yesterday = mean_6h.groupby(data["motor_id"]).shift(24)
        usual = by_motor.transform(usual_value)

        data[f"{parameter}_now"] = value
        data[f"{parameter}_mean_6h"] = mean_6h
        data[f"{parameter}_std_24h"] = std_24h
        # same hours yesterday, so the daily load cycle cancels out
        data[f"{parameter}_change_24h"] = mean_6h - yesterday
        data[f"{parameter}_vs_usual"] = mean_24h - usual

    return data
