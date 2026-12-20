import plots
import report
from db import DB_PATH, connect, load_tables, save_detected_faults
from rules import (
    classify_readings,
    detection_delays,
    motor_statistics,
    overall_condition,
    summarize_motors,
    to_detected_faults,
)

# A motor's condition is judged on its last 24 hours of readings.
WINDOW_HOURS = 24


def analyze_motor_interactive(summary, stats, maintenance):
    motor_id = input("Enter Motor ID: ").strip().upper()
    row = summary[summary["motor_id"] == motor_id]

    if row.empty:
        report.console.print(f"[red]Motor '{motor_id}' was not found.[/red]")
        return

    history = maintenance[maintenance["motor_id"] == motor_id]
    report.print_motor_report(
        row.iloc[0], stats.loc[motor_id], history, WINDOW_HOURS
    )


def show_history_interactive(motors, maintenance):
    motor_id = input("Enter Motor ID: ").strip().upper()

    if motor_id not in set(motors["id"]):
        report.console.print(f"[red]Motor '{motor_id}' was not found.[/red]")
        return

    report.print_history(
        maintenance[maintenance["motor_id"] == motor_id], motor_id
    )


def create_plots(tables, classified):
    motors, truth = tables["motors"], tables["truth"]

    motor_id = input(
        "Motor ID for the detail plot (Enter = first simulated faulty motor): "
    ).strip().upper()

    if not motor_id:
        motor_id = truth.iloc[0]["motor_id"] if not truth.empty else motors.iloc[0]["id"]

    if motor_id not in set(motors["id"]):
        report.console.print(f"[red]Motor '{motor_id}' was not found.[/red]")
        return

    # Plot the parameter that really failed, or temperature if unknown.
    parameter = "temperature"
    injected = truth[truth["motor_id"] == motor_id]
    if not injected.empty:
        parameter = injected.iloc[0]["parameter"]

    paths = [
        plots.plot_motor(
            tables["readings"], motors, tables["thresholds"],
            motor_id, parameter, truth,
        ),
        plots.plot_fleet_status(classified),
    ]

    if not truth.empty:
        paths.append(
            plots.plot_detection_delays(detection_delays(classified, truth))
        )

    for path in paths:
        report.console.print(f"Saved {path}")


def main():
    if not DB_PATH.exists():
        report.console.print(
            "[red]Database not found. Run 'python ingest.py' first.[/red]"
        )
        return

    conn = connect()

    try:
        tables = load_tables(conn)
        classified = classify_readings(
            tables["readings"], tables["motors"], tables["thresholds"]
        )

        # Keep the detected_faults table in sync with the rules.
        save_detected_faults(
            conn, to_detected_faults(classified, tables["faults"])
        )
    finally:
        conn.close()

    summary = summarize_motors(classified, tables["faults"], WINDOW_HOURS)
    stats = motor_statistics(tables["readings"])
    overall = overall_condition(summary)
    maintenance = tables["maintenance"]

    while True:
        choice = report.show_menu()

        if choice == "1":
            analyze_motor_interactive(summary, stats, maintenance)

        elif choice == "2":
            report.print_all_motors(summary, WINDOW_HOURS)
            report.print_overall(overall)

        elif choice == "3":
            show_history_interactive(tables["motors"], maintenance)

        elif choice == "4":
            report.print_system_summary(summary, maintenance, overall)

        elif choice == "5":
            create_plots(tables, classified)

        elif choice == "6":
            print("Exiting...")
            break

        else:
            print("Invalid option. Please try again.")


if __name__ == "__main__":
    main()
