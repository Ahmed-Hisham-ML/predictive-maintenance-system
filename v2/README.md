# Motor Maintenance & Monitoring System — V2

A Python condition-monitoring system for electric motors. Sensor readings live in an **SQLite database**, a set of **threshold rules** (applied with pandas) classifies every motor as `NORMAL`, `WARNING` or `CRITICAL`, and a **simulator** generates a realistic fleet with known faults so the rules can be measured.

> **Current version:** V2.0.0 — rule-based. It does **not** use machine learning yet (planned for V3, see [Roadmap](#roadmap)).
> **All sensor data is synthetic** (a hand-written 10-motor demo set from V1 plus a simulated fleet). See [Simulated data](#simulated-data).

---

## What changed since V1

| | V1 | V2 |
|---|---|---|
| Data storage | 3 CSV files | SQLite database (6 tables + 1 ground-truth table, 2 views) |
| Thresholds | constants inside the `Motor` class | `thresholds` table |
| Analysis | `Motor` / `MaintenanceAnalyzer` classes, loops over readings | pandas: whole columns judged at once (`rules.py`) |
| Motor condition | worst reading in the whole history | worst reading in the **last 24 hours** (history still available) |
| Data size | 100 readings, 10 motors | 72,000+ readings, 110 motors |
| Output | Rich terminal reports | Rich reports **+ 3 matplotlib plots** |
| Tests | 3 (loading, validation, statistics) | 29 (rules at their exact limits, ingest, simulator, plots, V1 parity) |

V1 is kept untouched in the repository (tag `v1.0.0`).

---

## Plots

| | |
|---|---|
| ![One motor](docs/motor_detail.png) | **Motor detail** — one parameter over time, the warning/critical limits, and the moment the fault *really* started (simulated motors only). |
| ![Fleet status](docs/fleet_status.png) | **Fleet status** — how many motors had a warning-or-worse / critical reading each day. |
| ![Detection delays](docs/detection_delays.png) | **Detection delay** — hours between a fault really starting and the rules noticing it (first warning / first critical). This is the baseline a future ML model has to beat. |

---

## How it works

```mermaid
flowchart LR
    CSV[V1 CSV files] -->|ingest.py| DB[(motors.db)]
    SIM[simulate.py] --> DB
    DB -->|db.py| DF[pandas DataFrames]
    DF -->|rules.py| LV[levels, conditions, faults]
    LV --> CLI[project.py + report.py]
    LV --> PLT[plots.py]
    LV -->|detected_faults| DB
```

1. `ingest.py` validates the V1 CSV files and copies them into the database once.
2. `simulate.py` (optional) adds simulated motors, readings, maintenance logs and the ground truth.
3. `project.py` loads the tables into DataFrames, classifies every reading with `rules.py`, refreshes the `detected_faults` table, and starts the menu.

---

## Database design

The schema comes from my CS50 SQL final project and gained one table (`simulation_truth`) in V2.

```mermaid
erDiagram
    motors ||--o{ sensor_readings : "has"
    motors ||--o{ maintenance_logs : "has"
    motors ||--o| simulation_truth : "may have"
    sensor_readings ||--o{ detected_faults : "triggers"
    faults ||--o{ detected_faults : "classifies"
    faults ||--o{ simulation_truth : "injected as"
    thresholds ||--o{ faults : "defines limits for"

    motors {
        TEXT id PK
        TEXT name
        REAL nominal_current
        REAL nominal_rpm
    }
    sensor_readings {
        INTEGER id PK
        TEXT motor_id FK
        NUMERIC timestamp
        REAL temperature
        REAL vibration
        REAL current
        REAL rpm
        REAL operating_hours
    }
    maintenance_logs {
        INTEGER id PK
        TEXT motor_id FK
        NUMERIC date
        TEXT issue
        TEXT action
        TEXT status
    }
    thresholds {
        INTEGER id PK
        TEXT parameter UK
        REAL warning
        REAL critical
        TEXT basis
        TEXT direction
    }
    faults {
        INTEGER id PK
        TEXT name UK
        TEXT parameter FK
        TEXT recommendation
    }
    detected_faults {
        INTEGER reading_id PK
        INTEGER fault_id PK
        TEXT severity
    }
    simulation_truth {
        INTEGER id PK
        TEXT motor_id FK
        INTEGER fault_id FK
        TEXT start_time
        TEXT full_fault_time
        TEXT repair_time
    }
```

- **`thresholds`** holds the limits instead of hard-coding them. `basis` says whether a limit is absolute or a ratio of the motor's nominal value; `direction` says whether a value is abnormal above or below it (low RPM).
- **`detected_faults`** is derived data (which fault was found in which reading) stored on purpose to keep history. The program rewrites it from the rules every time it starts, so it never drifts out of sync.
- **`simulation_truth`** records which fault the simulator injected, when it started, when it was fully developed and when it was repaired. It is independent of the rules, so the rules can be checked against it.
- Views: `latest_readings` (newest reading per motor) and `open_issues`.
- Integrity: foreign keys (enabled on every connection), `CHECK` constraints on values and statuses, `UNIQUE(motor_id, timestamp)`.

---

## Rules

Limits are **project-specific, not industrial standards**. Comparisons are strict: a value exactly on a limit is still in the lower class.

| Parameter | Warning | Critical |
|---|---:|---:|
| Temperature | > 75 °C | > 90 °C |
| Vibration | > 4 | > 7 |
| Current | > 110% of nominal | > 130% of nominal |
| RPM | < 95% of nominal | < 85% of nominal |

- Each reading gets a level per parameter; the motor's condition is the **worst level in the last 24 hours** (`WINDOW_HOURS` in `project.py`). Passing `hours=None` to the rule functions judges the whole history like V1 did.
- A parameter that is not `NORMAL` maps to a fault (`HIGH_TEMPERATURE`, `HIGH_VIBRATION`, `ABNORMAL_CURRENT`, `LOW_RPM`) with a predefined recommendation.
- Statistics (min / average / max) use all readings of a motor.

---

## Simulated data

`simulate.py` adds motors `M011`… to the database:

- **Healthy behaviour:** every motor has its own baseline (temperature, vibration, load, speed) plus random noise, one reading per hour.
- **Faults are rare:** 8% of the motors by default. Each faulty motor gets one fault on one parameter that grows linearly until it is clearly past its critical limit.
- **Repairs:** about half of the faults are repaired (the motor returns to normal) and logged in `maintenance_logs` as `resolved`; the others stay `open`.
- **Reproducible:** fixed seed (`--seed`, default 42).

Defaults: 100 motors, 30 days, 72,000 readings. Options:

```bash
python simulate.py --motors 200 --days 60 --faulty-fraction 0.05 --seed 7
```

The fault shape, the noise level and the independence between parameters are my assumptions, not measurements.

---

## Installation and usage

Requirements: Python 3.11+.

```bash
pip install -r requirements.txt
python ingest.py --reset     # create motors.db from the CSV files in data/
python simulate.py           # optional: add the simulated fleet
python project.py            # start the menu
```

Menu:

```text
1. Analyze Motor          report for one motor (condition, faults, statistics, recommendations, history)
2. Analyze All Motors     the motors that need attention, worst first
3. Show Maintenance History
4. Show System Summary    counts per condition and open/resolved issues
5. Create Plots           saves 3 PNG files in plots/
6. Exit
```

---

## Testing

```bash
python -m pytest
```

| File | Covers |
|---|---|
| `test_rules.py` | values exactly on and just past each limit, nominal-ratio logic, 24-hour window vs whole history, detected faults, detection delay |
| `test_ingest.py` | row counts, lowercase status, timestamp format, invalid rows rejected and no half-built database left |
| `test_simulate.py` | reproducibility, rare faults, per-motor baselines, healthy motors never reach a warning, repaired and unrepaired faults, maintenance logs |
| `test_plots.py` | the three plots are created, the rules notice every injected fault |
| `test_matches_v1.py` | V2 gives the same condition and faults as V1 on the same CSV data (including values exactly on the limits) |

`test_matches_v1.py` compares against V1's `project.py`, so it only runs when this folder sits inside the repository next to V1's `project.py` and `data/`; otherwise pytest reports it as skipped.

---

## Project structure

```text
v2/
├── project.py          menu (entry point)
├── rules.py            threshold rules with pandas
├── report.py           Rich terminal reports
├── plots.py            matplotlib plots
├── db.py               connection, schema, loading tables as DataFrames
├── ingest.py           CSV -> database (validation included)
├── simulate.py         simulated fleet with ground truth
├── schema.sql          tables, indexes and views
├── schema_v2.sql       simulation_truth table
├── data/               V1 CSV files
├── conftest.py         small CSV fixture for the tests
└── test_*.py
```

---

## Design decisions

- **Thresholds in the database,** so changing a limit does not mean changing code.
- **Functions on DataFrames instead of classes:** pandas judges a whole column at once, so the V1 `Motor` and `MaintenanceAnalyzer` classes were no longer needed. V1 remains as the object-oriented version.
- **Validation before writing:** `ingest.py` checks everything first and removes the database if anything fails halfway.
- **Ground truth kept separate** from the rules' output, so the rules are measured against something they did not produce.

---

## Limitations

- All data is synthetic; the rules were never tested on real motors.
- A single reading past a limit is enough to raise a warning. Real systems usually require several consecutive readings, which would reduce false alarms.
- In the simulation a fault affects one parameter only. In a real motor one fault (for example a worn bearing) moves vibration, temperature and current together.
- A motor that stops sending data keeps the condition of its last readings; there is no "no data" state.
- All readings are loaded into memory; this suits tens of thousands of rows, not millions.
- Thresholds are fixed per parameter, not adapted to each motor.

---

## Roadmap

- **V3 — machine learning:** anomaly detection trained on healthy data, evaluated with precision, recall and **lead time** against the rule-based detection delays shown above. The simulator will first be extended so a fault moves several parameters together.
- **V4 — computer vision** (only if it fits the problem).

---

## Author

**Ahmed Hisham Mashhour** — Mechatronics Engineer.
GitHub: [Ahmed-Hisham-ML](https://github.com/Ahmed-Hisham-ML)

---

## License

A personal educational and portfolio project.
