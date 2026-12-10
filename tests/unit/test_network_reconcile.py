
"""Tests for read-only network reconciliation."""

from __future__ import annotations

import pytest

from titan.core.config import NetworkConfig
from titan.modules.network.reconcile import reconcile_network
from titan.providers.opnsense.network import OPNsenseNetworkInventory


def make_config() -> NetworkConfig:
    """Build the nine VLANs declared by TITAN."""
    return NetworkConfig.model_validate(
        {
            "default_deny": True,
            "lan_subnet": "10.20.1.0/24",
            "wireguard_subnet": "10.20.100.0/24",
            "vlans": [
                {
                    "id": vlan_id,
                    "name": name,
                    "subnet": f"10.20.{vlan_id}.0/24",
                    "purpose": f"Test VLAN {vlan_id}",
                }
                for vlan_id, name in [
                    (10, "MANAGEMENT"),
                    (20, "DEVELOPMENT"),
                    (30, "BUSINESS"),
                    (40, "SERVERS"),
                    (50, "DMZ"),
                    (60, "MONITORING"),
                    (70, "BACKUP"),
                    (80, "GUEST"),
                    (99, "VPN"),
                ]
            ],
        }
    )


def make_interface(
    device: str,
    tag: int,
    address: str,
    description: str,
    *,
    parent: str = "vtnet1",
    status: str = "up",
    enabled: bool = True,
) -> dict[str, object]:
    """Build a representative OPNsense VLAN interface."""
    return {
        "device": device,
        "identifier": f"opt{tag // 10}",
        "description": description,
        "enabled": enabled,
        "status": status,
        "addr4": f"{address}/24",
        "vlan_tag": str(tag),
        "vlan": {
            "tag": str(tag),
            "proto": "802.1q",
            "pcp": "0",
            "parent": parent,
        },
    }


def make_inventory(
    extra_rows: list[dict[str, object]] | None = None,
) -> OPNsenseNetworkInventory:
    """Build an inventory representative of the real OPNsense response."""
    rows: list[dict[str, object]] = [
        {
            "device": "vtnet0",
            "identifier": "wan",
            "description": "WAN",
            "enabled": True,
            "status": "up",
            "addr4": "192.168.1.92/24",
        },
        {
            "device": "vtnet1",
            "identifier": "lan",
            "description": "LAN",
            "enabled": True,
            "status": "up",
            "addr4": "10.20.99.1/24",
        },
        make_interface("vlan01", 10, "10.20.10.1", "VLAN10_IT_ADMIN"),
        make_interface("vlan02", 20, "10.20.20.1", "VLAN20_DEVELOPMENT"),
        make_interface("vlan03", 30, "10.20.30.1", "VLAN30_BUSINESS"),
        make_interface("vlan04", 40, "10.20.40.1", "VLAN40_SERVERS"),
        {
            "device": "wg0",
            "identifier": "",
            "description": "Unassigned Interface",
            "enabled": True,
            "status": "up",
            "groups": ["wg", "wireguard"],
            "ipv4": [{"ipaddr": "10.20.50.1", "subnetbits": 24}],
        },
    ]

    if extra_rows:
        rows.extend(extra_rows)

    return OPNsenseNetworkInventory(
        interfaces_export=[],
        interfaces_info={
            "total": len(rows),
            "rowCount": len(rows),
            "current": 1,
            "rows": rows,
        },
        assignments={"interface": {}},
        vlans={"vlan": {"vlan": {}}},
    )


def test_reconcile_detects_four_existing_vlans() -> None:
    """Existing VLANs must not be reported as missing or mismatched."""
    report = reconcile_network(make_config(), make_inventory())

    assert report.count("MISSING") == 5
    assert report.count("MISMATCH") == 0

    assert any(
        finding.status == "WARNING"
        and finding.subject == "VLAN 10 description"
        for finding in report.findings
    )


