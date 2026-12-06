"""TITAN command-line interface."""

import os
import shutil
from pathlib import Path
from typing import Annotated, Any

import typer
import yaml
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from titan.core.config import load_config
from titan.modules.virtualization import (
    VMProvisioningSpec,
    build_vm_provisioning_workflow,
)
from titan.modules.virtualization.preflight import build_proxmox_preflight
from titan.orchestrator import StepStatus
from titan.providers.proxmox.client import ProxmoxClient, ProxmoxError
from titan.providers.proxmox.provisioner import ProxmoxProvisioner

app = typer.Typer(
    name="titan",
    help="Infrastructure Automation & Orchestration Platform",
    no_args_is_help=True,
)

vm_app = typer.Typer(
    name="vm",
    help="Provision and manage virtual machines.",
    no_args_is_help=True,
)

proxmox_app = typer.Typer(
    name="proxmox",
    help="Manage the Proxmox VE provider.",
    no_args_is_help=True,
)

app.add_typer(proxmox_app, name="proxmox")
app.add_typer(vm_app, name="vm")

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

@proxmox_app.command("inventory")
def proxmox_inventory(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the TITAN configuration file.",
        ),
    ] = Path("config/titan.yaml"),
) -> None:
    """Display the Proxmox cluster resource inventory."""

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
            resources = client.get_cluster_resources()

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
    except ProxmoxError as exc:
        console.print(f"[red]Proxmox inventory failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    categories = (
        ("node", "Nodes"),
        ("qemu", "Virtual machines"),
        ("lxc", "Containers"),
        ("storage", "Storages"),
    )

    known_types = {resource_type for resource_type, _ in categories}

    console.print("[green]Proxmox inventory retrieved successfully.[/green]")
    console.print(f"Endpoint: {config.proxmox.endpoint}")
    console.print(f"Total resources: {len(resources)}")

    for resource_type, title in categories:
        matching = [
            resource
            for resource in resources
            if resource.get("type") == resource_type
        ]

        table = Table(title=title)

        if resource_type == "node":
            table.add_column("Node")
            table.add_column("Status")

            for resource in matching:
                table.add_row(
                    str(resource.get("node", "unknown")),
                    str(resource.get("status", "unknown")),
                )

        elif resource_type in ("qemu", "lxc"):
            table.add_column("VMID")
            table.add_column("Name")
            table.add_column("Status")

            for resource in matching:
                table.add_row(
                    str(resource.get("vmid", "unknown")),
                    str(resource.get("name", "unnamed")),
                    str(resource.get("status", "unknown")),
                )

        else:
            table.add_column("Storage")
            table.add_column("Node")
            table.add_column("Status")

            for resource in matching:
                table.add_row(
                    str(resource.get("storage", "unknown")),
                    str(resource.get("node", "unknown")),
                    str(resource.get("status", "unknown")),
                )

        if matching:
            console.print(table)
        else:
            console.print(f"[dim]No {title.lower()} found.[/dim]")

    unknown_resources = [
        resource
        for resource in resources
        if resource.get("type") not in known_types
    ]

    if unknown_resources:
        table = Table(title="Other resources")
        table.add_column("Type")
        table.add_column("ID")
        table.add_column("Name")
        table.add_column("Node")
        table.add_column("Status")

        for resource in unknown_resources:
            table.add_row(
                str(resource.get("type", "unknown")),
                str(resource.get("vmid", resource.get("storage", "unknown"))),
                str(resource.get("name", "unnamed")),
                str(resource.get("node", "unknown")),
                str(resource.get("status", "unknown")),
            )

        console.print(table)



