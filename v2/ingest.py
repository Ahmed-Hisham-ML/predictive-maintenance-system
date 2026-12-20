import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

from db import BASE_DIR, DB_PATH, connect, create_schema

DATA_DIR = BASE_DIR / "data"

SENSOR_COLUMNS = [
    "temperature",
    "vibration",
    "current",
    "rpm",
    "operating_hours",
]

# Limits used in the V1 validation.
TEMPERATURE_RANGE = (-20, 150)
VIBRATION_RANGE = (0, 30)

# Same limits as V1 (Motor class). They live in the database from now on.
THRESHOLDS = [
    ("temperature", 75, 90, "absolute", "above"),
    ("vibration", 4, 7, "absolute", "above"),
    ("current", 1.10, 1.30, "nominal_ratio", "above"),
    ("rpm", 0.95, 0.85, "nominal_ratio", "below"),
]

# Same fault names and recommendations as V1 (MaintenanceAnalyzer).
FAULTS = [
    ("HIGH_TEMPERATURE", "temperature", "Inspect cooling system"),
    (
        "HIGH_VIBRATION",
        "vibration",
        "Inspect bearings and mechanical components",
    ),
    (
        "ABNORMAL_CURRENT",
        "current",
        "Inspect motor load and electrical connections",
    ),
    ("LOW_RPM", "rpm", "Inspect drive system"),
]


def read_csv(path, required_columns):
    data = pd.read_csv(path)

    missing = set(required_columns) - set(data.columns)

    if missing:
        raise ValueError(f"{Path(path).name}: missing columns {sorted(missing)}")

    return data


def to_numbers(data, columns, name):
    for column in columns:
        try:
            data[column] = pd.to_numeric(data[column])
        except ValueError:
            raise ValueError(f"{name}: '{column}' has a non-numeric value")


def read_motor_config(path):
    data = read_csv(path, ["motor_id", "nominal_current", "nominal_rpm"])
    to_numbers(data, ["nominal_current", "nominal_rpm"], "motor_config.csv")

    return data


def read_sensor_data(path):
    data = read_csv(path, ["motor_id", "timestamp"] + SENSOR_COLUMNS)

    try:
        data["timestamp"] = pd.to_datetime(
            data["timestamp"], format="%Y-%m-%d %H:%M"
        )
    except ValueError:
        raise ValueError("sensor_data.csv: timestamp must be YYYY-MM-DD HH:MM")

    to_numbers(data, SENSOR_COLUMNS, "sensor_data.csv")

    invalid = (
        data[SENSOR_COLUMNS].isna().any(axis=1)
        | ~data["temperature"].between(*TEMPERATURE_RANGE)
        | ~data["vibration"].between(*VIBRATION_RANGE)
        | (data[["current", "rpm", "operating_hours"]] < 0).any(axis=1)
    )

    if invalid.any():
        first = data.loc[invalid.idxmax(), "motor_id"]
        raise ValueError(
            f"sensor_data.csv: {int(invalid.sum())} invalid row(s), "
            f"first one for motor {first}"
        )

    return data


def read_maintenance(path):
    data = read_csv(path, ["date", "motor_id", "issue", "action", "status"])
    data["status"] = data["status"].str.strip().str.lower()

    if not data["status"].isin(["open", "resolved"]).all():
        raise ValueError("maintenance_log.csv: status must be Open or Resolved")

    return data


def ingest(data_dir=DATA_DIR, db_path=DB_PATH, reset=False):
    data_dir = Path(data_dir)
    db_path = Path(db_path)

    # Read and validate everything BEFORE touching the database.
    motor_config = read_motor_config(data_dir / "motor_config.csv")
    sensor_data = read_sensor_data(data_dir / "sensor_data.csv")
    maintenance = read_maintenance(data_dir / "maintenance_log.csv")

    if db_path.exists():
        if not reset:
            raise FileExistsError(
                f"{db_path.name} already exists. "
                "Use --reset to rebuild it from the CSV files."
            )
        db_path.unlink()

    # The database stores time as text: 'YYYY-MM-DD HH:MM:SS'.
    sensor_data["timestamp"] = sensor_data["timestamp"].dt.strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    # The CSV has no motor name, so the id is used as the name.
    motor_config["name"] = motor_config["motor_id"]

    conn = connect(db_path)

    try:
        create_schema(conn)

        with conn:
            conn.executemany(
                """
                INSERT INTO "thresholds"
                ("parameter", "warning", "critical", "basis", "direction")
                VALUES (?, ?, ?, ?, ?);
                """,
                THRESHOLDS,
            )

            conn.executemany(
                """
                INSERT INTO "faults" ("name", "parameter", "recommendation")
                VALUES (?, ?, ?);
                """,
                FAULTS,
            )

            conn.executemany(
                """
                INSERT INTO "motors"
                ("id", "name", "nominal_current", "nominal_rpm")
                VALUES (?, ?, ?, ?);
                """,
                motor_config[
                    ["motor_id", "name", "nominal_current", "nominal_rpm"]
                ].values.tolist(),
            )

            conn.executemany(
                """
                INSERT INTO "sensor_readings"
                ("motor_id", "timestamp", "temperature", "vibration",
                 "current", "rpm", "operating_hours")
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                sensor_data[
                    ["motor_id", "timestamp"] + SENSOR_COLUMNS
                ].values.tolist(),
            )

            conn.executemany(
                """
                INSERT INTO "maintenance_logs"
                ("motor_id", "date", "issue", "action", "status")
                VALUES (?, ?, ?, ?, ?);
                """,
                maintenance[
                    ["motor_id", "date", "issue", "action", "status"]
                ].values.tolist(),
            )
    except Exception:
        # Do not leave a half-filled database behind.
        conn.close()
        db_path.unlink(missing_ok=True)
        raise

    conn.close()

    return {
        "motors": len(motor_config),
        "sensor_readings": len(sensor_data),
        "maintenance_logs": len(maintenance),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Copy the V1 CSV data into the SQLite database."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="delete the existing database and rebuild it",
    )
    args = parser.parse_args()

    try:
        counts = ingest(reset=args.reset)
    except (
        FileNotFoundError,
        FileExistsError,
        ValueError,
        sqlite3.Error,
    ) as error:
        print(f"Error: {error}")
        sys.exit(1)

    print(f"Created {DB_PATH.name}:")

    for table, count in counts.items():
        print(f"  {table}: {count} rows")


if __name__ == "__main__":
    main()
