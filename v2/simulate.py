import argparse
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from db import BASE_DIR, DB_PATH, connect

SCHEMA_V2_PATH = BASE_DIR / "schema_v2.sql"

FIRST_MOTOR_NUMBER = 11          # V1 has M001-M010, simulated start at M011
START_TIME = datetime(2026, 10, 1, 0, 0)

PARAMETERS = ["temperature", "vibration", "current", "rpm"]

# Every motor gets its own healthy baseline, picked inside these ranges.
TEMPERATURE_RANGE = (58, 66)
VIBRATION_RANGE = (1.5, 2.5)
LOAD_RATIO_RANGE = (0.75, 0.90)     # healthy current / nominal current
RPM_RATIO_RANGE = (0.98, 0.99)      # healthy rpm / nominal rpm

# How much a healthy reading wobbles around its baseline.
NOISE_TEMPERATURE = 1.5
NOISE_VIBRATION = 0.2
NOISE_CURRENT_RATIO = 0.02          # of nominal current
NOISE_RPM_RATIO = 0.005             # of nominal rpm


def load_thresholds(conn):
    rows = conn.execute(
        """
        SELECT "parameter", "critical", "basis", "direction"
        FROM "thresholds";
        """
    )

    return {row["parameter"]: dict(row) for row in rows}


def load_faults(conn):
    rows = conn.execute(
        'SELECT "id", "name", "parameter", "recommendation" FROM "faults";'
    )

    return {row["parameter"]: dict(row) for row in rows}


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
    # The typical (average) healthy value of each parameter.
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


def make_healthy_readings(rng, motor, hours):
    # baseline + random noise, for every hour
    baselines = healthy_baselines(motor)
    noise = noise_levels(motor)

    return {
        parameter: baselines[parameter]
        + rng.normal(0, noise[parameter], hours)
        for parameter in PARAMETERS
    }


def fault_target(motor, parameter, thresholds):
    # Where the parameter ends up when the fault is fully developed:
    # past its critical limit by 4 times the normal noise, so random noise
    # cannot pull a developed fault back under the limit.
    limit = thresholds[parameter]
    critical = limit["critical"]

    if limit["basis"] == "nominal_ratio":
        nominal = (
            motor["nominal_current"]
            if parameter == "current"
            else motor["nominal_rpm"]
        )
        critical = critical * nominal

    margin = 4 * noise_levels(motor)[parameter]

    if limit["direction"] == "above":
        return critical + margin

    return critical - margin


def inject_fault(readings, motor, parameter, thresholds, start, ramp,
                 repair=None):
    # progress goes 0 -> 1 between `start` and `start + ramp`, then stays at 1
    # (fault fully developed). After `repair` it drops back to 0.
    hours = len(readings[parameter])
    progress = np.clip((np.arange(hours) - start) / ramp, 0, 1)

    if repair is not None:
        progress[repair:] = 0

    baseline = healthy_baselines(motor)[parameter]
    target = fault_target(motor, parameter, thresholds)

    readings[parameter] = readings[parameter] + progress * (
        target - baseline
    )


def simulate(db_path=DB_PATH, motors=100, days=30, seed=42,
             faulty_fraction=0.08, repaired_fraction=0.5):
    if not Path(db_path).exists():
        # connect() would silently create an empty database file.
        raise FileNotFoundError(
            "Database not found. Run 'python ingest.py' first."
        )

    rng = np.random.default_rng(seed)
    hours = days * 24

    conn = connect(db_path)

    try:
        conn.executescript(SCHEMA_V2_PATH.read_text(encoding="utf-8"))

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

        reading_rows = []
        truth_rows = []
        maintenance_rows = []

        for position, motor in enumerate(motor_list):
            readings = make_healthy_readings(rng, motor, hours)
            operating_start = float(rng.uniform(500, 5000))

            if position in fault_of:
                parameter = fault_of[position]
                fault = faults[parameter]

                start = int(rng.integers(int(0.15 * hours), int(0.45 * hours)))
                ramp = int(rng.integers(int(0.15 * hours), int(0.30 * hours)))
                full = start + ramp

                repair = None
                if rng.random() < repaired_fraction:
                    repair = full + int(
                        rng.integers(int(0.05 * hours), int(0.15 * hours))
                    )

                inject_fault(
                    readings, motor, parameter, thresholds, start, ramp, repair
                )

                truth_rows.append(
                    (
                        motor["id"],
                        fault["id"],
                        text_times[start],
                        text_times[full],
                        text_times[repair] if repair is not None else None,
                    )
                )

                # A technician logs the problem: resolved if it was repaired,
                # otherwise still open.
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

            for i in range(hours):
                reading_rows.append(
                    (
                        motor["id"],
                        text_times[i],
                        round(float(readings["temperature"][i]), 2),
                        round(float(readings["vibration"][i]), 2),
                        round(float(readings["current"][i]), 2),
                        round(float(readings["rpm"][i])),
                        round(operating_start + i, 1),
                    )
                )

        with conn:
            conn.executemany(
                """
                INSERT INTO "motors"
                ("id", "name", "nominal_current", "nominal_rpm")
                VALUES (?, ?, ?, ?);
                """,
                [
                    (
                        m["id"],
                        m["id"],
                        m["nominal_current"],
                        m["nominal_rpm"],
                    )
                    for m in motor_list
                ],
            )

            conn.executemany(
                """
                INSERT INTO "sensor_readings"
                ("motor_id", "timestamp", "temperature", "vibration",
                 "current", "rpm", "operating_hours")
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                reading_rows,
            )

            conn.executemany(
                """
                INSERT INTO "simulation_truth"
                ("motor_id", "fault_id", "start_time", "full_fault_time",
                 "repair_time")
                VALUES (?, ?, ?, ?, ?);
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
        "sensor_readings": len(reading_rows),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Add simulated motors and sensor readings to the database."
    )
    parser.add_argument("--motors", type=int, default=100)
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
