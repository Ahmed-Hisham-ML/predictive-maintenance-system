import csv
import re
import statistics
from datetime import datetime
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


def load_data(filename):
    with open(filename, newline="") as file:
        reader = csv.DictReader(file)
        return list(reader)

def validate_data(data):
    required_fields = {
        "motor_id",
        "timestamp",
        "temperature",
        "vibration",
        "current",
        "rpm",
        "operating_hours",
    }
    
    for row in data:
        if not required_fields.issubset(row):
            raise ValueError("Missing required fields.")

        if not re.fullmatch(r"^M0(0[1-9]|10)$", row["motor_id"]):
            raise ValueError(f"Invalid motor ID: {row['motor_id']}")

        try:
            datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M")
        except ValueError:
            raise ValueError(
                f"Invalid timestamp: {row['timestamp']}"
            )

        try:
            row["temperature"] = float(row["temperature"])
            row["vibration"] = float(row["vibration"])
            row["current"] = float(row["current"])
            row["rpm"] = float(row["rpm"])
            row["operating_hours"] = float(row["operating_hours"])
        except ValueError:
            raise ValueError(
                f"Invalid numeric value for motor {row['motor_id']}"
            )

        if not -20 <= row["temperature"] <= 150:
            raise ValueError(
                f"Invalid temperature for motor {row['motor_id']}"
            )

        if not 0 <= row["vibration"] <= 30:
            raise ValueError(
                f"Invalid vibration for motor {row['motor_id']}"
            )

        if row["current"] < 0:
            raise ValueError(
                f"Invalid current for motor {row['motor_id']}"
            )

        if row["rpm"] < 0:
            raise ValueError(
                f"Invalid RPM for motor {row['motor_id']}"
            )

        if row["operating_hours"] < 0:
            raise ValueError(
                f"Invalid operating hours for motor {row['motor_id']}"
            )

    return data


def calculate_statistics(readings):
    temperatures = [reading["temperature"] for reading in readings]
    vibrations = [reading["vibration"] for reading in readings]
    currents = [reading["current"] for reading in readings]
    rpms = [reading["rpm"] for reading in readings]

    return {
        "temperature": {
            "min": min(temperatures),
            "average": statistics.mean(temperatures),
            "max": max(temperatures),
        },
        "vibration": {
            "min": min(vibrations),
            "average": statistics.mean(vibrations),
            "max": max(vibrations),
        },
        "current": {
            "min": min(currents),
            "average": statistics.mean(currents),
            "max": max(currents),
        },
        "rpm": {
            "min": min(rpms),
            "average": statistics.mean(rpms),
            "max": max(rpms),
        },
    }


def create_motors(motor_config, sensor_data):
    motors = []

    for row in motor_config:
        motor = Motor(
            row["motor_id"],
            float(row["nominal_current"]),
            int(row["nominal_rpm"]),
        )

        for reading in sensor_data:
            if reading["motor_id"] == motor.motor_id:
                motor.add_reading(reading)

        motors.append(motor)

    return motors


def get_maintenance_history(maintenance_data, motor_id):
    history = []

    for row in maintenance_data:
        if row["motor_id"] == motor_id:
            history.append(row)

    return history


def print_motor_report(result):
    condition = result["condition"]

    condition_styles = {
        "NORMAL": "green",
        "WARNING": "yellow",
        "CRITICAL": "red",
    }

    condition_style = condition_styles.get(condition, "white")

    console.print(
        Panel(
            f"[bold]Motor ID:[/bold] {result['motor_id']}\n"
            f"[bold]Condition:[/bold] "
            f"[{condition_style} bold]{condition}"
            f"[/{condition_style} bold]",
            title="Motor Report",
            border_style=condition_style,
        )
    )

    faults = result["faults"]

    fault_table = Table(title="Detected Faults")
    fault_table.add_column("Fault", style="red")

    if faults:
        for fault in faults:
            fault_table.add_row(fault)
    else:
        fault_table.add_row("None")

    console.print(fault_table)

    stats_table = Table(title="Statistics")

    stats_table.add_column("Parameter")
    stats_table.add_column("Minimum", justify="right")
    stats_table.add_column("Average", justify="right")
    stats_table.add_column("Maximum", justify="right")

    for parameter, values in result["stats"].items():
        stats_table.add_row(
            parameter.capitalize(),
            f"{values['min']:.2f}",
            f"{values['average']:.2f}",
            f"{values['max']:.2f}",
        )

    console.print(stats_table)

    recommendations = result["recommendations"]

    recommendation_table = Table(title="Recommendations")
    recommendation_table.add_column("Recommendation")

    if recommendations:
        for recommendation in recommendations:
            recommendation_table.add_row(recommendation)
    else:
        recommendation_table.add_row("None")

    console.print(recommendation_table)

    history = result["maintenance_history"]

    history_table = Table(title="Maintenance History")

    history_table.add_column("Date")
    history_table.add_column("Issue")
    history_table.add_column("Action")
    history_table.add_column("Status")

    if history:
        for record in history:
            status_style = (
                "green" if record["status"] == "Resolved" else "yellow"
            )

            history_table.add_row(
                record["date"],
                record["issue"],
                record["action"],
                f"[{status_style}]{record['status']}"
                f"[/{status_style}]",
            )
    else:
        history_table.add_row("None", "", "", "")

    console.print(history_table)


