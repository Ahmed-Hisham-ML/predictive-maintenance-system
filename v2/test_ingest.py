import sqlite3
from pathlib import Path

import pytest

from db import BASE_DIR, connect
from ingest import ingest


def test_ingest_copies_every_row(csv_dir, tmp_path):
    counts = ingest(csv_dir, tmp_path / "t.db")

    assert counts == {"motors": 2, "sensor_readings": 5, "maintenance_logs": 2}


def test_ingest_fills_thresholds_and_faults(csv_dir, tmp_path):
    db_path = tmp_path / "t.db"
    ingest(csv_dir, db_path)

    conn = connect(db_path)
    thresholds = conn.execute('SELECT COUNT(*) FROM "thresholds";').fetchone()[0]
    faults = conn.execute('SELECT COUNT(*) FROM "faults";').fetchone()[0]
    conn.close()

    assert (thresholds, faults) == (4, 4)


def test_ingest_stores_full_timestamps_and_lowercase_status(csv_dir, tmp_path):
    db_path = tmp_path / "t.db"
    ingest(csv_dir, db_path)

    conn = connect(db_path)
    timestamp = conn.execute(
        'SELECT "timestamp" FROM "sensor_readings" ORDER BY "id" LIMIT 1;'
    ).fetchone()[0]
    statuses = {
        row[0] for row in conn.execute('SELECT "status" FROM "maintenance_logs";')
    }
    conn.close()

    assert timestamp == "2026-09-18 10:00:00"
    assert statuses == {"open", "resolved"}


def test_ingest_refuses_existing_database_unless_reset(csv_dir, tmp_path):
    db_path = tmp_path / "t.db"
    ingest(csv_dir, db_path)

    with pytest.raises(FileExistsError):
        ingest(csv_dir, db_path)

    ingest(csv_dir, db_path, reset=True)


def test_invalid_sensor_row_is_rejected_and_no_database_is_left(csv_dir, tmp_path):
    sensor_file = Path(csv_dir) / "sensor_data.csv"
    sensor_file.write_text(
        sensor_file.read_text()
        + "M001,2026-09-18 13:00,62.0,99,8.5,1480,1203.0\n"   # vibration 99
    )
    db_path = tmp_path / "t.db"

    with pytest.raises(ValueError):
        ingest(csv_dir, db_path)

    assert not db_path.exists()


def test_unknown_motor_in_readings_is_rejected_and_no_database_is_left(csv_dir, tmp_path):
    sensor_file = Path(csv_dir) / "sensor_data.csv"
    sensor_file.write_text(
        sensor_file.read_text() + "M099,2026-09-18 13:00,62,2,8,1480,10.0\n"
    )
    db_path = tmp_path / "t.db"

    with pytest.raises(sqlite3.IntegrityError):
        ingest(csv_dir, db_path)

    assert not db_path.exists()


def test_invalid_maintenance_status_is_rejected(csv_dir, tmp_path):
    log = Path(csv_dir) / "maintenance_log.csv"
    log.write_text(log.read_text().replace("Resolved", "Done"))

    with pytest.raises(ValueError):
        ingest(csv_dir, tmp_path / "t.db")


@pytest.mark.skipif(
    not (BASE_DIR / "data" / "sensor_data.csv").exists(),
    reason="no data/ folder next to the code",
)
def test_your_real_csv_files_ingest(tmp_path):
    counts = ingest(BASE_DIR / "data", tmp_path / "t.db")

    assert counts["sensor_readings"] > 0
