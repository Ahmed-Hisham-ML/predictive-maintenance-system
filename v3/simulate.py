import argparse
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from db import BASE_DIR, DB_PATH, connect

SCHEMA_V3_PATH = BASE_DIR / "schema_v3.sql"

FIRST_MOTOR_NUMBER = 11          # V1 has M001-M010, simulated start at M011
START_TIME = datetime(2026, 10, 1, 0, 0)

PARAMETERS = ["temperature", "vibration", "current", "rpm"]

# Every motor gets its own healthy baseline, picked inside these ranges.
TEMPERATURE_RANGE = (56, 62)
VIBRATION_RANGE = (1.4, 2.2)
LOAD_RATIO_RANGE = (0.70, 0.85)     # healthy current / nominal current
RPM_RATIO_RANGE = (0.98, 0.99)      # healthy rpm / nominal rpm

# Random wobble around the baseline.
NOISE_TEMPERATURE = 1.5
NOISE_VIBRATION = 0.2
NOISE_CURRENT_RATIO = 0.02          # of nominal current
NOISE_RPM_RATIO = 0.005             # of nominal rpm

# Daily load cycle: the motor works harder at some hours of the day.
# A load of 1.10 means 10% more work than usual.
LOAD_AMPLITUDE_RANGE = (0.05, 0.12)
TEMPERATURE_PER_LOAD = 20.0         # degrees per 1.0 of extra load
VIBRATION_PER_LOAD = 1.0
RPM_PER_LOAD = -0.02                # more load, slightly lower speed

# A healthy sensor sometimes shows one odd reading (a "spike").
SPIKE_RATE = 0.00005                # chance per reading and parameter

# A fault has a MAIN parameter that ends past its critical limit. The other
# parameters follow a little: each moves this share of the way from its
# healthy value towards its own warning limit, so they stay below it.
COUPLING = {
    "vibration": {"temperature": 0.5, "current": 0.3, "rpm": 0.2},   # worn bearing
    "temperature": {"current": 0.3, "vibration": 0.3, "rpm": 0.2},   # cooling problem
    "current": {"temperature": 0.5, "rpm": 0.4, "vibration": 0.3},   # overload
    "rpm": {"current": 0.4, "temperature": 0.3, "vibration": 0.2},   # slipping drive
}

# 1 = steady growth. Bigger = faint at first, then speeds up.
SHAPES = [1.0, 2.0, 3.0]


def load_thresholds(conn):
    rows = conn.execute(
        """
        SELECT "parameter", "warning", "critical", "basis", "direction"
        FROM "thresholds";
        """
    )

    return {row["parameter"]: dict(row) for row in rows}


def load_faults(conn):
    rows = conn.execute(
        'SELECT "id", "name", "parameter", "recommendation" FROM "faults";'
    )

    return {row["parameter"]: dict(row) for row in rows}


def limit_value(motor, parameter, thresholds, which):
    """A limit in real units ('which' is 'warning' or 'critical')."""
    limit = thresholds[parameter]
    value = limit[which]

    # Current and rpm limits are ratios of the motor's nominal value.
    if limit["basis"] == "nominal_ratio":
        nominal = (
            motor["nominal_current"]
            if parameter == "current"
            else motor["nominal_rpm"]
        )
        value = value * nominal

    return value


def make_motor(rng, number):
    return {
        "id": f"M{number:03d}",
        "nominal_current": round(float(rng.uniform(5, 15)), 1),
        "nominal_rpm": float(rng.choice([1500, 3000])),
        # this motor's own healthy values
        "base_temperature": float(rng.uniform(*TEMPERATURE_RANGE)),
        "base_vibration": float(rng.uniform(*VIBRATION_RANGE)),
        "load_ratio": float(rng.uniform(*LOAD_RATIO_RANGE)),
        "rpm_ratio": float(rng.uniform(*RPM_RATIO_RANGE)),
    }


def healthy_baselines(motor):
    # The typical healthy value of each parameter.
    return {
        "temperature": motor["base_temperature"],
        "vibration": motor["base_vibration"],
        "current": motor["load_ratio"] * motor["nominal_current"],
        "rpm": motor["rpm_ratio"] * motor["nominal_rpm"],
    }


def noise_levels(motor):
    return {
        "temperature": NOISE_TEMPERATURE,
        "vibration": NOISE_VIBRATION,
        "current": NOISE_CURRENT_RATIO * motor["nominal_current"],
        "rpm": NOISE_RPM_RATIO * motor["nominal_rpm"],
    }


def load_effects(motor, load):
    """How a load (a number or an array) changes each parameter."""
    change = load - 1
    baselines = healthy_baselines(motor)

    return {
        "temperature": TEMPERATURE_PER_LOAD * change,
        "vibration": VIBRATION_PER_LOAD * change,
        "current": baselines["current"] * change,
        "rpm": baselines["rpm"] * RPM_PER_LOAD * change,
    }


