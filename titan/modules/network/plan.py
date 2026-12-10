
"""Network planning from the declarative TITAN configuration."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from titan.core.config import NetworkConfig


@dataclass(frozen=True)
class VLANPlan:
    """Planned configuration for a single VLAN."""

    vlan_id: int
    name: str
    purpose: str
    subnet: ipaddress.IPv4Network | ipaddress.IPv6Network
    gateway: ipaddress.IPv4Address | ipaddress.IPv6Address
    network_address: ipaddress.IPv4Address | ipaddress.IPv6Address
    broadcast_address: ipaddress.IPv4Address | ipaddress.IPv6Address | None


@dataclass(frozen=True)
class NetworkPlan:
    """Complete network deployment plan."""

    default_deny: bool
    vlans: tuple[VLANPlan, ...]


def build_network_plan(config: NetworkConfig) -> NetworkPlan:
    """Build a network plan from the validated TITAN configuration."""
    vlan_plans: list[VLANPlan] = []

    for vlan in config.vlans:
        subnet = ipaddress.ip_network(str(vlan.subnet), strict=True)

        if subnet.num_addresses < 4:
            raise ValueError(
                f"VLAN {vlan.id} subnet {subnet} is too small "
                "for the proposed gateway convention."
            )

        gateway = subnet.network_address + 1

        vlan_plans.append(
            VLANPlan(
                vlan_id=vlan.id,
                name=vlan.name,
                purpose=vlan.purpose,
                subnet=subnet,
                gateway=gateway,
                network_address=subnet.network_address,
                broadcast_address=(
                    subnet.broadcast_address
                    if isinstance(subnet, ipaddress.IPv4Network)
                    else None
                ),
            )
        )

    return NetworkPlan(
        default_deny=config.default_deny,
        vlans=tuple(vlan_plans),
    )
