"""
rSQLite result formatter.

Responsibilities:
- Format SQL query results as readable terminal tables
- Display query status and execution information
- Provide Rich renderables for terminal output
"""

import json

from rich import box
from rich.table import Table
from rich.text import Text


def format_value(value):
    """Convert a SQL value into a readable string."""

    if value is None:
        return "NULL"

    return str(value)


def is_id_column(column):
    """Identify ID columns by their names."""

    name = str(column).lower()

    return name in {"id", "cid"} or name.endswith("_id")


def format_cell(value, column):
    """Format a SQL result cell with an appropriate color."""

    if value is None:
        return Text("NULL", style="dim italic")

    if is_id_column(column):
        return Text(format_value(value), style="bold bright_cyan")

    if isinstance(value, (int, float)):
        return Text(format_value(value), style="green")

    return Text(format_value(value), style="white")


def render(response):
    """Build a Rich renderable from a SQL query response."""

    if isinstance(response, str):
        response = json.loads(response)

    if not response.get("ok", False):
        error = response.get("error", "Unknown error")

        return Text(
            f"SQL error: {error}",
            style="bold red"
        )

    cols = response.get("columns", [])
    rows = response.get("rows", [])
    execution_time_ms = response.get("execution_time", 0) * 1000

    # Queries that do not return a result table.
    if not cols:
        rows_affected = response.get("rows_affected", 0)

        return Text(
            f"OK ({rows_affected} rows affected)",
            style="bold green"
        )

    # Create the SQL results table.
    table = Table(
        box=box.ROUNDED,
        header_style="bold cyan",
        border_style="blue",
        show_header=True,
        show_lines=False,
        expand=False
    )

    # Add columns.
    for index, column in enumerate(cols):

        values = [
            row[index]
            for row in rows
            if index < len(row) and row[index] is not None
        ]

        numeric_column = (
            bool(values)
            and all(isinstance(value, (int, float)) for value in values)
        )

        table.add_column(
            str(column),
            justify="right" if numeric_column else "left",
            overflow="fold"
        )

    # Add formatted rows.
    for row in rows:
        cells = [
            format_cell(row[index], column)
            if index < len(row)
            else Text("")
            for index, column in enumerate(cols)
        ]

        table.add_row(*cells)

    # Display execution information below the table.
    row_count = len(rows)
    row_label = "row" if row_count == 1 else "rows"

    table.caption = (
        f"{row_count} {row_label} returned "
        f"({execution_time_ms:.2f} ms)"
    )
    table.caption_style = "dim"

    return table