def print_all_motors_report(results, overall_condition):
    condition_styles = {
        "NORMAL": "green",
        "WARNING": "yellow",
        "CRITICAL": "red",
    }

    table = Table(title="All Motors Report")

    table.add_column("Motor ID")
    table.add_column("Condition")
    table.add_column("Faults", justify="right")

    for result in results:
        condition = result["condition"]
        style = condition_styles.get(condition, "white")

        fault_count = len(result["faults"])

        table.add_row(
            result["motor_id"],
            f"[{style}]{condition}[/{style}]",
            str(fault_count),
        )

    console.print(table)

    overall_style = condition_styles.get(overall_condition, "white")

    console.print(
        Panel(
            f"[bold]Overall System Status:[/bold] "
            f"[{overall_style} bold]{overall_condition}"
            f"[/{overall_style} bold]",
            border_style=overall_style,
        )
    )


def print_system_summary(results, maintenance_data, overall_condition):
    condition_counts = {
        "NORMAL": 0,
        "WARNING": 0,
        "CRITICAL": 0,
    }

    for result in results:
        condition_counts[result["condition"]] += 1

    open_issues = 0
    resolved_issues = 0

    for record in maintenance_data:
        if record["status"] == "Open":
            open_issues += 1
        elif record["status"] == "Resolved":
            resolved_issues += 1

    summary_table = Table(title="System Summary")

    summary_table.add_column("Metric")
    summary_table.add_column("Value", justify="right")

    summary_table.add_row(
        "Total Motors",
        str(len(results)),
    )

    summary_table.add_row(
        "Normal Motors",
        f"[green]{condition_counts['NORMAL']}[/green]",
    )

    summary_table.add_row(
        "Warning Motors",
        f"[yellow]{condition_counts['WARNING']}[/yellow]",
    )

    summary_table.add_row(
        "Critical Motors",
        f"[red]{condition_counts['CRITICAL']}[/red]",
    )

    summary_table.add_row(
        "Open Maintenance Issues",
        str(open_issues),
    )

    summary_table.add_row(
        "Resolved Maintenance Issues",
        str(resolved_issues),
    )

    console.print(summary_table)

    condition_styles = {
        "NORMAL": "green",
        "WARNING": "yellow",
        "CRITICAL": "red",
    }

    style = condition_styles.get(overall_condition, "white")

    console.print(
        Panel(
            f"[bold]Overall System Status:[/bold] "
            f"[{style} bold]{overall_condition}[/{style} bold]",
            border_style=style,
        )
    )


def print_maintenance_history(history, motor_id):
    table = Table(title=f"Maintenance History — {motor_id}")

    table.add_column("Date")
    table.add_column("Issue")
    table.add_column("Action")
    table.add_column("Status")

    if history:
        for record in history:
            status_style = (
                "green" if record["status"] == "Resolved" else "yellow"
            )

            table.add_row(
                record["date"],
                record["issue"],
                record["action"],
                f"[{status_style}]{record['status']}"
                f"[/{status_style}]",
            )
    else:
        table.add_row("None", "", "", "")

    console.print(table)


def show_menu():
    console.print(
        Panel(
            "[bold]1.[/bold] Analyze Motor\n"
            "[bold]2.[/bold] Analyze All Motors\n"
            "[bold]3.[/bold] Show Maintenance History\n"
            "[bold]4.[/bold] Show System Summary\n"
            "[bold]5.[/bold] Exit",
            title="Predictive Maintenance System",
            border_style="cyan",
        )
    )

    return input("Select an option: ")


def analyze_motor_interactive(analyzer):
    motor_id = input("Enter Motor ID: ").strip().upper()

    for motor in analyzer.motors:
        if motor.motor_id == motor_id:
            result = analyzer.analyze_motor(motor)
            print_motor_report(result)
            return

    console.print(
        f"[red]Motor '{motor_id}' was not found.[/red]"
    )


def show_maintenance_history_interactive(analyzer):
    motor_id = input("Enter Motor ID: ").strip().upper()

    motor_exists = any(
        motor.motor_id == motor_id
        for motor in analyzer.motors
    )

    if not motor_exists:
        console.print(
            f"[red]Motor '{motor_id}' was not found.[/red]"
        )
        return

    history = get_maintenance_history(
        analyzer.maintenance_data,
        motor_id,
    )

    print_maintenance_history(history, motor_id)


