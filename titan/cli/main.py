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
from titan.modules.network.firewall import OPNsenseFirewallRuleSpec
from titan.modules.network.planner import build_vlan_creation_plan
from titan.modules.network.provisioner import (
    VLANProvisioner,
    VLANProvisioningError,
)
from titan.modules.network.reconcile import reconcile_network
from titan.modules.virtualization import (
    VMProvisioningSpec,
    build_vm_provisioning_workflow,
)
from titan.modules.virtualization.preflight import build_proxmox_preflight
from titan.orchestrator import StepStatus
from titan.providers.opnsense.client import OPNsenseClient, OPNsenseError
from titan.providers.opnsense.firewall import OPNsenseFirewallProvider
from titan.providers.opnsense.network import OPNsenseNetworkProvider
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

opnsense_app = typer.Typer(
    name="opnsense",
    help="Manage the OPNsense firewall provider.",
    no_args_is_help=True,
)

opnsense_network_app = typer.Typer(
    name="network",
    help="Discover and inspect OPNsense network configuration.",
    no_args_is_help=True,
)

opnsense_firewall_app = typer.Typer(
    name="firewall",
    help="Discover and inspect OPNsense firewall rules.",
    no_args_is_help=True,
)

app.add_typer(proxmox_app, name="proxmox")
app.add_typer(vm_app, name="vm")
app.add_typer(opnsense_app, name="opnsense")
opnsense_app.add_typer(opnsense_network_app, name="network")
opnsense_app.add_typer(opnsense_firewall_app, name="firewall")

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

@opnsense_app.command("config")
def opnsense_config_status(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the TITAN configuration file.",
        ),
    ] = Path("config/titan.yaml"),
) -> None:
    """Display OPNsense configuration readiness without connecting."""

    api_key = os.getenv("TITAN_OPNSENSE_API_KEY")
    api_secret = os.getenv("TITAN_OPNSENSE_API_SECRET")

    try:
        config = load_config(config_path)

        if config.opnsense is None:
            console.print("[red]OPNsense configuration is missing.[/red]")
            raise typer.Exit(code=1)

        if not api_key or not api_secret:
            console.print("[red]OPNsense API credentials are missing.[/red]")
            console.print(
                "Set TITAN_OPNSENSE_API_KEY and TITAN_OPNSENSE_API_SECRET."
            )
            raise typer.Exit(code=1)

        console.print("[green]OPNsense configuration is ready.[/green]")
        console.print(f"Endpoint: {config.opnsense.endpoint}")
        console.print("API credentials: configured")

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


