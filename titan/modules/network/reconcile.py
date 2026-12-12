
"""Read-only reconciliation between the desired and actual network state."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from typing import Any, Literal

from titan.core.config import NetworkConfig
from titan.modules.network.planner import resolve_vlan_parent_interface
from titan.providers.opnsense.network import OPNsenseNetworkInventory

DriftStatus = Literal["MATCH", "MISSING", "MISMATCH", "WARNING"]


@dataclass(frozen=True)
class NetworkDrift:
    """One finding produced by network reconciliation."""

    status: DriftStatus
    subject: str
    message: str


@dataclass(frozen=True)
class NetworkDriftReport:
    """Read-only comparison report."""

    findings: tuple[NetworkDrift, ...]

    @property
    def has_blocking_drift(self) -> bool:
        """Return whether a required network element is missing or mismatched."""
        return any(
            finding.status in ("MISSING", "MISMATCH")
            for finding in self.findings
        )

    def count(self, status: DriftStatus) -> int:
        """Count findings by status."""
        return sum(finding.status == status for finding in self.findings)


def _interface_rows(payload: Any) -> list[dict[str, Any]]:
    """Extract and validate interface rows from the OPNsense runtime response."""
    if isinstance(payload, dict):
        rows = payload.get("rows")
    else:
        rows = payload

    if not isinstance(rows, list):
        raise ValueError("Unexpected OPNsense interfaces_info response.")

    if any(not isinstance(row, dict) for row in rows):
        raise ValueError(
            "Invalid OPNsense interfaces_info response: "
            "every interface row must be an object."
        )

    return rows


def _interface_network(row: dict[str, Any]) -> ipaddress.IPv4Network | None:
    """Return an interface's configured IPv4 network, if available."""
    addr4 = row.get("addr4")

    if isinstance(addr4, str) and addr4:
        try:
            interface = ipaddress.ip_interface(addr4)
        except ValueError:
            interface = None

        if isinstance(interface, ipaddress.IPv4Interface):
            return interface.network

    for address in row.get("ipv4", []):
        if not isinstance(address, dict):
            continue

        ipaddr = address.get("ipaddr")
        if not isinstance(ipaddr, str) or not ipaddr:
            continue

        try:
            if "/" in ipaddr:
                interface = ipaddress.ip_interface(ipaddr)
            else:
                prefix = address.get("subnetbits")
                if prefix is None:
                    continue
                interface = ipaddress.ip_interface(f"{ipaddr}/{prefix}")
        except ValueError:
            continue

        if isinstance(interface, ipaddress.IPv4Interface):
            return interface.network

    return None


def _interface_address(row: dict[str, Any]) -> ipaddress.IPv4Address | None:
    """Return an interface's configured IPv4 address, if available."""
    addr4 = row.get("addr4")

    if isinstance(addr4, str) and addr4:
        try:
            interface = ipaddress.ip_interface(addr4)
        except ValueError:
            interface = None

        if isinstance(interface, ipaddress.IPv4Interface):
            return interface.ip

    for address in row.get("ipv4", []):
        if not isinstance(address, dict):
            continue

        ipaddr = address.get("ipaddr")
        if not isinstance(ipaddr, str) or not ipaddr:
            continue

        try:
            parsed = ipaddress.ip_interface(
                ipaddr if "/" in ipaddr else f"{ipaddr}/{address['subnetbits']}"
            )
        except (ValueError, KeyError):
            continue

        if isinstance(parsed, ipaddress.IPv4Interface):
            return parsed.ip

    return None



