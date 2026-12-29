import pandas as pd

from rules import WARNING


def fault_events(classified, truth):
    """For every simulated fault: when it really started, and when the rules
    first raised a warning on its main parameter."""
    rows = []

    for fault in truth.itertuples():
        after = classified[
            (classified["motor_id"] == fault.motor_id)
            & (classified["timestamp"] >= fault.start_time)
        ]
        level = after[f"{fault.parameter}_level"]

        rows.append(
            {
                "motor_id": fault.motor_id,
                "start_time": fault.start_time,
                "warning_time": after.loc[level >= WARNING, "timestamp"].min(),
            }
        )

    return pd.DataFrame(
        rows, columns=["motor_id", "start_time", "warning_time"]
    )


def make_labels(classified, events, horizon_hours=24):
    """Add two columns to the readings.

    label  1 = the rules will raise a warning within the next `horizon_hours`
               (and the fault has really started); 0 = anything else.
    usable False = the rules already raised the warning, so there is nothing
               left to predict; these readings are left out of training and
               evaluation.
    """
    labelled = classified.copy()
    labelled["label"] = 0
    labelled["usable"] = True

    horizon = pd.Timedelta(hours=horizon_hours)

    for event in events.itertuples():
        if pd.isna(event.warning_time):
            continue

        of_motor = labelled["motor_id"] == event.motor_id
        window_start = max(event.start_time, event.warning_time - horizon)

        in_window = (
            of_motor
            & (labelled["timestamp"] >= window_start)
            & (labelled["timestamp"] < event.warning_time)
        )
        already_warned = of_motor & (labelled["timestamp"] >= event.warning_time)

        labelled.loc[in_window, "label"] = 1
        labelled.loc[already_warned, "usable"] = False

    return labelled
