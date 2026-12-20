import pytest

import plots
from db import connect, load_tables
from ingest import ingest
from rules import classify_readings, detection_delays
from simulate import simulate


@pytest.fixture
def simulated(csv_dir, tmp_path):
    db_path = tmp_path / "t.db"
    ingest(csv_dir, db_path)
    simulate(db_path, motors=10, days=30, faulty_fraction=0.4)

    conn = connect(db_path)
    tables = load_tables(conn)
    conn.close()

    classified = classify_readings(
        tables["readings"], tables["motors"], tables["thresholds"]
    )

    return tables, classified


def test_all_three_plots_create_image_files(simulated, tmp_path):
    tables, classified = simulated
    truth = tables["truth"]
    first = truth.iloc[0]

    paths = [
        plots.plot_motor(
            tables["readings"], tables["motors"], tables["thresholds"],
            first["motor_id"], first["parameter"], truth, tmp_path,
        ),
        plots.plot_fleet_status(classified, tmp_path),
        plots.plot_detection_delays(detection_delays(classified, truth), tmp_path),
    ]

    for path in paths:
        assert path.exists() and path.stat().st_size > 0


def test_rules_notice_every_injected_fault(simulated):
    tables, classified = simulated

    delays = detection_delays(classified, tables["truth"])

    assert len(delays) == 4
    assert delays["warning_hours"].notna().all()
    assert (delays["warning_hours"] <= delays["critical_hours"]).all()
