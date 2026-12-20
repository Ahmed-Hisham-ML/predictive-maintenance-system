# Motor Maintenance & Monitoring System

A Python-based rule-driven system for monitoring the condition of electric motors using sensor data, predefined thresholds, and maintenance records.

The system loads motor configuration, sensor readings, and maintenance history from CSV files. It validates the input data, analyzes motor conditions, detects faults, calculates sensor statistics, and generates maintenance recommendations through an interactive command-line interface.

> **Latest version: V2.0.0** — SQLite database, pandas rules, simulator and plots. See [v2/](v2/).
>
> This page documents **V1.0.0** (CSV files, object-oriented design), which stays in this folder.

---

## Overview

The Motor Maintenance & Monitoring System is designed as a lightweight condition-monitoring application for electric motors.

The system evaluates four main operating parameters:

- Temperature
- Vibration
- Current
- RPM

Each parameter is compared against predefined project-specific thresholds. Based on the detected conditions, every motor is classified as:

- `NORMAL`
- `WARNING`
- `CRITICAL`

The system also provides maintenance history, sensor statistics, fault detection, and rule-based maintenance recommendations.

This project is currently a **rule-based monitoring system**. It does not use machine learning or predictive models.

---

## Features

- Load motor configuration from CSV files
- Load sensor readings from CSV files
- Load maintenance records from CSV files
- Validate sensor data and input ranges
- Create and manage motor objects using Object-Oriented Programming
- Monitor temperature, vibration, current, and RPM
- Compare current and RPM against each motor's nominal values
- Classify motor conditions as `NORMAL`, `WARNING`, or `CRITICAL`
- Detect specific motor faults
- Generate rule-based maintenance recommendations
- Calculate minimum, average, and maximum sensor values
- Display individual motor reports
- Display all-motor analysis
- Display maintenance history
- Display system-wide condition summaries
- Provide an interactive command-line interface
- Generate formatted terminal reports using Rich
- Automated testing using pytest

---

## Condition Monitoring

The system uses the following project-specific thresholds:

| Parameter | Warning | Critical |
|---|---:|---:|
| Temperature | > 75°C | > 90°C |
| Vibration | > 4 | > 7 |
| Current | > 110% of nominal | > 130% of nominal |
| RPM | < 95% of nominal | < 85% of nominal |

These thresholds are **project-specific** and are not intended to represent industrial standards. Comparisons are strict: a value exactly on a limit is still in the lower class.

### Condition Classification

The overall condition of a motor is determined using the worst detected parameter condition:

- **`CRITICAL`** — at least one parameter exceeds its critical threshold.
- **`WARNING`** — no critical condition exists, but at least one parameter exceeds its warning threshold.
- **`NORMAL`** — all monitored parameters remain within the normal range.

Current and RPM are evaluated relative to the nominal values defined for each motor.

### Fault Detection

The system maps abnormal parameter conditions to specific fault categories:

| Condition | Fault |
|---|---|
| High temperature | `HIGH_TEMPERATURE` |
| High vibration | `HIGH_VIBRATION` |
| Abnormal current | `ABNORMAL_CURRENT` |
| Low RPM | `LOW_RPM` |

---

## System Workflow

```text
CSV Data
   ↓
Data Loading
   ↓
Data Validation
   ↓
Motor Creation
   ↓
Sensor Analysis
   ↓
Fault Detection
   ↓
Condition Classification
   ↓
Recommendations
   ↓
Terminal Reports
```

---

## System Architecture

The project uses a hybrid design combining procedural programming with Object-Oriented Programming.

### `Motor`

The `Motor` class represents an individual motor.

It stores:

- Motor ID
- Nominal current
- Nominal RPM
- Sensor readings

It is responsible for:

- Adding sensor readings
- Evaluating parameter conditions
- Determining the motor's overall condition
- Detecting faults

### `MaintenanceAnalyzer`

The `MaintenanceAnalyzer` class coordinates the analysis of motors.

It is responsible for:

- Analyzing individual motors
- Analyzing all motors
- Determining the overall system condition
- Generating maintenance recommendations

### Standalone Functions

Standalone functions handle general application tasks such as:

- Loading CSV data
- Validating sensor data
- Calculating statistics
- Creating motor objects
- Retrieving maintenance history
- Generating terminal reports
- Handling interactive user input

This separation keeps motor-specific logic inside the `Motor` class while application-level analysis and reporting remain separate.

---

## Project Structure

```text
Motor-Maintenance-system/
├── data/
│   ├── motor_config.csv
│   ├── sensor_data.csv
│   └── maintenance_log.csv
├── project.py
├── test_project.py
├── requirements.txt
└── README.md
```

### Files

| File | Description |
|---|---|
| `project.py` | Main application, motor logic, analysis, reporting, and CLI |
| `test_project.py` | Automated tests for project functions |
| `requirements.txt` | External Python dependencies |
| `data/motor_config.csv` | Motor nominal configuration |
| `data/sensor_data.csv` | Motor sensor readings |
| `data/maintenance_log.csv` | Maintenance records |
| `README.md` | Project documentation |

---

## Data Model