@vm_app.command("provision")
def vm_provision(
    spec_path: Annotated[
        Path,
        typer.Option(
            "--spec",
            help="Path to the YAML virtual machine specification.",
        ),
    ],
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the TITAN configuration file.",
        ),
    ] = Path("config/titan.yaml"),
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Execute without interactive confirmation.",
        ),
    ] = False,
) -> None:
    """Clone, configure, resize and verify a Proxmox virtual machine."""

    token_id = os.getenv("TITAN_PROXMOX_TOKEN_ID")
    token_secret = os.getenv("TITAN_PROXMOX_TOKEN_SECRET")

    if not token_id or not token_secret:
        console.print("[red]Proxmox API credentials are missing.[/red]")
        console.print("Set TITAN_PROXMOX_TOKEN_ID and TITAN_PROXMOX_TOKEN_SECRET.")
        raise typer.Exit(code=1)

    try:
        config = load_config(config_path)

        resolved_spec_path = spec_path.expanduser().resolve()
        if not resolved_spec_path.is_file():
            raise FileNotFoundError(
                f"VM specification file not found: {resolved_spec_path}"
            )

        with resolved_spec_path.open("r", encoding="utf-8") as spec_file:
            raw_spec: Any = yaml.safe_load(spec_file)

        if not isinstance(raw_spec, dict):
            raise ValueError("VM specification must contain a YAML mapping.")

        raw_spec.setdefault("storage", config.proxmox.storage)
        raw_spec.setdefault("bridge", config.proxmox.vlan_bridge)

        spec = VMProvisioningSpec.model_validate(raw_spec)

        vlan = next(
            (item for item in config.network.vlans if item.id == spec.vlan_id),
            None,
        )
        if vlan is None:
            raise ValueError(
                f"VLAN {spec.vlan_id} is not defined in the TITAN network configuration."
            )

        if spec.ip_mode == "static":
            if spec.ip_address is None or spec.ip_address.ip not in vlan.subnet:
                raise ValueError(
                    f"Static IP address must belong to VLAN {vlan.id} "
                    f"subnet ({vlan.subnet})."
                )

    except (OSError, ValueError, ValidationError, yaml.YAMLError) as exc:
        console.print("[red]VM provisioning configuration failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc

    console.print("\\n[bold]Virtual machine provisioning plan[/bold]")

    summary = Table(show_header=False, box=None)
    summary.add_column("Property", style="cyan")
    summary.add_column("Value")
    summary.add_row("VM name", spec.name)
    summary.add_row("VMID", str(spec.vmid))
    summary.add_row("Template VMID", str(spec.template_vmid))
    summary.add_row("CPU", f"{spec.cores} cores")
    summary.add_row("Memory", f"{spec.memory_mb} MB")
    summary.add_row("Disk target", f"{spec.disk_gb} GB")
    summary.add_row("Storage", spec.storage)
    summary.add_row("Bridge", spec.bridge)
    summary.add_row("VLAN", f"{vlan.id} — {vlan.name}")
    summary.add_row("IP mode", spec.ip_mode.upper())

    if spec.ip_address is not None:
        summary.add_row("IP address", str(spec.ip_address))
        summary.add_row("Gateway", str(spec.gateway))

    console.print(summary)
    console.print("[yellow]The VM will remain stopped after provisioning.[/yellow]")

    if not yes and not typer.confirm(
        "Start VM provisioning on the configured Proxmox node?",
        default=False,
    ):
        console.print("[yellow]Provisioning cancelled. No changes were made.[/yellow]")
        return

    try:
        with ProxmoxProvisioner(
            config=config.proxmox,
            token_id=token_id,
            token_secret=token_secret,
        ) as provisioner:
            workflow = build_vm_provisioning_workflow(
                provisioner=provisioner,
                spec=spec,
            )
            report = workflow.run()

    except Exception as exc:
        console.print("[red]VM provisioning could not be completed.[/red]")
        console.print(f"{type(exc).__name__}: {exc}")
        raise typer.Exit(code=1) from exc

    results_table = Table(title="Provisioning workflow")
    results_table.add_column("Step")
    results_table.add_column("Status")
    results_table.add_column("Details")

    for step_name, result in report.results.items():
        if result.status == StepStatus.SUCCEEDED:
            status_label = "[green]SUCCESS[/green]"
        elif result.status == StepStatus.FAILED:
            status_label = "[red]FAILED[/red]"
        elif result.status == StepStatus.SKIPPED:
            status_label = "[yellow]SKIPPED[/yellow]"
        else:
            status_label = str(result.status)

        results_table.add_row(
            step_name,
            status_label,
            result.error or "Completed",
        )

    console.print(results_table)

    if report.failed or not report.succeeded:
        console.print("[red]VM provisioning failed or did not complete.[/red]")
        raise typer.Exit(code=1)

    console.print(
        f"[green]VM {spec.name} (VMID {spec.vmid}) provisioned and verified.[/green]"
    )
    console.print("The VM is still stopped. Start it separately when ready.")


@vm_app.command("preflight")
def vm_preflight(
    spec_path: Annotated[
        Path,
        typer.Option("--spec", help="Path to the YAML virtual machine specification."),
    ],
    config_path: Annotated[
        Path,
        typer.Option("--config", "-c", help="Path of the TITAN configuration file."),
    ] = Path("config/titan.yaml"),
) -> None:
    """Validate VM provisioning prerequisites without making changes."""

    token_id = os.getenv("TITAN_PROXMOX_TOKEN_ID")
    token_secret = os.getenv("TITAN_PROXMOX_TOKEN_SECRET")

    if not token_id or not token_secret:
        console.print("[red]Proxmox API credentials are missing.[/red]")
        raise typer.Exit(code=1)

    try:
        config = load_config(config_path)
        resolved_spec_path = spec_path.expanduser().resolve()

        if not resolved_spec_path.is_file():
            raise FileNotFoundError(
                f"VM specification file not found: {resolved_spec_path}"
            )

        with resolved_spec_path.open("r", encoding="utf-8") as spec_file:
            raw_spec: Any = yaml.safe_load(spec_file)

        if not isinstance(raw_spec, dict):
            raise ValueError("VM specification must contain a YAML mapping.")

        raw_spec.setdefault("storage", config.proxmox.storage)
        raw_spec.setdefault("bridge", config.proxmox.vlan_bridge)

        spec = VMProvisioningSpec.model_validate(raw_spec)

        vlan = next(
            (item for item in config.network.vlans if item.id == spec.vlan_id),
            None,
        )

        if vlan is None:
            raise ValueError(
                f"VLAN {spec.vlan_id} is not defined in the TITAN network configuration."
            )

        if spec.ip_mode == "static":
            if spec.ip_address is None or spec.ip_address.ip not in vlan.subnet:
                raise ValueError(
                    f"Static IP address must belong to VLAN {vlan.id} "
                    f"subnet ({vlan.subnet})."
                )

    except (OSError, ValueError, ValidationError, yaml.YAMLError) as exc:
        console.print("[red]VM preflight configuration failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc

    try:
        with ProxmoxProvisioner(
            config=config.proxmox,
            token_id=token_id,
            token_secret=token_secret,
        ) as provisioner:
            result = provisioner.preflight(spec)

    except Exception as exc:
        console.print("[red]VM preflight failed.[/red]")
        console.print(f"{type(exc).__name__}: {exc}")
        raise typer.Exit(code=1) from exc

    console.print("\n[bold]Virtual machine preflight report[/bold]")

    table = Table(title="Provisioning prerequisites")
    table.add_column("Check", style="cyan")
    table.add_column("Status")
    table.add_column("Details")

    checks = [
        ("Proxmox node", f"Node {result.node} reachable"),
        ("Target VMID", f"VMID {result.target_vmid} is available"),
        (
            "Template",
            f"{result.template_name} (VMID {result.template_vmid}) is valid and stopped",
        ),
        ("Template disk", "Usable VM disk found"),
        ("Storage", f"{result.storage} is active and supports VM images"),
        ("Network bridge", f"{result.bridge} is active and VLAN-aware"),
        ("VLAN", f"VLAN {result.vlan_id} selected"),
        ("TITAN network", f"VLAN {vlan.id} — {vlan.name}"),
    ]

    for check_name, details in checks:
        table.add_row(check_name, "[green]SUCCESS[/green]", details)

    console.print(table)
    console.print(
        f"[green]Preflight successful: VM {spec.name} "
        f"(VMID {spec.vmid}) is ready for provisioning.[/green]"
    )
    console.print("[yellow]No changes were made to Proxmox.[/yellow]")
