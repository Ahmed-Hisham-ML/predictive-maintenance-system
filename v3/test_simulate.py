import pytest

from db import connect
from ingest import ingest
from simulate import COUPLING, simulate

HIGHER_IS_WORSE = {
    "temperature": True,
    "vibration": True,
    "current": True,
    "rpm": False,
}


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


def mean_of(db_path, parameter, motor_id, where):
    return fetch(
        db_path,
        f'SELECT AVG("{parameter}") FROM "sensor_readings" '
        f'WHERE "motor_id" = ? AND {where};',
        (motor_id,),
    )[0][0]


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


def test_temperature_follows_a_daily_load_cycle(tmp_path, csv_dir):
    db_path, _ = build_db(
        tmp_path, csv_dir, "a.db", motors=5, days=30, faulty_fraction=0,
        spike_rate=0,
    )

    by_hour = [
        row[0]
        for row in fetch(
            db_path,
            """
            SELECT AVG("temperature") FROM "sensor_readings"
            WHERE "motor_id" = 'M011'
            GROUP BY CAST(strftime('%H', "timestamp") AS INTEGER);
            """,
        )
    ]

    assert len(by_hour) == 24
    assert max(by_hour) - min(by_hour) > 1.5


def test_healthy_motors_never_reach_critical_and_rarely_warn(tmp_path, csv_dir):
    db_path, _ = build_db(
        tmp_path, csv_dir, "a.db", motors=200, days=30, faulty_fraction=0.1
    )

    healthy = (
        '"motor_id" >= \'M011\' AND "motor_id" NOT IN '
        '(SELECT "motor_id" FROM "simulation_truth")'
    )
    critical = fetch(
        db_path,
        f"""
        SELECT COUNT(*) FROM "sensor_readings"
        JOIN "motors" ON "motors"."id" = "sensor_readings"."motor_id"
        WHERE {healthy} AND (
            "temperature" > 90 OR "vibration" > 7
            OR "current" > 1.30 * "nominal_current"
            OR "rpm" < 0.85 * "nominal_rpm"
        );
        """,
    )[0][0]
    with_warning = fetch(
        db_path,
        f"""
        SELECT COUNT(DISTINCT "motor_id") FROM "sensor_readings"
        JOIN "motors" ON "motors"."id" = "sensor_readings"."motor_id"
        WHERE {healthy} AND (
            "temperature" > 75 OR "vibration" > 4
            OR "current" > 1.10 * "nominal_current"
            OR "rpm" < 0.95 * "nominal_rpm"
        );
        """,
    )[0][0]

    assert critical == 0
    assert with_warning < 0.3 * 180      # 180 healthy motors


def test_unrepaired_faults_end_critical_and_repaired_ones_end_healthy(
    tmp_path, csv_dir
):
    db_path, summary = build_db(
        tmp_path, csv_dir, "a.db", motors=40, days=30, faulty_fraction=0.5
    )

    truth = fetch(
        db_path,
        """
        SELECT "simulation_truth"."motor_id", "faults"."parameter",
               "simulation_truth"."repair_time"
        FROM "simulation_truth"
        JOIN "faults" ON "faults"."id" = "simulation_truth"."fault_id";
        """,
    )

    assert len(truth) == 20
    assert 0 < summary["repaired_motors"] < 20

    last_day = '"timestamp" >= \'2026-10-30 00:00:00\''

    for motor_id, parameter, repair_time in truth:
        nominal_current, nominal_rpm = fetch(
            db_path,
            'SELECT "nominal_current", "nominal_rpm" FROM "motors" WHERE "id" = ?;',
            (motor_id,),
        )[0]
        mean = mean_of(db_path, parameter, motor_id, last_day)

        critical, warning = {
            "temperature": (90, 75),
            "vibration": (7, 4),
            "current": (1.30 * nominal_current, 1.10 * nominal_current),
            "rpm": (0.85 * nominal_rpm, 0.95 * nominal_rpm),
        }[parameter]

        if repair_time is None:
            past_critical = mean > critical if HIGHER_IS_WORSE[parameter] else mean < critical
            assert past_critical
        else:
            past_warning = mean > warning if HIGHER_IS_WORSE[parameter] else mean < warning
            assert not past_warning


def test_a_fault_moves_the_other_parameters_too_but_not_past_warning(
    tmp_path, csv_dir
):
    db_path, _ = build_db(
        tmp_path, csv_dir, "a.db", motors=60, days=30, faulty_fraction=0.5,
        repaired_fraction=0, sudden_fraction=0,
    )

    truth = fetch(
        db_path,
        """
        SELECT "simulation_truth"."motor_id", "faults"."parameter"
        FROM "simulation_truth"
        JOIN "faults" ON "faults"."id" = "simulation_truth"."fault_id";
        """,
    )

    assert len(truth) == 30

    first_day = '"timestamp" < \'2026-10-02 00:00:00\''
    last_day = '"timestamp" >= \'2026-10-30 00:00:00\''

    for motor_id, main in truth:
        for other in COUPLING[main]:
            before = mean_of(db_path, other, motor_id, first_day)
            after = mean_of(db_path, other, motor_id, last_day)

            if HIGHER_IS_WORSE[other]:
                assert after > before
            else:
                assert after < before


def test_truth_records_kind_and_shape(tmp_path, csv_dir):
    db_path, summary = build_db(
        tmp_path, csv_dir, "a.db", motors=40, days=30, faulty_fraction=0.5,
        sudden_fraction=1,
    )

    kinds = {row[0] for row in fetch(db_path, 'SELECT "kind" FROM "simulation_truth";')}
    shapes = {row[0] for row in fetch(db_path, 'SELECT "shape" FROM "simulation_truth";')}

    assert kinds == {"sudden"}
    assert shapes == {1.0}
    assert summary["sudden_faults"] == 20

    _, mixed = build_db(
        tmp_path, csv_dir, "b.db", motors=100, days=30, faulty_fraction=0.5,
        sudden_fraction=0.3,
    )

    assert 0 < mixed["sudden_faults"] < mixed["faulty_motors"]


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
