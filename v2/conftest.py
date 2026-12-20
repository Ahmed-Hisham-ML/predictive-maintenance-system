import pytest


@pytest.fixture
def csv_dir(tmp_path):
    """A tiny, valid set of the 3 CSV files (so tests do not need your data)."""
    folder = tmp_path / "data"
    folder.mkdir()

    (folder / "motor_config.csv").write_text(
        "motor_id,nominal_current,nominal_rpm\n"
        "M001,10,1500\n"
        "M002,8,1500\n"
    )

    (folder / "sensor_data.csv").write_text(
        "motor_id,timestamp,temperature,vibration,current,rpm,operating_hours\n"
        "M001,2026-09-18 10:00,62.4,2.1,8.5,1480,1200.0\n"
        "M001,2026-09-18 11:00,80.0,2.2,8.5,1480,1201.0\n"
        "M001,2026-09-18 12:00,63.0,2.0,8.6,1478,1202.0\n"
        "M002,2026-09-18 10:00,61.0,2.0,6.8,1485,900.0\n"
        "M002,2026-09-18 11:00,61.5,8.0,6.8,1485,901.0\n"
    )

    (folder / "maintenance_log.csv").write_text(
        "date,motor_id,issue,action,status\n"
        "2026-09-01,M001,Bearing noise,Replaced bearing,Resolved\n"
        "2026-09-10,M002,Overheating,Inspect fan,Open\n"
    )

    return folder
