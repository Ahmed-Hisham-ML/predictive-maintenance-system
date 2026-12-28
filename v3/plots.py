from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw straight into image files, no window needed
import matplotlib.pyplot as plt
import numpy as np

from rules import CRITICAL, WARNING

PLOTS_DIR = Path(__file__).resolve().parent / "plots"


def _save(fig, name, folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True)

    path = folder / name
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)

    return path


def plot_motor(readings, motors, thresholds, motor_id, parameter,
               truth=None, folder=PLOTS_DIR):
    """One parameter of one motor over time, with its warning/critical limits
    and (for simulated motors) the moment the fault really started."""
    motor = motors.set_index("id").loc[motor_id]
    rule = thresholds.set_index("parameter").loc[parameter]
    data = readings[readings["motor_id"] == motor_id]

    # Current and rpm limits are ratios: turn them into real units.
    scale = 1
    if rule["basis"] == "nominal_ratio":
        scale = motor[f"nominal_{parameter}"]

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(data["timestamp"], data[parameter], linewidth=1, label=parameter)
    ax.axhline(rule["warning"] * scale, color="orange", linestyle="--",
               label="warning limit")
    ax.axhline(rule["critical"] * scale, color="red", linestyle="--",
               label="critical limit")

    if truth is not None:
        injected = truth[truth["motor_id"] == motor_id]
        if not injected.empty:
            ax.axvline(injected.iloc[0]["start_time"], color="gray",
                       linestyle=":", label="fault really starts")

    ax.set_title(f"{motor_id} - {parameter}")
    ax.set_xlabel("time")
    ax.set_ylabel(parameter)
    ax.legend()
    fig.autofmt_xdate()

    return _save(fig, f"{motor_id}_{parameter}.png", folder)


def plot_fleet_status(classified, folder=PLOTS_DIR):
    """How many motors had a warning / critical reading on each day."""
    worst_per_day = (
        classified.assign(day=classified["timestamp"].dt.floor("D"))
        .groupby(["day", "motor_id"])["condition_level"]
        .max()
        .reset_index()
    )

    per_day = worst_per_day.groupby("day")["condition_level"]
    warning_or_worse = per_day.apply(lambda s: (s >= WARNING).sum())
    critical = per_day.apply(lambda s: (s == CRITICAL).sum())

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(warning_or_worse.index, warning_or_worse, color="orange",
            label="warning or worse")
    ax.plot(critical.index, critical, color="red", label="critical")
    ax.set_title("Motors in trouble, per day")
    ax.set_xlabel("day")
    ax.set_ylabel("number of motors")
    ax.legend()
    fig.autofmt_xdate()

    return _save(fig, "fleet_status.png", folder)


def plot_detection_delays(delays, folder=PLOTS_DIR):
    """Hours between a fault really starting and the rules noticing it."""
    positions = np.arange(len(delays))
    width = 0.4

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.bar(positions - width / 2, delays["warning_hours"], width,
           color="orange", label="until warning")
    ax.bar(positions + width / 2, delays["critical_hours"], width,
           color="red", label="until critical")
    ax.set_xticks(positions)
    ax.set_xticklabels(delays["motor_id"])
    ax.set_title("How long the rules need to notice a fault")
    ax.set_xlabel("motor")
    ax.set_ylabel("hours after the fault starts")
    ax.legend()

    return _save(fig, "detection_delays.png", folder)