def reconcile_network(
    config: NetworkConfig,
    inventory: OPNsenseNetworkInventory,
    parent_interface: str | None = None,
) -> NetworkDriftReport:
    """Compare configured TITAN VLANs with the live OPNsense interface state."""
    rows = _interface_rows(inventory.interfaces_info)
    resolved_parent = resolve_vlan_parent_interface(
        config,
        inventory,
        parent_interface,
    )
    findings: list[NetworkDrift] = []

    vlan_interfaces: dict[int, dict[str, Any]] = {}
    duplicate_vlan_tags: set[int] = set()

    for row in rows:
        if "vlan" not in row or row["vlan"] is None:
            continue

        vlan = row["vlan"]
        if not isinstance(vlan, dict):
            raise ValueError(
                "Invalid OPNsense VLAN interface: the vlan field must be an object."
            )

        raw_tag = vlan.get("tag")
        if isinstance(raw_tag, bool) or not isinstance(raw_tag, (str, int)):
            raise ValueError(f"Invalid VLAN tag in OPNsense runtime interface: {raw_tag!r}")

        try:
            tag = int(raw_tag)
        except ValueError as exc:
            raise ValueError(
                f"Invalid VLAN tag in OPNsense runtime interface: {raw_tag!r}"
            ) from exc

        if not 1 <= tag <= 4094:
            raise ValueError(f"Invalid VLAN tag in OPNsense runtime interface: {tag}")

        parent = vlan.get("parent")
        if not isinstance(parent, str) or not parent.strip():
            raise ValueError(f"Invalid VLAN parent interface for tag {tag}")

        device = row.get("device")
        if not isinstance(device, str) or not device.strip():
            raise ValueError(f"Invalid VLAN device name for tag {tag}")

        if tag in vlan_interfaces:
            duplicate_vlan_tags.add(tag)
            continue

        vlan_interfaces[tag] = row

    for desired in config.vlans:
        subnet = ipaddress.ip_network(str(desired.subnet), strict=True)

        if desired.id in duplicate_vlan_tags:
            findings.append(
                NetworkDrift(
                    status="MISMATCH",
                    subject=f"VLAN {desired.id} interface ambiguity",
                    message=(
                        f"Multiple OPNsense interfaces report VLAN tag {desired.id}; "
                        "the actual interface configuration is ambiguous."
                    ),
                )
            )
            continue

        actual = vlan_interfaces.get(desired.id)

        if actual is None:
            findings.append(
                NetworkDrift(
                    status="MISSING",
                    subject=f"VLAN {desired.id} ({desired.name})",
                    message=f"VLAN tag {desired.id} is not present on OPNsense.",
                )
            )
            continue

        vlan_finding_start = len(findings)
        vlan = actual.get("vlan") or {}
        device = actual.get("device", "unknown")
        actual_parent = vlan.get("parent")
        actual_network = _interface_network(actual)
        actual_address = _interface_address(actual)

        if actual_parent != resolved_parent:
            findings.append(
                NetworkDrift(
                    status="MISMATCH",
                    subject=f"VLAN {desired.id} parent",
                    message=(
                        f"{device} uses parent {actual_parent!r}; "
                        f"expected {resolved_parent!r}."
                    ),
                )
            )

        if actual_network != subnet:
            findings.append(
                NetworkDrift(
                    status="MISMATCH",
                    subject=f"VLAN {desired.id} subnet",
                    message=(
                        f"{device} uses {actual_network or 'no IPv4 subnet'}; "
                        f"expected {subnet}."
                    ),
                )
            )

        expected_gateway = ipaddress.ip_address(int(subnet.network_address) + 1)
        if actual_address != expected_gateway:
            findings.append(
                NetworkDrift(
                    status="MISMATCH",
                    subject=f"VLAN {desired.id} gateway",
                    message=(
                        f"{device} uses {actual_address or 'no IPv4 address'}; "
                        f"expected {expected_gateway}."
                    ),
                )
            )

        if actual.get("enabled") is not True or actual.get("status") != "up":
            findings.append(
                NetworkDrift(
                    status="WARNING",
                    subject=f"VLAN {desired.id} interface state",
                    message=(
                        f"{device} is not fully operational "
                        f"(enabled={actual.get('enabled')!r}, "
                        f"status={actual.get('status')!r})."
                    ),
                )
            )

        description = actual.get("description")
        if isinstance(description, str) and description:
            normalized_description = description.casefold()
            prefix = f"vlan{desired.id}_"

            if normalized_description.startswith(prefix):
                normalized_description = normalized_description[len(prefix):]

            if normalized_description != desired.name.casefold():
                findings.append(
                    NetworkDrift(
                        status="WARNING",
                        subject=f"VLAN {desired.id} description",
                        message=(
                            f"OPNsense description is {description!r}; "
                            f"TITAN name is {desired.name!r}."
                        ),
                    )
                )

        vlan_findings = findings[vlan_finding_start:]

        if not any(
            finding.status == "MISMATCH"
            for finding in vlan_findings
        ):
            findings.append(
                NetworkDrift(
                    status="MATCH",
                    subject=f"VLAN {desired.id} ({desired.name})",
                    message=f"Tag, parent, subnet and gateway match on {device}.",
                )
            )


    # Reconcile LAN and WireGuard against their declared target networks.
    routed_interfaces: dict[str, dict[str, Any]] = {}

    for row in rows:
        identifier = row.get("identifier")
        device = row.get("device", "unknown")
        groups = row.get("groups", [])

        if identifier == "lan":
            routed_interfaces["LAN"] = row
        elif device == "wg0" or (
            isinstance(groups, list) and "wireguard" in groups
        ):
            routed_interfaces["WireGuard"] = row

    desired_routed_networks = {
        "LAN": config.lan_subnet,
        "WireGuard": config.wireguard_subnet,
    }

    actual_routed_networks: dict[str, tuple[str, ipaddress.IPv4Network]] = {}

    for role, desired_network in desired_routed_networks.items():
        interface_row = routed_interfaces.get(role)

        if interface_row is None:
            findings.append(
                NetworkDrift(
                    status="WARNING",
                    subject=f"{role} interface missing",
                    message=f"No OPNsense interface was found for {role}.",
                )
            )
            continue

        device = str(interface_row.get("device", "unknown"))
        actual_network = _interface_network(interface_row)

        if actual_network is None:
            findings.append(
                NetworkDrift(
                    status="WARNING",
                    subject=f"{role} subnet unavailable",
                    message=f"{role} interface {device} has no usable IPv4 subnet.",
                )
            )
            continue

        actual_routed_networks[role] = (device, actual_network)

        if actual_network != desired_network:
            findings.append(
                NetworkDrift(
                    status="WARNING",
                    subject=f"{role} subnet drift",
                    message=(
                        f"{role} interface {device} currently uses {actual_network}; "
                        f"TITAN target is {desired_network}. "
                        "A network migration is required."
                    ),
                )
            )

        for desired_vlan in config.vlans:
            desired_vlan_network = ipaddress.ip_network(
                str(desired_vlan.subnet),
                strict=True,
            )

            if (
                actual_network.version == desired_vlan_network.version
                and actual_network.overlaps(desired_vlan_network)
            ):
                findings.append(
                    NetworkDrift(
                        status="WARNING",
                        subject=f"{role} network conflict",
                        message=(
                            f"{role} interface {device} uses {actual_network}, "
                            f"which overlaps TITAN VLAN {desired_vlan.id} "
                            f"({desired_vlan_network})."
                        ),
                    )
                )

    # Detect overlaps between currently active LAN and WireGuard networks.
    if "LAN" in actual_routed_networks and "WireGuard" in actual_routed_networks:
        lan_device, lan_network = actual_routed_networks["LAN"]
        wg_device, wg_network = actual_routed_networks["WireGuard"]

        if (
            lan_network.version == wg_network.version
            and lan_network.overlaps(wg_network)
        ):
            findings.append(
                NetworkDrift(
                    status="WARNING",
                    subject="LAN/WireGuard network conflict",
                    message=(
                        f"LAN interface {lan_device} uses {lan_network}, "
                        f"which overlaps WireGuard interface {wg_device} "
                        f"({wg_network})."
                    ),
                )
            )


    return NetworkDriftReport(findings=tuple(findings))


__all__ = [
    "NetworkDrift",
    "NetworkDriftReport",
    "reconcile_network",
]