def test_reconcile_detects_lan_and_wireguard_conflicts() -> None:
    """LAN and WireGuard must not overlap desired VLAN networks."""
    report = reconcile_network(make_config(), make_inventory())

    conflicts = [
        finding
        for finding in report.findings
        if finding.subject in {
            "LAN network conflict",
            "WireGuard network conflict",
        }
    ]

    assert len(conflicts) == 2
    assert any("10.20.99.0/24" in finding.message for finding in conflicts)
    assert any("10.20.50.0/24" in finding.message for finding in conflicts)


def test_reconcile_detects_wrong_vlan_parent() -> None:
    """A VLAN on the wrong physical parent must be a mismatch."""
    inventory = make_inventory(
        [
            make_interface(
                "vlan05",
                50,
                "10.20.50.1",
                "VLAN50_DMZ",
                parent="vtnet0",
            )
        ]
    )

    report = reconcile_network(make_config(), inventory)

    assert any(
        finding.status == "MISMATCH"
        and finding.subject == "VLAN 50 parent"
        for finding in report.findings
    )


def test_reconcile_detects_wrong_gateway() -> None:
    """A VLAN with an incorrect gateway must be a mismatch."""
    inventory = make_inventory(
        [
            make_interface(
                "vlan05",
                50,
                "10.20.50.254",
                "VLAN50_DMZ",
            )
        ]
    )

    report = reconcile_network(make_config(), inventory)

    assert any(
        finding.status == "MISMATCH"
        and finding.subject == "VLAN 50 gateway"
        for finding in report.findings
    )


def test_reconcile_detects_interface_not_operational() -> None:
    """A disabled or down VLAN interface must generate a warning."""
    inventory = make_inventory(
        [
            make_interface(
                "vlan05",
                50,
                "10.20.50.1",
                "VLAN50_DMZ",
                status="down",
            )
        ]
    )

    report = reconcile_network(make_config(), inventory)

    assert any(
        finding.status == "WARNING"
        and finding.subject == "VLAN 50 interface state"
        for finding in report.findings
    )


def test_reconcile_rejects_unexpected_interfaces_response() -> None:
    """An invalid API response must fail clearly instead of hiding drift."""
    inventory = OPNsenseNetworkInventory(
        interfaces_export=[],
        interfaces_info={"unexpected": []},
        assignments={},
        vlans={},
    )

    with pytest.raises(ValueError, match="Unexpected OPNsense"):
        reconcile_network(make_config(), inventory)


def test_reconcile_detects_lan_and_wireguard_target_drift() -> None:
    """Current LAN and WireGuard subnets must match declared targets."""
    report = reconcile_network(make_config(), make_inventory())

    lan_drift = [
        finding
        for finding in report.findings
        if finding.subject == "LAN subnet drift"
    ]
    wireguard_drift = [
        finding
        for finding in report.findings
        if finding.subject == "WireGuard subnet drift"
    ]

    assert len(lan_drift) == 1
    assert "10.20.99.0/24" in lan_drift[0].message
    assert "10.20.1.0/24" in lan_drift[0].message

    assert len(wireguard_drift) == 1
    assert "10.20.50.0/24" in wireguard_drift[0].message
    assert "10.20.100.0/24" in wireguard_drift[0].message


def test_reconcile_detects_lan_wireguard_overlap() -> None:
    """Overlapping active LAN and WireGuard networks must generate a warning."""
    inventory = make_inventory(
        [
            {
                "device": "wg0",
                "identifier": "",
                "description": "WireGuard",
                "enabled": True,
                "status": "up",
                "groups": ["wg", "wireguard"],
                "ipv4": [
                    {"ipaddr": "10.20.99.2", "subnetbits": 24}
                ],
            }
        ]
    )

    report = reconcile_network(make_config(), inventory)

    assert any(
        finding.subject == "LAN/WireGuard network conflict"
        for finding in report.findings
    )