def max_load_effect(motor, parameter):
    biggest_load = 1 + LOAD_AMPLITUDE_RANGE[1]

    return abs(load_effects(motor, biggest_load)[parameter])


def daily_load(rng, hours):
    amplitude = rng.uniform(*LOAD_AMPLITUDE_RANGE)
    shift = rng.uniform(0, 24)
    hour_of_day = np.arange(hours) % 24

    return 1 + amplitude * np.sin(2 * np.pi * (hour_of_day - shift) / 24)


def make_healthy_readings(rng, motor, hours):
    # baseline + effect of the daily load + random noise, for every hour
    baselines = healthy_baselines(motor)
    effects = load_effects(motor, daily_load(rng, hours))
    noise = noise_levels(motor)

    return {
        parameter: baselines[parameter]
        + effects[parameter]
        + rng.normal(0, noise[parameter], hours)
        for parameter in PARAMETERS
    }


def add_spikes(rng, readings, motor, thresholds, rate):
    # A spike is one odd reading that lands between the warning and the
    # critical limit (never past critical), then everything is normal again.
    hours = len(readings["temperature"])

    for parameter in PARAMETERS:
        positions = np.flatnonzero(rng.random(hours) < rate)

        if len(positions) == 0:
            continue

        warning = limit_value(motor, parameter, thresholds, "warning")
        critical = limit_value(motor, parameter, thresholds, "critical")
        fraction = rng.uniform(0.1, 0.6, len(positions))

        readings[parameter][positions] = warning + fraction * (critical - warning)


def fault_target(motor, parameter, thresholds):
    # Where the main parameter ends up when the fault is fully developed:
    # past its critical limit by 4 times the noise (plus the biggest effect of
    # the daily load), so random wobble cannot pull it back under the limit.
    critical = limit_value(motor, parameter, thresholds, "critical")
    margin = 4 * noise_levels(motor)[parameter] + max_load_effect(motor, parameter)

    if thresholds[parameter]["direction"] == "above":
        return critical + margin

    return critical - margin


def inject_fault(readings, motor, parameter, thresholds, start, ramp, shape,
                 repair=None):
    # progress goes 0 -> 1 between `start` and `start + ramp`, then stays at 1.
    # `shape` bends the curve (bigger = faint at first, then faster).
    # After `repair` it drops back to 0.
    hours = len(readings[parameter])
    progress = np.clip((np.arange(hours) - start) / ramp, 0, 1) ** shape

    if repair is not None:
        progress[repair:] = 0

    baselines = healthy_baselines(motor)

    # The main parameter goes past its critical limit ...
    target = fault_target(motor, parameter, thresholds)
    readings[parameter] = readings[parameter] + progress * (
        target - baselines[parameter]
    )

    # ... and the others follow a little, staying under their own warning limit.
    for other, strength in COUPLING[parameter].items():
        warning = limit_value(motor, other, thresholds, "warning")
        readings[other] = readings[other] + progress * strength * (
            warning - baselines[other]
        )


def random_hours(rng, hours, low, high):
    # A random number of hours between `low` and `high` (shares of the period).
    first = max(1, int(low * hours))
    last = max(first + 1, int(high * hours))

    return int(rng.integers(first, last))


