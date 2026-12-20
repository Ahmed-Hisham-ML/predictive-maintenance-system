import pytest

from db import connect
from ingest import ingest
from simulate import simulate


def build_db(tmp_path, csv_dir, name, **options):
    db_path = tmp_path / name
    ingest(csv_dir, db_path)
    summary = simulate(db_path, **options)

    return db_path, summary


def fetch(db_path, query, params=()):
    conn = connect(db_path)

    try:
        return [tuple(row) for row in conn.execute(query, params)]
    finally:
        conn.close()


def test_simulation_adds_expected_rows(tmp_path, csv_dir):
    db_path, summary = build_db(
        tmp_path, csv_dir, "a.db", motors=10, days=30, faulty_fraction=0.4
    )

    assert summary["motors"] == 10
    assert summary["faulty_motors"] == 4
    assert summary["sensor_readings"] == 10 * 30 * 24

    readings = fetch(
        db_path,
        'SELECT COUNT(*) FROM "sensor_readings" WHERE "motor_id" >= ?;',
        ("M011",),
    )[0][0]

    assert readings == 10 * 30 * 24


def test_faults_are_rare_by_default(tmp_path, csv_dir):
    _, summary = build_db(tmp_path, csv_dir, "a.db", motors=100, days=10)

    assert summary["faulty_motors"] == 8


def test_same_seed_gives_same_data(tmp_path, csv_dir):
    options = dict(motors=5, days=10, faulty_fraction=0.4)
    first, _ = build_db(tmp_path, csv_dir, "a.db", seed=7, **options)
    second, _ = build_db(tmp_path, csv_dir, "b.db", seed=7, **options)
    third, _ = build_db(tmp_path, csv_dir, "c.db", seed=8, **options)

    query = (
        'SELECT * FROM "sensor_readings" WHERE "motor_id" >= ? '
        'ORDER BY "motor_id", "timestamp";'
    )

    rows_first = fetch(first, query, ("M011",))

    assert rows_first == fetch(second, query, ("M011",))
    assert rows_first != fetch(third, query, ("M011",))


def test_every_motor_has_its_own_baseline(tmp_path, csv_dir):
    db_path, _ = build_db(
        tmp_path, csv_dir, "a.db", motors=20, days=10, faulty_fraction=0
    )

    averages = [
        row[0]
        for row in fetch(
            db_path,
            """
            SELECT AVG("temperature") FROM "sensor_readings"
            WHERE "motor_id" >= 'M011' GROUP BY "motor_id";
            """,
        )
    ]

    assert max(averages) - min(averages) > 2


def test_healthy_motors_never_reach_warning(tmp_path, csv_dir):
    db_path, _ = build_db(
        tmp_path, csv_dir, "a.db", motors=50, days=30, faulty_fraction=0.2
    )

    rows = fetch(
        db_path,
        """
        SELECT COUNT(*)
        FROM "sensor_readings"
        JOIN "motors" ON "motors"."id" = "sensor_readings"."motor_id"
        WHERE "motor_id" >= 'M011'
          AND "motor_id" NOT IN (SELECT "motor_id" FROM "simulation_truth")
          AND (
              "temperature" > 75
              OR "vibration" > 4
              OR "current" > 1.10 * "nominal_current"
              OR "rpm" < 0.95 * "nominal_rpm"
          );
        """,
    )

    assert rows[0][0] == 0


def test_unrepaired_faults_end_critical_and_repaired_ones_end_healthy(
    tmp_path, csv_dir
):
    db_path, summary = build_db(
        tmp_path, csv_dir, "a.db", motors=40, days=30, faulty_fraction=0.5
    )

    rows = fetch(
        db_path,
        """
        SELECT "faults"."parameter", "simulation_truth"."repair_time",
               "latest_readings"."temperature", "latest_readings"."vibration",
               "latest_readings"."current", "latest_readings"."rpm",
               "motors"."nominal_current", "motors"."nominal_rpm"
        FROM "simulation_truth"
        JOIN "faults" ON "faults"."id" = "simulation_truth"."fault_id"
        JOIN "latest_readings"
            ON "latest_readings"."motor_id" = "simulation_truth"."motor_id"
        JOIN "motors" ON "motors"."id" = "simulation_truth"."motor_id";
        """,
    )

    assert len(rows) == 20
    assert 0 < summary["repaired_motors"] < 20

    for parameter, repair_time, *values in rows:
        temperature, vibration, current, rpm, nominal_current, nominal_rpm = values

        past_critical = {
            "temperature": temperature > 90,
            "vibration": vibration > 7,
            "current": current > 1.30 * nominal_current,
            "rpm": rpm < 0.85 * nominal_rpm,
        }[parameter]
        past_warning = {
            "temperature": temperature > 75,
            "vibration": vibration > 4,
            "current": current > 1.10 * nominal_current,
            "rpm": rpm < 0.95 * nominal_rpm,
        }[parameter]

        if repair_time is None:
            assert past_critical
        else:
            assert not past_warning


def test_every_fault_leaves_a_maintenance_log(tmp_path, csv_dir):
    db_path, summary = build_db(
        tmp_path, csv_dir, "a.db", motors=40, days=30, faulty_fraction=0.5
    )

    logs = dict(
        fetch(
            db_path,
            """
            SELECT "status", COUNT(*) FROM "maintenance_logs"
            WHERE "motor_id" >= 'M011' GROUP BY "status";
            """,
        )
    )

    assert logs["resolved"] == summary["repaired_motors"]
    assert logs["open"] == summary["faulty_motors"] - summary["repaired_motors"]


def test_simulation_refuses_to_run_twice(tmp_path, csv_dir):
    db_path, _ = build_db(tmp_path, csv_dir, "a.db", motors=5, days=10)

    with pytest.raises(FileExistsError):
        simulate(db_path, motors=5, days=10)


def test_simulation_needs_the_database_first(tmp_path):
    with pytest.raises(FileNotFoundError):
        simulate(tmp_path / "missing.db")
