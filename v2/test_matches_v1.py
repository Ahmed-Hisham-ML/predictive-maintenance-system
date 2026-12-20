import importlib.util
from pathlib import Path

import pytest

from db import connect, load_tables
from ingest import ingest
from rules import classify_readings, summarize_motors

# Works when this folder (v2/) sits inside the repo next to V1's
# project.py and data/. Otherwise the test is skipped.
V1_FILE = Path(__file__).resolve().parent.parent / "project.py"
V1_DATA = Path(__file__).resolve().parent.parent / "data"

pytestmark = pytest.mark.skipif(
    not (V1_FILE.exists() and (V1_DATA / "sensor_data.csv").exists()),
    reason="V1 project.py and data/ not found next to v2/",
)


def load_v1():
    spec = importlib.util.spec_from_file_location("v1_project", V1_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


def test_v2_rules_give_the_same_answers_as_v1(tmp_path):
    v1 = load_v1()

    motor_config = v1.load_data(V1_DATA / "motor_config.csv")
    sensor_data = v1.validate_data(v1.load_data(V1_DATA / "sensor_data.csv"))
    expected = {
        motor.motor_id: (motor.get_condition(), motor.detect_faults())
        for motor in v1.create_motors(motor_config, sensor_data)
    }

    db_path = tmp_path / "t.db"
    ingest(V1_DATA, db_path)

    conn = connect(db_path)
    tables = load_tables(conn)
    conn.close()

    classified = classify_readings(
        tables["readings"], tables["motors"], tables["thresholds"]
    )
    # hours=None = judge the whole history, like V1 does
    summary = summarize_motors(classified, tables["faults"], hours=None)
    actual = {
        row.motor_id: (row.condition, row.faults)
        for row in summary.itertuples()
    }

    assert actual == expected
