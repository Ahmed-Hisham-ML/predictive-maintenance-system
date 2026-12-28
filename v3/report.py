from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()

STYLES = {"NORMAL": "green", "WARNING": "yellow", "CRITICAL": "red"}


def paint(text, style):
    return f"[{style}]{text}[/{style}]"


def print_table(title, columns, rows, right=()):
    table = Table(title=title)

    for column in columns:
        table.add_column(
            column, justify="right" if column in right else "left"
        )

    for row in rows:
        table.add_row(*[str(cell) for cell in row])

    console.print(table)


def print_overall(condition):
    style = STYLES[condition]

    console.print(
        Panel(
            f"[bold]Overall System Status:[/bold] "
            f"[{style} bold]{condition}[/{style} bold]",
            border_style=style,
        )
    )


def show_menu():
    console.print(
        Panel(
            "[bold]1.[/bold] Analyze Motor\n"
            "[bold]2.[/bold] Analyze All Motors\n"
            "[bold]3.[/bold] Show Maintenance History\n"
            "[bold]4.[/bold] Show System Summary\n"
            "[bold]5.[/bold] Create Plots\n"
            "[bold]6.[/bold] Exit",
            title="Motor Maintenance & Monitoring System",
            border_style="cyan",
        )
    )

    return input("Select an option: ")


def history_rows(history):
    if history.empty:
        return [("None", "", "", "")]

    return [
        (
            row.date,
            row.issue,
            row.action,
            paint(row.status, "green" if row.status == "Resolved" else "yellow"),
        )
        for row in history.itertuples()
    ]


def print_history(history, motor_id):
    print_table(
        f"Maintenance History - {motor_id}",
        ["Date", "Issue", "Action", "Status"],
        history_rows(history),
    )


def print_motor_report(row, stats, history, hours):
    style = STYLES[row["condition"]]

    console.print(
        Panel(
            f"[bold]Motor ID:[/bold] {row['motor_id']}\n"
            f"[bold]Condition:[/bold] "
            f"{paint(row['condition'], style + ' bold')} "
            f"(last {hours} hours)",
            title="Motor Report",
            border_style=style,
        )
    )

    print_table(
        "Detected Faults", ["Fault"],
        [(fault,) for fault in row["faults"]] or [("None",)],
    )

    print_table(
        "Statistics (all readings)",
        ["Parameter", "Minimum", "Average", "Maximum"],
        [
            (
                parameter.capitalize(),
                f"{stats[(parameter, 'min')]:.2f}",
                f"{stats[(parameter, 'mean')]:.2f}",
                f"{stats[(parameter, 'max')]:.2f}",
            )
            for parameter in stats.index.get_level_values(0).unique()
        ],
        right=["Minimum", "Average", "Maximum"],
    )

    print_table(
        "Recommendations", ["Recommendation"],
        [(text,) for text in row["recommendations"]] or [("None",)],
    )

    print_history(history, row["motor_id"])


def print_all_motors(summary, hours):
    # With many motors, list only the ones that need attention.
    problems = summary[summary["condition"] != "NORMAL"].copy()
    problems["rank"] = problems["condition"].map(
        {"CRITICAL": 0, "WARNING": 1}
    )
    problems = problems.sort_values(["rank", "motor_id"])

    if problems.empty:
        console.print("[green]All motors are NORMAL.[/green]")
        return

    print_table(
        f"Motors needing attention (last {hours} hours)",
        ["Motor ID", "Condition", "Faults"],
        [
            (
                row.motor_id,
                paint(row.condition, STYLES[row.condition]),
                len(row.faults),
            )
            for row in problems.itertuples()
        ],
        right=["Faults"],
    )

    normal = len(summary) - len(problems)
    console.print(f"{normal} other motors are NORMAL (not listed).")


def print_system_summary(summary, maintenance, overall):
    counts = summary["condition"].value_counts()

    print_table(
        "System Summary",
        ["Metric", "Value"],
        [
            ("Total Motors", len(summary)),
            ("Normal Motors", paint(counts.get("NORMAL", 0), "green")),
            ("Warning Motors", paint(counts.get("WARNING", 0), "yellow")),
            ("Critical Motors", paint(counts.get("CRITICAL", 0), "red")),
            ("Open Maintenance Issues", (maintenance["status"] == "Open").sum()),
            (
                "Resolved Maintenance Issues",
                (maintenance["status"] == "Resolved").sum(),
            ),
        ],
        right=["Value"],
    )

    print_overall(overall)
