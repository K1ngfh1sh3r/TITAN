
"""Tests for read-only network reconciliation."""

from __future__ import annotations

import pytest

from titan.core.config import NetworkConfig
from titan.modules.network.reconcile import reconcile_network
from titan.providers.opnsense.network import OPNsenseNetworkInventory


def make_config() -> NetworkConfig:
    """Build the eight VLANs declared by TITAN."""
    return NetworkConfig.model_validate(
        {
            "default_deny": True,
            "lan_subnet": "10.20.99.0/24",
            "wireguard_subnet": "10.20.50.0/24",
            "vlans": [
                {
                    "id": vlan_id,
                    "name": name,
                    "subnet": "10.20.51.0/24" if vlan_id == 50 else f"10.20.{vlan_id}.0/24",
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

    vlan_records = {
        f"uuid-{tag}": {
            "tag": str(tag),
            "if": {"vtnet1": {"value": "vtnet1", "selected": 1}},
            "pcp": {"0": {"value": "0", "selected": 1}},
            "proto": {"802.1q": {"value": "802.1q", "selected": 1}},
            "descr": f"VLAN{tag}_{name}",
            "vlanif": f"vlan{tag // 10:02d}",
        }
        for tag, name in [
            (10, "MANAGEMENT"),
            (20, "DEVELOPMENT"),
            (30, "BUSINESS"),
            (40, "SERVERS"),
        ]
    }

    return OPNsenseNetworkInventory(
        interfaces_export=[],
        interfaces_info={
            "total": len(rows),
            "rowCount": len(rows),
            "current": 1,
            "rows": rows,
        },
        assignments={"interface": {}},
        vlans={"vlan": {"vlan": vlan_records}},
    )


def test_reconcile_detects_four_existing_vlans() -> None:
    """Existing VLANs must not be reported as missing or mismatched."""
    report = reconcile_network(make_config(), make_inventory())

    assert report.count("MISSING") == 4
    assert report.count("MISMATCH") == 0

    assert any(
        finding.status == "WARNING"
        and finding.subject == "VLAN 10 description"
        for finding in report.findings
    )


def test_reconcile_detects_duplicate_vlan_interface_tags() -> None:
    """Duplicate live VLAN tags must never produce a misleading MATCH."""
    duplicate = make_interface(
        "vlan99",
        10,
        "10.20.10.1",
        "VLAN10_MANAGEMENT",
    )
    report = reconcile_network(
        make_config(),
        make_inventory([duplicate]),
    )

    assert any(
        finding.status == "MISMATCH"
        and finding.subject == "VLAN 10 interface ambiguity"
        for finding in report.findings
    )

    assert not any(
        finding.status == "MATCH"
        and finding.subject == "VLAN 10 (MANAGEMENT)"
        for finding in report.findings
    )


def test_reconcile_accepts_lan_and_wireguard_networks() -> None:
    """The corrected LAN and WireGuard networks must not conflict with desired VLANs."""
    report = reconcile_network(make_config(), make_inventory())

    conflicts = [
        finding
        for finding in report.findings
        if finding.subject in {
            "LAN network conflict",
            "WireGuard network conflict",
        }
    ]

    assert conflicts == []


def test_reconcile_detects_wrong_vlan_parent() -> None:
    """A VLAN on the wrong physical parent must be a mismatch."""
    inventory = make_inventory(
        [
            make_interface(
                "vlan05",
                50,
                "10.20.51.1",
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
                "10.20.51.1",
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


@pytest.mark.parametrize(
    "invalid_row",
    [None, "invalid", 42, []],
)
def test_reconcile_rejects_malformed_interface_rows(invalid_row: object) -> None:
    """Malformed rows must not be silently discarded during reconciliation."""
    inventory = make_inventory()
    payload = inventory.interfaces_info
    assert isinstance(payload, dict)
    rows = payload["rows"]
    assert isinstance(rows, list)
    rows.append(invalid_row)

    with pytest.raises(ValueError, match="every interface row must be an object"):
        reconcile_network(make_config(), inventory)


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("vlan", "invalid", "vlan field must be an object"),
        ("vlan", 42, "vlan field must be an object"),
        ("tag", None, "Invalid VLAN tag"),
        ("tag", True, "Invalid VLAN tag"),
        ("tag", 0, "Invalid VLAN tag"),
        ("tag", 4095, "Invalid VLAN tag"),
        ("tag", "invalid", "Invalid VLAN tag"),
        ("tag", 1.5, "Invalid VLAN tag"),
        ("parent", None, "Invalid VLAN parent interface"),
        ("parent", " ", "Invalid VLAN parent interface"),
        ("device", None, "Invalid VLAN device name"),
        ("device", " ", "Invalid VLAN device name"),
    ],
)
def test_reconcile_rejects_malformed_runtime_vlan_data(
    field: str,
    value: object,
    error: str,
) -> None:
    """Malformed VLAN runtime data must fail instead of hiding configuration drift."""
    row = make_interface("vlan99", 10, "10.20.10.1", "VLAN10_MANAGEMENT")

    if field == "vlan":
        row["vlan"] = value
    elif field == "tag":
        vlan = row["vlan"]
        assert isinstance(vlan, dict)
        vlan["tag"] = value
    elif field == "parent":
        vlan = row["vlan"]
        assert isinstance(vlan, dict)
        vlan["parent"] = value
    else:
        row["device"] = value

    with pytest.raises(ValueError, match=error):
        reconcile_network(make_config(), make_inventory([row]))


def test_reconcile_accepts_null_vlan_on_non_vlan_interface() -> None:
    """A null VLAN field on an ordinary interface is not malformed."""
    inventory = make_inventory()
    payload = inventory.interfaces_info
    assert isinstance(payload, dict)
    rows = payload["rows"]
    assert isinstance(rows, list)
    rows[0]["vlan"] = None

    reconcile_network(make_config(), inventory)


def test_reconcile_accepts_current_lan_and_wireguard_targets() -> None:
    """Current LAN and WireGuard subnets must match declared targets."""
    report = reconcile_network(make_config(), make_inventory())

    subnet_drift = [
        finding
        for finding in report.findings
        if finding.subject in {
            "LAN subnet drift",
            "WireGuard subnet drift",
        }
    ]

    assert subnet_drift == []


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
