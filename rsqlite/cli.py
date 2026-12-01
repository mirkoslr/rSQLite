#!/usr/bin/env python3
"""
rSQLite command-line interface.

Responsibilities:
- Parse command-line arguments
- Configure and connect to the selected server
- Execute SQL commands and interactive queries
- Display query results
- Export query results to files
- Close the transport connection
"""

import argparse
import json

import RNS

from rich import box
from rich.console import Console
from rich.prompt import Prompt
from rich.table import Table

from prompt_toolkit import prompt
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.styles import Style

from pygments.lexers.sql import SqlLexer


from pathlib import Path
from datetime import date

from rsqlite import config
from rsqlite import formatter
from rsqlite import exporter
from rsqlite import transport
from rsqlite import shell
from rsqlite.identity import prepare_identity
from rsqlite.initializer import initialize_environment


console = Console()

dispatch_command = shell.dispatch_command
execute_command = shell.execute_command

CONFIG_FILE = Path.home() / ".rsqlite" / "config" / "rsqlite-cli.conf"
VERSION = "0.1.0"


# SQL syntax highlighting.
SQL_STYLE = Style.from_dict({
    "pygments.keyword": "bold #C084FC",
    "pygments.name": "#E5E7EB",
    "pygments.name.builtin": "bold #67E8F9",
    "pygments.literal.number": "#4ADE80",
    "pygments.literal.string": "#4ADE80",
    "pygments.operator": "#FBBF24",
    "pygments.punctuation": "#9CA3AF",
    "pygments.comment": "italic #6B7280",
})

SQL_LEXER = PygmentsLexer(SqlLexer)


def show_servers(servers):
    """Display configured servers in a Rich table."""

    table = Table(
        title="Configured servers",
        box=box.ROUNDED,
        header_style="bold cyan",
        border_style="blue",
        show_lines=False
    )

    table.add_column("#", justify="right", style="bold yellow")
    table.add_column("Server", style="bold white")
    table.add_column("Destination Hash", style="dim cyan")

    for index, server in enumerate(servers, start=1):
        table.add_row(
            str(index),
            server["name"],
            server["destination_hash"]
        )

    console.print()
    console.print(table)


def choose_server(servers):
    """Let the user select a configured server."""

    show_servers(servers)

    choices = [
        str(index)
        for index in range(1, len(servers) + 1)
    ]

    choice = Prompt.ask(
        "[bold cyan]Select server[/bold cyan]",
        choices=choices,
        default="1"
    )

    return servers[int(choice) - 1]


def read_sql_line(prompt_text):
    """Read one line with SQL syntax highlighting."""

    return prompt(
        prompt_text,
        lexer=SQL_LEXER,
        style=SQL_STYLE
    )


def sql_prompt(servers):
    """Run the interactive SQL prompt and execute queries."""

    lines = []

    while True:
        try:
            prompt_text = "rSQL> " if not lines else "...   "
            line = read_sql_line(prompt_text)

        except (EOFError, KeyboardInterrupt):
            print()
            break

        line = line.strip()

        cmd, arg = dispatch_command(line)

        if cmd == "quit":
            break

        if cmd:
            result = execute_command(cmd, arg, servers)

            if result is not None:
                if isinstance(result, str):
                    print(result)
                else:
                    console.print(formatter.render(result))

            continue

        # Empty line: execute a single-line query.
        if not line and not lines:
            continue

        # Empty line after starting a query: execute it.
        if not line and lines:
            query = "\n".join(lines)
            lines = []

            try:
                response = transport.execute(query)
                console.print(formatter.render(response))
            except Exception as e:
                console.print(
                    f"[bold red]Error:[/bold red] {e}"
                )

            continue

        lines.append(line)

        # Semicolon terminates the SQL statement.
        if line.endswith(";"):
            query = "\n".join(lines)
            lines = []

            try:
                response = transport.execute(query)
                console.print(formatter.render(response))
            except Exception as e:
                console.print(
                    f"[bold red]Error:[/bold red] {e}"
                )


def main():
    """Parse command-line arguments and run the rSQLite client."""

    parser = argparse.ArgumentParser(description="rSQLite client")

    parser.add_argument(
        "-c",
        "--config",
        default=CONFIG_FILE,
        help="Configuration file"
    )

    parser.add_argument(
        "--init",
        action="store_true",
        help="Create the default rSQLite environment and exit",
    )

    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable Reticulum debug logging"
    )

    parser.add_argument(
        "--print-identity",
        action="store_true",
        help="Print client identity information and exit",
    )

    parser.add_argument(
        "-e", "--export",
        metavar="TABLE",
        help="Export a database table"
    )

    parser.add_argument(
        "-f", "--format",
        choices=["csv", "json", "txt"],
        default="csv",
        help="Export format (default: csv)"
    )

    parser.add_argument(
        "-o", "--output",
        metavar="FILE",
        help="Output file path"
    )

    args = parser.parse_args()

    if args.init:
        try:
            initialize_environment()
        except FileExistsError as exc:
            parser.exit(1, f"Initialization stopped. {exc}\n")
        except Exception as exc:
            parser.exit(1, f"Initialization failed: {exc}\n")
        return

    # Quiet by default, verbose only when debugging.
    transport.set_debug(args.debug)

    identity_file, servers = config.load_config(args.config)

    if args.print_identity:
        identity = prepare_identity(identity_file)
        print("rSQLite Identity")
        print("----------------")
        print(f"Identity file : {identity_file}")
        print(f"Identity hash : {RNS.prettyhexrep(identity.hash)}")
        return

    # Application header.
    console.print()
    console.print("[bold bright_cyan]rSQLite[/bold bright_cyan]")
    console.print(
        "[dim]Remote SQLite Database Access over Reticulum[/dim]"
    )
    console.print(f"[dim]Version {VERSION}[/dim]")
    console.print()

    # Client identity.
    console.print(
        f"[bold cyan]Client identity:[/bold cyan] "
        f"[white]{identity_file}[/white]"
    )
    console.print()

    # Server selection.
    server = choose_server(servers)

    # Display selected server information.
    console.print(
        f"\n[bold green]Selected server:[/bold green] "
        f"{server['name']}"
    )

    console.print(
        f"[dim]Destination hash:[/dim] "
        f"[cyan]{server['destination_hash']}[/cyan]\n"
    )

    try:
        transport.connect(
            identity_file,
            server["destination_hash"]
        )

        if args.export:
            query = (
                f'SELECT * FROM '
                f'"{args.export.replace(chr(34), chr(34) * 2)}"'
            )

            response = transport.execute(query)

            result = (
                json.loads(response)
                if isinstance(response, str)
                else response
            )

            if not result.get("ok", False):
                console.print(formatter.render(result))
                return

            output_file = args.output or (
                f"{args.export}."
                f"{date.today().strftime('%d.%m.%y')}."
                f"{args.format}"
            )

            exporters = {
                "csv": exporter.export_csv,
                "json": exporter.export_json,
                "txt": exporter.export_txt,
            }

            exporters[args.format](result, output_file)

            console.print(
                f"[bold green]Export completed:[/bold green] "
                f"{output_file}"
            )

            return

        sql_prompt(servers)

    except Exception as e:
        console.print(
            f"[bold red]Error:[/bold red] {e}"
        )

    finally:
        transport.close()


if __name__ == "__main__":
    main()
    