@opnsense_app.command("get")
def opnsense_get(
    path: Annotated[
        str,
        typer.Argument(
            help="Relative path of the OPNsense API endpoint.",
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
) -> None:
    """Execute a read-only GET request against the OPNsense API."""

    api_key = os.getenv("TITAN_OPNSENSE_API_KEY")
    api_secret = os.getenv("TITAN_OPNSENSE_API_SECRET")

    try:
        config = load_config(config_path)

        if config.opnsense is None:
            console.print("[red]OPNsense configuration is missing.[/red]")
            raise typer.Exit(code=1)

        if not api_key or not api_secret:
            console.print("[red]OPNsense API credentials are missing.[/red]")
            console.print(
                "Set TITAN_OPNSENSE_API_KEY and TITAN_OPNSENSE_API_SECRET."
            )
            raise typer.Exit(code=1)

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

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            response = client.get(path)

        console.print("[green]OPNsense API request successful.[/green]")
        console.print_json(data=response)

    except OPNsenseError as exc:
        console.print("[red]OPNsense API request failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc
    except ValueError as exc:
        console.print("[red]Invalid OPNsense request or credentials.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc

@opnsense_network_app.command("discover")
def opnsense_network_discover(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the TITAN configuration file.",
        ),
    ] = Path("config/titan.yaml"),
) -> None:
    """Discover OPNsense interfaces, assignments and VLANs (read-only)."""

    api_key = os.getenv("TITAN_OPNSENSE_API_KEY")
    api_secret = os.getenv("TITAN_OPNSENSE_API_SECRET")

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

    if config.opnsense is None:
        console.print("[red]OPNsense configuration is missing.[/red]")
        raise typer.Exit(code=1)

    if not api_key or not api_secret:
        console.print("[red]OPNsense API credentials are missing.[/red]")
        console.print(
            "Set TITAN_OPNSENSE_API_KEY and TITAN_OPNSENSE_API_SECRET."
        )
        raise typer.Exit(code=1)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            provider = OPNsenseNetworkProvider(client)
            inventory = provider.discover()

        console.print("[green]OPNsense network discovery successful.[/green]")
        console.print("[yellow]Read-only operation: no changes were made.[/yellow]")

        console.print_json(
            data={
                "interfaces_export": inventory.interfaces_export,
                "interfaces_info": inventory.interfaces_info,
                "assignments": inventory.assignments,
                "vlans": inventory.vlans,
            }
        )

    except OPNsenseError as exc:
        console.print("[red]OPNsense network discovery failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc
    except ValueError as exc:
        console.print("[red]Invalid OPNsense configuration or request.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc

@opnsense_network_app.command("plan")
def opnsense_network_plan(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the TITAN configuration file.",
        ),
    ] = Path("config/titan.yaml"),
) -> None:
    """Compare the desired TITAN network with live OPNsense state (read-only)."""

    api_key = os.getenv("TITAN_OPNSENSE_API_KEY")
    api_secret = os.getenv("TITAN_OPNSENSE_API_SECRET")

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

    if config.opnsense is None:
        console.print("[red]OPNsense configuration is missing.[/red]")
        raise typer.Exit(code=1)

    if not api_key or not api_secret:
        console.print("[red]OPNsense API credentials are missing.[/red]")
        console.print(
            "Set TITAN_OPNSENSE_API_KEY and TITAN_OPNSENSE_API_SECRET."
        )
        raise typer.Exit(code=1)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            provider = OPNsenseNetworkProvider(client)
            inventory = provider.discover()

        report = reconcile_network(config.network, inventory)

        console.print()
        console.print("[bold cyan]TITAN — OPNsense Network Plan[/bold cyan]")
        console.print("[yellow]Read-only operation: no changes were made.[/yellow]")
        console.print()

        table = Table(title="Network reconciliation")
        table.add_column("Status")
        table.add_column("Subject")
        table.add_column("Details")

        status_styles = {
            "MATCH": "green",
            "MISSING": "red",
            "MISMATCH": "red",
            "WARNING": "yellow",
        }

        for finding in report.findings:
            style = status_styles[finding.status]
            table.add_row(
                f"[{style}]{finding.status}[/{style}]",
                finding.subject,
                finding.message,
            )

        console.print(table)

        console.print()
        console.print("[bold]Summary[/bold]")
        console.print(f"Matching: {report.count('MATCH')}")
        console.print(f"Missing: {report.count('MISSING')}")
        console.print(f"Mismatches: {report.count('MISMATCH')}")
        console.print(f"Warnings: {report.count('WARNING')}")

        if report.has_blocking_drift:
            console.print(
                "[yellow]Network drift detected. "
                "Review the findings before applying changes.[/yellow]"
            )
        else:
            console.print("[green]No blocking network drift detected.[/green]")

    except OPNsenseError as exc:
        console.print("[red]OPNsense network planning failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc
    except ValueError as exc:
        console.print("[red]Unable to reconcile OPNsense network state.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc


@opnsense_network_app.command("plan-vlans")
def opnsense_network_plan_vlans(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the TITAN configuration file.",
        ),
    ] = Path("config/titan.yaml"),
) -> None:
    """Plan missing OPNsense VLANs without applying changes."""

    api_key = os.getenv("TITAN_OPNSENSE_API_KEY")
    api_secret = os.getenv("TITAN_OPNSENSE_API_SECRET")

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

    if config.opnsense is None:
        console.print("[red]OPNsense configuration is missing.[/red]")
        raise typer.Exit(code=1)

    if not api_key or not api_secret:
        console.print("[red]OPNsense API credentials are missing.[/red]")
        console.print(
            "Set TITAN_OPNSENSE_API_KEY and TITAN_OPNSENSE_API_SECRET."
        )
        raise typer.Exit(code=1)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            provider = OPNsenseNetworkProvider(client)
            inventory = provider.discover()

        plan = build_vlan_creation_plan(config.network, inventory)

        console.print()
        console.print("[bold cyan]TITAN — OPNsense VLAN Creation Plan[/bold cyan]")
        console.print("[yellow]Read-only operation: no changes were made.[/yellow]")
        console.print()

        if plan.is_empty:
            console.print("[green]All target VLANs already exist.[/green]")
            return

        table = Table(title="VLANs to create")
        table.add_column("Tag", justify="right")
        table.add_column("Parent interface")
        table.add_column("PCP", justify="right")
        table.add_column("Protocol")
        table.add_column("Description")
        table.add_column("Device")

        for vlan in plan.creations:
            table.add_row(
                str(vlan.tag),
                vlan.parent_interface,
                str(vlan.pcp),
                vlan.proto,
                vlan.description,
                vlan.device,
            )

        console.print(table)
        console.print()
        console.print(f"[bold]VLANs to create: {len(plan.creations)}[/bold]")
        console.print(
            "[yellow]Planning only. No VLANs have been created or applied.[/yellow]"
        )

    except OPNsenseError as exc:
        console.print("[red]OPNsense VLAN planning failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc
    except ValueError as exc:
        console.print("[red]Unable to build OPNsense VLAN creation plan.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc


@opnsense_network_app.command("create-vlans")
def opnsense_network_create_vlans(
    config_path: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="Path of the TITAN configuration file.",
        ),
    ] = Path("config/titan.yaml"),
    apply: Annotated[
        bool,
        typer.Option(
            "--apply",
            help="Create missing VLANs after explicit confirmation.",
        ),
    ] = False,
) -> None:
    """Plan or create missing OPNsense VLANs."""
    api_key = os.getenv("TITAN_OPNSENSE_API_KEY")
    api_secret = os.getenv("TITAN_OPNSENSE_API_SECRET")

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

    if config.opnsense is None:
        console.print("[red]OPNsense configuration is missing.[/red]")
        raise typer.Exit(code=1)

    if not api_key or not api_secret:
        console.print("[red]OPNsense API credentials are missing.[/red]")
        console.print(
            "Set TITAN_OPNSENSE_API_KEY and TITAN_OPNSENSE_API_SECRET."
        )
        raise typer.Exit(code=1)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            provider = OPNsenseNetworkProvider(client)
            inventory = provider.discover()
            plan = build_vlan_creation_plan(config.network, inventory)

            console.print()
            console.print("[bold cyan]TITAN — OPNsense VLAN Provisioning[/bold cyan]")
            console.print()

            if plan.is_empty:
                console.print("[green]All target VLANs already exist.[/green]")
                return

            table = Table(title="VLANs to create")
            table.add_column("Tag", justify="right")
            table.add_column("Parent interface")
            table.add_column("PCP", justify="right")
            table.add_column("Protocol")
            table.add_column("Description")
            table.add_column("Device")

            for vlan in plan.creations:
                table.add_row(
                    str(vlan.tag),
                    vlan.parent_interface,
                    str(vlan.pcp),
                    vlan.proto,
                    vlan.description,
                    vlan.device,
                )

            console.print(table)
            console.print()
            console.print(f"[bold]VLANs to create: {len(plan.creations)}[/bold]")

            if not apply:
                console.print(
                    "[yellow]Dry-run mode: no changes were made.[/yellow]"
                )
                console.print(
                    "Use --apply to request VLAN creation."
                )
                return

            console.print(
                "[bold yellow]WARNING: This operation modifies "
                "OPNsense configuration.[/bold yellow]"
            )

            confirmed = typer.confirm(
                f"Create {len(plan.creations)} VLAN(s) on OPNsense?",
                default=False,
            )

            if not confirmed:
                console.print("[yellow]Operation cancelled. No changes were made.[/yellow]")
                return

            provisioner = VLANProvisioner(client, provider)
            result = provisioner.provision(config.network, plan)

            console.print()
            console.print("[bold green]VLAN provisioning completed.[/bold green]")
            console.print(f"Created: {list(result.created)}")
            console.print(f"Already present: {list(result.already_present)}")

    except (OPNsenseError, VLANProvisioningError, ValueError) as exc:
        console.print("[red]OPNsense VLAN provisioning failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc

@opnsense_firewall_app.command("discover")
def opnsense_firewall_discover(
    config_path: Annotated[
        Path,
        typer.Option("--config", "-c", help="Path to the TITAN configuration file."),
    ] = Path("config/titan.yaml"),
) -> None:
    """Discover OPNsense firewall rules without modifying configuration."""

    api_key = os.getenv("TITAN_OPNSENSE_API_KEY")
    api_secret = os.getenv("TITAN_OPNSENSE_API_SECRET")

    try:
        config = load_config(config_path)
    except FileNotFoundError:
        console.print(f"[red]Configuration file not found: {config_path}[/red]")
        raise typer.Exit(code=1) from None
    except (ValidationError, ValueError, yaml.YAMLError) as exc:
        console.print(f"[red]Configuration validation failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    except OSError as exc:
        console.print(f"[red]Unable to read configuration: {exc}[/red]")
        raise typer.Exit(code=1) from exc

    if config.opnsense is None:
        console.print("[red]OPNsense configuration is missing.[/red]")
        raise typer.Exit(code=1)

    if not api_key or not api_secret:
        console.print("[red]OPNsense API credentials are missing.[/red]")
        raise typer.Exit(code=1)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            provider = OPNsenseFirewallProvider(client)
            inventory = provider.discover()

    except OPNsenseError as exc:
        console.print(f"[red]OPNsense firewall discovery failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    except ValueError as exc:
        console.print(f"[red]Invalid firewall response: {exc}[/red]")
        raise typer.Exit(code=1) from exc

    automatic_count = sum(rule.is_automatic is True for rule in inventory.rules)
    non_automatic_count = sum(rule.is_automatic is False for rule in inventory.rules)
    unclassified_count = sum(rule.is_automatic is None for rule in inventory.rules)

    console.print("\n[bold]OPNsense Firewall Discovery[/bold]")
    console.print("[green]Firewall discovery successful.[/green]")
    console.print("[yellow]Read-only operation: no changes were made.[/yellow]")

    summary = Table(title="Firewall Inventory")
    summary.add_column("Metric")
    summary.add_column("Value", justify="right")

    summary.add_row("Total API rules", str(inventory.total))
    summary.add_row("API rowCount", str(inventory.row_count))
    summary.add_row("Actually returned", str(len(inventory.rules)))
    summary.add_row("Current page", str(inventory.current))
    summary.add_row("Automatic rules", str(automatic_count))
    summary.add_row("Explicitly non-automatic", str(non_automatic_count))
    summary.add_row("Unclassified rules", str(unclassified_count))

    console.print(summary)

    if inventory.is_complete:
        console.print(
            "[green]The API response reports all rules in the inventory.[/green]"
        )
    else:
        console.print(
            "[yellow]WARNING: The returned rules may be incomplete. "
            "No pagination is currently implemented.[/yellow]"
        )

    console.print("\n[bold]Firewall Rules[/bold]")

    for index, rule in enumerate(inventory.rules, start=1):
        if rule.enabled == "1":
            status = "ENABLED"
        elif rule.enabled == "0":
            status = "DISABLED"
        else:
            status = "UNKNOWN"

        if rule.is_automatic is True:
            classification = "Automatic"
        elif rule.is_automatic is False:
            classification = "Non-automatic"
        else:
            classification = "Unclassified"

        protocol_parts = [
            value
            for value in (rule.ipprotocol, rule.protocol)
            if value
        ]
        protocol = "/".join(protocol_parts) or "—"

        destination = rule.destination_net or "—"
        if rule.destination_port:
            destination = f"{destination}:{rule.destination_port}"

        description = rule.description or "—"

        console.print(
            f"[{index}] {description}",
            markup=False,
            soft_wrap=True,
        )
        console.print(
            (
                f"    UUID: {rule.uuid} | Order: {rule.sort_order or '—'}"
                f" | Status: {status} | Action: {rule.action or '—'}"
            ),
            markup=False,
            soft_wrap=True,
        )
        console.print(
            (
                f"    Interface: {rule.interface or '—'}"
                f" | Protocol: {protocol}"
                f" | Source: {rule.source_net or '—'}"
                f" | Destination: {destination}"
                f" | Type: {classification}"
            ),
            markup=False,
            soft_wrap=True,
        )


def _load_firewall_runtime(config_path: Path) -> tuple[Any, str, str]:
    """Load and validate OPNsense configuration and API credentials."""
    try:
        config = load_config(config_path)
    except FileNotFoundError:
        console.print(f"[red]Configuration file not found: {config_path}[/red]")
        raise typer.Exit(code=1) from None
    except (ValidationError, ValueError, yaml.YAMLError) as exc:
        console.print("[red]Configuration validation failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc
    except OSError as exc:
        console.print(f"[red]Unable to read configuration: {exc}[/red]")
        raise typer.Exit(code=1) from exc

    if config.opnsense is None:
        console.print("[red]OPNsense configuration is missing.[/red]")
        raise typer.Exit(code=1)

    api_key = os.getenv("TITAN_OPNSENSE_API_KEY")
    api_secret = os.getenv("TITAN_OPNSENSE_API_SECRET")

    if not api_key or not api_secret:
        console.print("[red]OPNsense API credentials are missing.[/red]")
        console.print(
            "Set TITAN_OPNSENSE_API_KEY and TITAN_OPNSENSE_API_SECRET."
        )
        raise typer.Exit(code=1)

    return config, api_key, api_secret


def _load_firewall_spec(spec_path: Path) -> OPNsenseFirewallRuleSpec:
    """Load and validate a firewall rule specification from YAML."""
    try:
        raw_spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
        if not isinstance(raw_spec, dict):
            raise ValueError("Firewall rule specification must be a YAML mapping.")

        return OPNsenseFirewallRuleSpec.model_validate(raw_spec)
    except FileNotFoundError:
        console.print(f"[red]Specification file not found: {spec_path}[/red]")
        raise typer.Exit(code=1) from None
    except (OSError, yaml.YAMLError, ValidationError, ValueError) as exc:
        console.print("[red]Firewall rule specification is invalid.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc


@opnsense_firewall_app.command("create")
def opnsense_firewall_create(
    spec_path: Annotated[
        Path,
        typer.Option("--spec", "-s", help="Firewall rule YAML specification."),
    ],
    config_path: Annotated[
        Path,
        typer.Option("--config", "-c", help="TITAN configuration file."),
    ] = Path("config/titan.yaml"),
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Create the rule after confirmation."),
    ] = False,
) -> None:
    """Plan or create a TITAN-managed firewall rule."""
    spec = _load_firewall_spec(spec_path)

    console.print("[bold cyan]TITAN — Firewall Rule Creation[/bold cyan]")
    console.print(f"Description: {spec.description}")
    console.print(f"Interface: {spec.interface}")
    console.print(f"Action: {spec.action}")
    console.print(f"Protocol: {spec.ipprotocol}/{spec.protocol}")
    console.print(f"Source: {spec.source_net}:{spec.source_port or 'any'}")
    console.print(
        f"Destination: {spec.destination_net}:{spec.destination_port or 'any'}"
    )

    if not apply:
        console.print("[yellow]Dry-run mode: no changes were made.[/yellow]")
        console.print("Use --apply to request rule creation.")
        return

    if not typer.confirm("Create this firewall rule?", default=False):
        console.print("[yellow]Operation cancelled. No changes were made.[/yellow]")
        return

    config, api_key, api_secret = _load_firewall_runtime(config_path)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            uuid = OPNsenseFirewallProvider(client).create_rule(spec)

        console.print("[bold green]Firewall rule created and verified.[/bold green]")
        console.print(f"UUID: {uuid}")
    except (OPNsenseError, ValueError) as exc:
        console.print("[red]Firewall rule creation failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc


@opnsense_firewall_app.command("update")
def opnsense_firewall_update(
    uuid: str,
    spec_path: Annotated[
        Path,
        typer.Option("--spec", "-s", help="Updated firewall rule YAML specification."),
    ],
    config_path: Annotated[
        Path,
        typer.Option("--config", "-c", help="TITAN configuration file."),
    ] = Path("config/titan.yaml"),
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Update the rule after confirmation."),
    ] = False,
) -> None:
    """Plan or update a TITAN-managed firewall rule."""
    spec = _load_firewall_spec(spec_path)

    console.print("[bold cyan]TITAN — Firewall Rule Update[/bold cyan]")
    console.print(f"UUID: {uuid}")
    console.print(f"New description: {spec.description}")

    if not apply:
        console.print("[yellow]Dry-run mode: no changes were made.[/yellow]")
        console.print("Use --apply to request rule update.")
        return

    if not typer.confirm(f"Update firewall rule {uuid}?", default=False):
        console.print("[yellow]Operation cancelled. No changes were made.[/yellow]")
        return

    config, api_key, api_secret = _load_firewall_runtime(config_path)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            OPNsenseFirewallProvider(client).update_rule(uuid, spec)

        console.print("[bold green]Firewall rule updated and verified.[/bold green]")
    except (OPNsenseError, ValueError) as exc:
        console.print("[red]Firewall rule update failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc


@opnsense_firewall_app.command("delete")
def opnsense_firewall_delete(
    uuid: str,
    config_path: Annotated[
        Path,
        typer.Option("--config", "-c", help="TITAN configuration file."),
    ] = Path("config/titan.yaml"),
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Delete the rule after confirmation."),
    ] = False,
) -> None:
    """Plan or delete a TITAN-managed firewall rule."""
    console.print("[bold cyan]TITAN — Firewall Rule Deletion[/bold cyan]")
    console.print(f"Target UUID: {uuid}")

    if not apply:
        console.print("[yellow]Dry-run mode: no changes were made.[/yellow]")
        console.print("Use --apply to request rule deletion.")
        return

    if not typer.confirm(
        f"Delete firewall rule {uuid}? This cannot be undone.",
        default=False,
    ):
        console.print("[yellow]Operation cancelled. No changes were made.[/yellow]")
        return

    config, api_key, api_secret = _load_firewall_runtime(config_path)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            OPNsenseFirewallProvider(client).delete_rule(uuid)

        console.print("[bold green]Firewall rule deleted.[/bold green]")
    except (OPNsenseError, ValueError) as exc:
        console.print("[red]Firewall rule deletion failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc


@opnsense_firewall_app.command("apply")
def opnsense_firewall_apply(
    config_path: Annotated[
        Path,
        typer.Option("--config", "-c", help="TITAN configuration file."),
    ] = Path("config/titan.yaml"),
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Apply pending firewall changes after confirmation."),
    ] = False,
) -> None:
    """Apply pending firewall changes on OPNsense."""
    console.print("[bold cyan]TITAN — Apply Firewall Configuration[/bold cyan]")

    if not apply:
        console.print("[yellow]Dry-run mode: no changes were made.[/yellow]")
        console.print("Use --apply to request firewall configuration reload.")
        return

    console.print(
        "[bold yellow]WARNING: Applying changes reloads the OPNsense firewall.[/bold yellow]"
    )

    if not typer.confirm("Apply pending firewall changes?", default=False):
        console.print("[yellow]Operation cancelled. No changes were made.[/yellow]")
        return

    config, api_key, api_secret = _load_firewall_runtime(config_path)

    try:
        with OPNsenseClient(
            config=config.opnsense,
            api_key=api_key,
            api_secret=api_secret,
        ) as client:
            OPNsenseFirewallProvider(client).apply()

        console.print("[bold green]Firewall changes applied successfully.[/bold green]")
    except (OPNsenseError, ValueError) as exc:
        console.print("[red]Firewall apply failed.[/red]")
        console.print(str(exc))
        raise typer.Exit(code=1) from exc