def simulate(db_path=DB_PATH, motors=1000, days=30, seed=42,
             faulty_fraction=0.08, repaired_fraction=0.5,
             sudden_fraction=0.2, spike_rate=SPIKE_RATE):
    if not Path(db_path).exists():
        # connect() would silently create an empty database file.
        raise FileNotFoundError(
            "Database not found. Run 'python ingest.py' first."
        )

    rng = np.random.default_rng(seed)
    hours = days * 24

    conn = connect(db_path)

    try:
        conn.executescript(SCHEMA_V3_PATH.read_text(encoding="utf-8"))

        thresholds = load_thresholds(conn)
        faults = load_faults(conn)

        if not thresholds or not faults:
            raise ValueError(
                "thresholds/faults are empty. Run 'python ingest.py' first."
            )

        motor_list = [
            make_motor(rng, FIRST_MOTOR_NUMBER + i) for i in range(motors)
        ]

        marks = ",".join("?" * len(motor_list))
        existing = conn.execute(
            f'SELECT COUNT(*) FROM "motors" WHERE "id" IN ({marks});',
            [m["id"] for m in motor_list],
        ).fetchone()[0]

        if existing:
            raise FileExistsError(
                "Simulated motors already exist. Run "
                "'python ingest.py --reset' first to rebuild the database."
            )

        timestamps = [
            START_TIME + timedelta(hours=i) for i in range(hours)
        ]
        text_times = [t.strftime("%Y-%m-%d %H:%M:%S") for t in timestamps]

        # Choose which motors get a fault (faults are rare), and which fault.
        faulty_count = 0
        if faulty_fraction > 0 and motors > 0:
            faulty_count = max(1, round(motors * faulty_fraction))
        faulty_positions = rng.choice(motors, faulty_count, replace=False)
        fault_of = {
            int(position): PARAMETERS[i % len(PARAMETERS)]
            for i, position in enumerate(faulty_positions)
        }

        truth_rows = []
        maintenance_rows = []
        reading_count = 0

        with conn:
            conn.executemany(
                """
                INSERT INTO "motors"
                ("id", "name", "nominal_current", "nominal_rpm")
                VALUES (?, ?, ?, ?);
                """,
                [
                    (m["id"], m["id"], m["nominal_current"], m["nominal_rpm"])
                    for m in motor_list
                ],
            )

            for position, motor in enumerate(motor_list):
                readings = make_healthy_readings(rng, motor, hours)
                add_spikes(rng, readings, motor, thresholds, spike_rate)
                operating_start = float(rng.uniform(500, 5000))

                if position in fault_of:
                    parameter = fault_of[position]
                    fault = faults[parameter]

                    start = random_hours(rng, hours, 0.15, 0.45)

                    if rng.random() < sudden_fraction:
                        kind, shape = "sudden", 1.0
                        ramp = random_hours(rng, hours, 0.01, 0.04)
                    else:
                        kind, shape = "gradual", float(rng.choice(SHAPES))
                        ramp = random_hours(rng, hours, 0.15, 0.30)

                    full = start + ramp

                    repair = None
                    if rng.random() < repaired_fraction:
                        repair = full + random_hours(rng, hours, 0.05, 0.15)

                    inject_fault(
                        readings, motor, parameter, thresholds,
                        start, ramp, shape, repair,
                    )

                    truth_rows.append(
                        (
                            motor["id"],
                            fault["id"],
                            text_times[start],
                            text_times[full],
                            text_times[repair] if repair is not None else None,
                            kind,
                            shape,
                        )
                    )

                    # A technician logs the problem: resolved if it was
                    # repaired, otherwise still open.
                    logged_at = repair if repair is not None else full
                    maintenance_rows.append(
                        (
                            motor["id"],
                            timestamps[logged_at].strftime("%Y-%m-%d"),
                            f"{fault['name']} detected",
                            fault["recommendation"],
                            "resolved" if repair is not None else "open",
                        )
                    )

                readings["vibration"] = np.clip(readings["vibration"], 0, None)

                conn.executemany(
                    """
                    INSERT INTO "sensor_readings"
                    ("motor_id", "timestamp", "temperature", "vibration",
                     "current", "rpm", "operating_hours")
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    zip(
                        [motor["id"]] * hours,
                        text_times,
                        np.round(readings["temperature"], 2).tolist(),
                        np.round(readings["vibration"], 2).tolist(),
                        np.round(readings["current"], 2).tolist(),
                        np.round(readings["rpm"]).astype(int).tolist(),
                        np.round(operating_start + np.arange(hours), 1).tolist(),
                    ),
                )
                reading_count += hours

            conn.executemany(
                """
                INSERT INTO "simulation_truth"
                ("motor_id", "fault_id", "start_time", "full_fault_time",
                 "repair_time", "kind", "shape")
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                truth_rows,
            )

            conn.executemany(
                """
                INSERT INTO "maintenance_logs"
                ("motor_id", "date", "issue", "action", "status")
                VALUES (?, ?, ?, ?, ?);
                """,
                maintenance_rows,
            )
    finally:
        conn.close()

    return {
        "motors": len(motor_list),
        "faulty_motors": len(truth_rows),
        "repaired_motors": sum(1 for row in truth_rows if row[4]),
        "sudden_faults": sum(1 for row in truth_rows if row[5] == "sudden"),
        "sensor_readings": reading_count,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Add simulated motors and sensor readings to the database."
    )
    parser.add_argument("--motors", type=int, default=1000)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--faulty-fraction",
        type=float,
        default=0.08,
        help="share of motors that get a fault (default 0.08 = 8%%)",
    )
    args = parser.parse_args()

    try:
        summary = simulate(
            motors=args.motors,
            days=args.days,
            seed=args.seed,
            faulty_fraction=args.faulty_fraction,
        )
    except (
        FileNotFoundError,
        FileExistsError,
        ValueError,
        sqlite3.Error,
    ) as error:
        print(f"Error: {error}")
        sys.exit(1)

    print("Simulation added:")

    for name, count in summary.items():
        print(f"  {name}: {count}")


if __name__ == "__main__":
    main()
