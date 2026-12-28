import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "motors.db"
SCHEMA_PATHS = [BASE_DIR / "schema.sql", BASE_DIR / "schema_v3.sql"]


def connect(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    # SQLite does not enforce foreign keys unless this is run
    # on every connection.
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


def create_schema(conn):
    for path in SCHEMA_PATHS:
        conn.executescript(path.read_text(encoding="utf-8"))


def load_tables(conn):
    """Read every table the program needs into a pandas DataFrame."""

    def query(sql, **options):
        return pd.read_sql_query(sql, conn, **options)

    tables = {}

    tables["motors"] = query(
        """
        SELECT "id", "name", "nominal_current", "nominal_rpm"
        FROM "motors"
        ORDER BY "id";
        """
    )

    tables["readings"] = query(
        """
        SELECT "id", "motor_id", "timestamp", "temperature", "vibration",
               "current", "rpm", "operating_hours"
        FROM "sensor_readings"
        ORDER BY "motor_id", "timestamp";
        """,
        parse_dates=["timestamp"],
    )

    tables["thresholds"] = query(
        """
        SELECT "parameter", "warning", "critical", "basis", "direction"
        FROM "thresholds"
        ORDER BY "id";
        """
    )

    tables["faults"] = query(
        """
        SELECT "id", "name", "parameter", "recommendation"
        FROM "faults"
        ORDER BY "id";
        """
    )

    maintenance = query(
        """
        SELECT "date", "motor_id", "issue", "action", "status"
        FROM "maintenance_logs"
        ORDER BY "id";
        """
    )
    # The database stores 'open' / 'resolved'; the screen shows 'Open' / 'Resolved'.
    maintenance["status"] = maintenance["status"].str.capitalize()
    tables["maintenance"] = maintenance

    # Only simulated motors have a ground truth (which fault was injected).
    tables["truth"] = query(
        """
        SELECT "simulation_truth"."motor_id", "faults"."parameter",
               "faults"."name" AS "fault",
               "simulation_truth"."start_time",
               "simulation_truth"."full_fault_time",
               "simulation_truth"."repair_time",
               "simulation_truth"."kind", "simulation_truth"."shape"
        FROM "simulation_truth"
        JOIN "faults" ON "faults"."id" = "simulation_truth"."fault_id"
        ORDER BY "simulation_truth"."motor_id";
        """,
        parse_dates=["start_time", "full_fault_time", "repair_time"],
    )

    return tables


def save_detected_faults(conn, detected):
    """Replace the detected_faults table with the latest rule results."""
    rows = detected[["reading_id", "fault_id", "severity"]].values.tolist()

    with conn:
        conn.execute('DELETE FROM "detected_faults";')
        conn.executemany(
            """
            INSERT INTO "detected_faults" ("reading_id", "fault_id", "severity")
            VALUES (?, ?, ?);
            """,
            rows,
        )