The system uses three CSV files.

### `motor_config.csv`

Contains the nominal configuration for each motor.

```text
motor_id,nominal_current,nominal_rpm
```

### `sensor_data.csv`

Contains sensor readings collected for each motor.

```text
motor_id,timestamp,temperature,vibration,current,rpm,operating_hours
```

### `maintenance_log.csv`

Contains maintenance records associated with individual motors.

```text
date,motor_id,issue,action,status
```

The `motor_id` field connects the motor configuration, sensor readings, and maintenance records.

The sample files in `data/` are synthetic: they were written by hand to demonstrate every condition.

---

## Data Validation

Before analysis, sensor data is validated for:

- Required fields
- Motor ID format
- Timestamp format
- Numeric values
- Temperature range
- Vibration range
- Non-negative current
- Non-negative RPM
- Non-negative operating hours

The validation layer helps prevent invalid sensor data from entering the analysis process.

---

## Command-Line Interface

When the application starts, the user is presented with the following menu:

```text
1. Analyze Motor
2. Analyze All Motors
3. Show Maintenance History
4. Show System Summary
5. Exit
```

### Analyze Motor

Allows the user to enter a motor ID and view:

- Motor condition
- Detected faults
- Sensor statistics
- Maintenance recommendations
- Maintenance history

### Analyze All Motors

Analyzes all configured motors and displays their:

- Motor IDs
- Conditions
- Number of detected faults

It also displays the overall system condition.

### Show Maintenance History

Displays maintenance records for a selected motor.

If no maintenance records exist, the system displays:

```text
None
```

### Show System Summary

Displays:

- Total number of motors
- Number of normal motors
- Number of warning motors
- Number of critical motors
- Open maintenance issues
- Resolved maintenance issues
- Overall system condition

---

## Technologies

### Python

The core programming language used to implement the system.

### Python Standard Library

The project uses:

- `csv` — CSV data processing
- `re` — motor ID validation
- `statistics` — statistical calculations
- `datetime` — timestamp validation

### Rich

Used to create formatted terminal:

- Tables
- Panels
- Condition indicators
- Reports

### pytest

Used for automated testing of important project functions.

---

## Installation

### Requirements

- Python 3
- pip

Install the required packages:

```bash
pip install -r requirements.txt
```

---

## Usage

Run the application from the project root:

```bash
python project.py
```

The application will start the interactive command-line interface.

---

## Testing

Automated tests are included in `test_project.py`.

Run the test suite with:

```bash
python -m pytest
```

The tests cover important functionality such as:

- CSV data loading
- Data validation
- Statistical calculations

---

## Design Philosophy

The project intentionally uses a relatively simple architecture.

Rather than introducing unnecessary frameworks or complex abstractions, the system focuses on:

- Clear Python fundamentals
- Object-Oriented Programming
- Data validation
- Rule-based analysis
- Separation of responsibilities
- Automated testing
- Readable terminal reporting

The goal is to provide a practical foundation for a motor-monitoring application while keeping the implementation understandable and maintainable.

---

## Limitations

The current V1 implementation has several limitations:

- Sensor data is provided through static CSV files.
- Monitoring is not performed in real time.
- Fault detection is based on fixed rule-based thresholds.
- The thresholds are project-specific rather than industrial standards.
- The system does not currently use machine learning.
- Sensor readings are analyzed from the available dataset rather than continuously streamed from physical sensors.
- Maintenance recommendations are predefined based on detected fault categories.
- A motor's condition comes from its worst reading in the whole dataset, so one old bad reading keeps the motor flagged (V2 judges the last 24 hours instead).

---

## Future Work

Possible future improvements include:

### Real-Time Monitoring

Integrate the system with real sensor sources or an IoT platform to process motor measurements continuously.

### Database Integration — done in V2

Replace or supplement CSV storage with a database for larger datasets and persistent monitoring history.

### Data Visualization — partly done in V2 (static plots)

Add dashboards and time-series visualizations for:

- Temperature trends
- Vibration trends
- Current behavior
- RPM changes
- Motor condition over time

### Advanced Analytics

Introduce statistical anomaly detection and trend analysis to identify abnormal behavior before fixed thresholds are reached.

### Machine Learning

Develop machine-learning models for:

- Anomaly detection
- Fault classification
- Remaining Useful Life (RUL) estimation
- Predictive maintenance

### Automated Alerts

Add notifications when a motor reaches a warning or critical condition.

### Web Interface

Develop a web-based dashboard for monitoring multiple motors and viewing historical data.

---

## Version

### V1.0.0

The first stable version of the Motor Maintenance & Monitoring System.

V1 provides:

- CSV-based data processing
- Input validation
- Rule-based motor condition monitoring
- Fault detection
- Maintenance recommendations
- Maintenance history
- System summaries
- Rich terminal reports
- Automated tests

---

## Author

**Ahmed Hisham Mashhour**

Mechatronics Engineer focused on Python, Machine Learning, and AI.

GitHub: [Ahmed-Hisham-ML](https://github.com/Ahmed-Hisham-ML)

---

## License

This project is currently provided as a personal educational and portfolio project.
