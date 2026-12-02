"""TITAN command-line interface."""

import os
import shutil
from pathlib import Path
from typing import Annotated

import typer
import yaml
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from titan.core.config import load_config
from titan.modules.virtualization.preflight import build_proxmox_preflight
from titan.orchestrator import StepStatus
from titan.providers.proxmox.client import ProxmoxClient

app = typer.Typer(
    name="titan",
    help="Infrastructure Automation & Orchestration Platform",
    no_args_is_help=True,
)

proxmox_app = typer.Typer(
    name="proxmox",
    help="Manage the Proxmox VE provider.",
    no_args_is_help=True,
)

app.add_typer(proxmox_app, name="proxmox")

console = Console()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_CONFIG = PROJECT_ROOT / "config" / "titan.example.yaml"


@app.callback()
def main() -> None:
    """TITAN — Automate, secure and operate infrastructure."""


@app.command()
def version() -> None:
    """Display TITAN version."""
    console.print("[bold cyan]TITAN[/bold cyan] version 0.1.0")


@app.command()
def init(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the configuration file to create.",
        ),
    ] = Path("config/titan.yaml"),
) -> None:
    """Initialize a local TITAN configuration."""

    if config_path.exists():
        console.print(f"[red]Configuration already exists:[/red] {config_path}")
        raise typer.Exit(code=1)

    if not EXAMPLE_CONFIG.is_file():
        console.print(f"[red]Example configuration not found:[/red] {EXAMPLE_CONFIG}")
        raise typer.Exit(code=1)

    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EXAMPLE_CONFIG, config_path)
    except OSError as exc:
        console.print(f"[red]Unable to initialize configuration:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Configuration created:[/green] {config_path}")
    console.print("Edit the file before deploying your infrastructure.")


@app.command()
def validate(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the configuration file to validate.",
        ),
    ] = Path("config/titan.yaml"),
) -> None:
    """Validate the TITAN configuration."""

    try:
        config = load_config(config_path)
    except FileNotFoundError:
        console.print(f"[red]Configuration file not found:[/red] {config_path}")
        raise typer.Exit(code=1) from None
    except (ValidationError, ValueError, yaml.YAMLError) as exc:
        console.print("[red]Configuration validation failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc
    except OSError as exc:
        console.print(f"[red]Unable to read configuration:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    console.print("[green]Configuration is valid.[/green]")
    console.print(f"Project: {config.project.name}")
    console.print(f"Environment: {config.project.environment}")
    console.print(f"VLANs configured: {len(config.network.vlans)}")


@proxmox_app.command("status")
def proxmox_status(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the TITAN configuration file.",
        ),
    ] = Path("config/titan.yaml"),
) -> None:
    """Check Proxmox API connectivity and display cluster information."""

    token_id = os.getenv("TITAN_PROXMOX_TOKEN_ID")
    token_secret = os.getenv("TITAN_PROXMOX_TOKEN_SECRET")

    if not token_id or not token_secret:
        console.print("[red]Proxmox API credentials are missing.[/red]")
        console.print("Set TITAN_PROXMOX_TOKEN_ID and TITAN_PROXMOX_TOKEN_SECRET.")
        raise typer.Exit(code=1)

    try:
        config = load_config(config_path)

        with ProxmoxClient(
            config=config.proxmox,
            token_id=token_id,
            token_secret=token_secret,
        ) as client:
            workflow = build_proxmox_preflight(
                client=client,
                node_name=config.proxmox.node,
            )
            report = workflow.run()

        if report.failed:
            failed_step = next(
                name
                for name, result in report.results.items()
		if result.status == StepStatus.FAILED
            )
            error = report.results[failed_step].error or "Unknown error"

            if failed_step == "validate_node":
                console.print(f"[red]{error.removeprefix('ValueError: ')}[/red]")
            else:
                console.print(f"[red]Proxmox connection failed:[/red] {error}")

            raise typer.Exit(code=1)

        version_info = report.results["connect"].output
        nodes = report.results["inspect_cluster"].output

    except FileNotFoundError:
        console.print(f"[red]Configuration file not found:[/red] {config_path}")
        raise typer.Exit(code=1) from None
    except (ValidationError, ValueError, yaml.YAMLError) as exc:
        console.print("[red]Configuration validation failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc
    except OSError as exc:
        console.print(f"[red]Unable to read configuration:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    console.print("[green]Proxmox API connection successful.[/green]")
    console.print(f"Endpoint: {config.proxmox.endpoint}")
    console.print(f"Version: {version_info.get('version', 'unknown')}")
    console.print(f"Configured node: {config.proxmox.node}")

    table = Table(title="Proxmox nodes")
    table.add_column("Node")
    table.add_column("Status")

    for node in nodes:
        table.add_row(
            str(node.get("node", "unknown")),
            str(node.get("status", "unknown")),
        )

    console.print(table)