class Motor:
    # Thresholds are project-specific and are not industrial standards.
    TEMP_WARNING = 75
    TEMP_CRITICAL = 90

    VIBRATION_WARNING = 4
    VIBRATION_CRITICAL = 7

    CURRENT_RATIO_WARNING = 1.10
    CURRENT_RATIO_CRITICAL = 1.30

    RPM_RATIO_WARNING = 0.95
    RPM_RATIO_CRITICAL = 0.85

    def __init__(self, motor_id, nominal_current, nominal_rpm):
        self.motor_id = motor_id
        self.nominal_current = nominal_current
        self.nominal_rpm = nominal_rpm
        self.readings = []

    def add_reading(self, reading):
        self.readings.append(reading)

    def get_parameter_statuses(self):
        # Return the worst status for each parameter.
        statuses = {
            "temperature": "NORMAL",
            "vibration": "NORMAL",
            "current": "NORMAL",
            "rpm": "NORMAL",
        }

        for reading in self.readings:

            if reading["temperature"] > self.TEMP_CRITICAL:
                statuses["temperature"] = "CRITICAL"

            elif (
                reading["temperature"] > self.TEMP_WARNING
                and statuses["temperature"] != "CRITICAL"
            ):
                statuses["temperature"] = "WARNING"

            if reading["vibration"] > self.VIBRATION_CRITICAL:
                statuses["vibration"] = "CRITICAL"

            elif (
                reading["vibration"] > self.VIBRATION_WARNING
                and statuses["vibration"] != "CRITICAL"
            ):
                statuses["vibration"] = "WARNING"

            current_ratio = (
                reading["current"] / self.nominal_current
            )

            if current_ratio > self.CURRENT_RATIO_CRITICAL:
                statuses["current"] = "CRITICAL"

            elif (
                current_ratio > self.CURRENT_RATIO_WARNING
                and statuses["current"] != "CRITICAL"
            ):
                statuses["current"] = "WARNING"

            rpm_ratio = reading["rpm"] / self.nominal_rpm

            if rpm_ratio < self.RPM_RATIO_CRITICAL:
                statuses["rpm"] = "CRITICAL"

            elif (
                rpm_ratio < self.RPM_RATIO_WARNING
                and statuses["rpm"] != "CRITICAL"
            ):
                statuses["rpm"] = "WARNING"

        return statuses

    def get_condition(self):
        # Return the overall condition of the motor.
        statuses = self.get_parameter_statuses()

        if "CRITICAL" in statuses.values():
            return "CRITICAL"

        if "WARNING" in statuses.values():
            return "WARNING"

        return "NORMAL"

    def detect_faults(self):
        # Return the faults detected in the motor.
        statuses = self.get_parameter_statuses()

        fault_names = {
            "temperature": "HIGH_TEMPERATURE",
            "vibration": "HIGH_VIBRATION",
            "current": "ABNORMAL_CURRENT",
            "rpm": "LOW_RPM",
        }

        faults = []

        for parameter, status in statuses.items():
            if status != "NORMAL":
                faults.append(fault_names[parameter])

        return faults


class MaintenanceAnalyzer:

    def __init__(self, motors, maintenance_data):
        self.motors = motors
        self.maintenance_data = maintenance_data

    def analyze_motor(self, motor):
        analysis = {}

        analysis["motor_id"] = motor.motor_id
        analysis["condition"] = motor.get_condition()
        analysis["faults"] = motor.detect_faults()
        analysis["stats"] = calculate_statistics(
            motor.readings
        )
        analysis["maintenance_history"] = get_maintenance_history(
            self.maintenance_data,
            motor.motor_id,
        )
        analysis["recommendations"] = self.generate_recommendations(
            analysis["faults"]
        )

        return analysis

    def analyze_all(self):
        all_analysis = []

        for motor in self.motors:
            one_analysis = self.analyze_motor(motor)
            all_analysis.append(one_analysis)

        return all_analysis

    def get_overall_condition(self, analyses):
        for analysis in analyses:
            if analysis["condition"] == "CRITICAL":
                return "CRITICAL"

        for analysis in analyses:
            if analysis["condition"] == "WARNING":
                return "WARNING"

        return "NORMAL"

    def generate_recommendations(self, faults):
        recommendations = []

        recommendation_map = {
            "HIGH_TEMPERATURE": "Inspect cooling system",
            "HIGH_VIBRATION": (
                "Inspect bearings and mechanical components"
            ),
            "ABNORMAL_CURRENT": (
                "Inspect motor load and electrical connections"
            ),
            "LOW_RPM": "Inspect drive system",
        }

        for fault in faults:
            if fault in recommendation_map:
                recommendations.append(
                    recommendation_map[fault]
                )

        return recommendations


def main():
    motor_config = load_data("data/motor_config.csv")
    sensor_data = load_data("data/sensor_data.csv")
    maintenance_data = load_data("data/maintenance_log.csv")

    validate_data(sensor_data)

    motors = create_motors(
        motor_config,
        sensor_data,
    )

    analyzer = MaintenanceAnalyzer(
        motors,
        maintenance_data,
    )

    results = analyzer.analyze_all()
    overall_condition = analyzer.get_overall_condition(results)

    while True:
        choice = show_menu()

        if choice == "1":
            analyze_motor_interactive(analyzer)

        elif choice == "2":
            print_all_motors_report(
                results,
                overall_condition,
            )

        elif choice == "3":
            show_maintenance_history_interactive(analyzer)

        elif choice == "4":
            print_system_summary(
                results,
                maintenance_data,
                overall_condition,
            )

        elif choice == "5":
            print("Exiting...")
            break

        else:
            print("Invalid option. Please try again.")


if __name__ == "__main__":
    main()