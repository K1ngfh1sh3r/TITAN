
"""Tests for the local OPNsense VLAN creation planner."""

from dataclasses import replace
from typing import Any

import pytest

from titan.core.config import NetworkConfig
from titan.modules.network.planner import (
    VLANCreation,
    build_vlan_creation_plan,
    build_vlan_payload,
)
from titan.providers.opnsense.network import OPNsenseNetworkInventory


@pytest.fixture
def network_config() -> NetworkConfig:
    return NetworkConfig(
        default_deny=True,
        lan_subnet="10.20.99.0/24",
        wireguard_subnet="10.20.50.0/24",
        vlans=[
            {"id": 10, "name": "MANAGEMENT", "subnet": "10.20.10.0/24",
             "purpose": "Infrastructure administration"},
            {"id": 20, "name": "DEVELOPMENT", "subnet": "10.20.20.0/24",
             "purpose": "Development workstations"},
            {"id": 30, "name": "BUSINESS", "subnet": "10.20.30.0/24",
             "purpose": "Business workstations"},
            {"id": 40, "name": "SERVERS", "subnet": "10.20.40.0/24",
             "purpose": "Internal servers"},
            {"id": 50, "name": "DMZ", "subnet": "10.20.51.0/24",
             "purpose": "Exposed services"},
            {"id": 60, "name": "MONITORING", "subnet": "10.20.60.0/24",
             "purpose": "Monitoring and centralized logs"},
            {"id": 70, "name": "BACKUP", "subnet": "10.20.70.0/24",
             "purpose": "Backup infrastructure"},
            {"id": 80, "name": "GUEST", "subnet": "10.20.80.0/24",
             "purpose": "Guest network"},
        ],
    )

def make_inventory(
    records: list[dict[str, Any]],
    interfaces_info: dict[str, Any] | None = None,
) -> OPNsenseNetworkInventory:
    info = dict(interfaces_info or {})
    rows = list(info.get("rows", []))
    rows.append(
        {
            "device": "vtnet1",
            "enabled": True,
            "status": "up",
        }
    )
    info["rows"] = rows

    return OPNsenseNetworkInventory(
        interfaces_export={},
        interfaces_info=info,
        assignments={},
        vlans={"vlan": {"vlan": records}},
    )

def make_vlan_record(
    tag: int,
    device: str,
    name: str,
    parent: str = "vtnet1",
    pcp: str = "0",
    proto: str = "802.1q",
) -> dict[str, object]:
    return {
        "tag": str(tag),
        "if": {
            parent: {"value": parent, "selected": 1},
        },
        "pcp": {
            pcp: {"value": pcp, "selected": 1},
        },
        "proto": {
            proto: {"value": proto, "selected": 1},
        },
        "descr": f"VLAN{tag}_{name}",
        "vlanif": device,
    }

def make_effective_vlan_row(
    tag: int,
    device: str,
    parent: str = "vtnet1",
    pcp: str = "0",
    proto: str = "802.1q",
) -> dict[str, Any]:
    return {
        "device": device,
        "vlan": {
            "tag": str(tag),
            "proto": proto,
            "pcp": pcp,
            "parent": parent,
        },
    }

def make_automatic_vlan_record(
    tag: int,
    device: str,
    name: str,
) -> dict[str, object]:
    record = make_vlan_record(tag, device, name)
    record["proto"] = {
        "": {"value": "Automatic", "selected": 1},
        "802.1q": {"value": "802.1q", "selected": 0},
        "802.1ad": {"value": "802.1ad", "selected": 0},
    }
    return record

@pytest.fixture
def existing_vlans() -> dict[str, dict[str, Any]]:
    return {
        f"uuid-{tag}": make_vlan_record(
            tag,
            f"vlan{index:02d}",
            name,
        )
        for index, (tag, name) in enumerate(
            [
                (10, "MANAGEMENT"),
                (20, "DEVELOPMENT"),
                (30, "BUSINESS"),
                (40, "SERVERS"),
            ],
            start=1,
        )
    }



def test_builds_plan_for_missing_vlans(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    plan = build_vlan_creation_plan(network_config, make_inventory(existing_vlans))

    assert [item.tag for item in plan.creations] == [50, 60, 70, 80]
    assert [item.device for item in plan.creations] == [
        "vlan05", "vlan06", "vlan07", "vlan08"
    ]
    assert all(item.parent_interface == "vtnet1" for item in plan.creations)
    assert all(item.proto == "802.1q" for item in plan.creations)
    assert all(item.pcp == 0 for item in plan.creations)


def test_builds_expected_descriptions(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    plan = build_vlan_creation_plan(network_config, make_inventory(existing_vlans))

    assert [item.description for item in plan.creations] == [
        "VLAN50_DMZ",
        "VLAN60_MONITORING",
        "VLAN70_BACKUP",
        "VLAN80_GUEST",
    ]



def test_returns_empty_plan_when_all_vlans_exist(
    network_config: NetworkConfig,
) -> None:
    records = {
        f"uuid-{tag}": make_vlan_record(
            tag,
            f"vlan{index:02d}",
            name,
        )
        for index, (tag, name) in enumerate(
            [
                (10, "MANAGEMENT"),
                (20, "DEVELOPMENT"),
                (30, "BUSINESS"),
                (40, "SERVERS"),
                (50, "DMZ"),
                (60, "MONITORING"),
                (70, "BACKUP"),
                (80, "GUEST"),
            ],
            start=1,
        )
    }

    plan = build_vlan_creation_plan(network_config, make_inventory(records))

    assert plan.is_empty
    assert plan.creations == ()


def test_skips_existing_vlan_without_recreating_it(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["uuid-50"] = make_vlan_record(
        50,
        "vlan05",
        "DMZ",
    )

    plan = build_vlan_creation_plan(network_config, make_inventory(existing_vlans))

    assert 50 not in [item.tag for item in plan.creations]
    assert [item.tag for item in plan.creations] == [60, 70, 80]

def test_resolves_automatic_protocol_as_8021q(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["uuid-10"] = make_automatic_vlan_record(
        10,
        "vlan01",
        "MANAGEMENT",
    )

    inventory = make_inventory(
        existing_vlans,
        interfaces_info={
            "rows": [
                make_effective_vlan_row(
                    10,
                    "vlan01",
                    proto="802.1q",
                ),
            ],
        },
    )

    plan = build_vlan_creation_plan(network_config, inventory)

    assert [item.tag for item in plan.creations] == [50, 60, 70, 80]


def test_rejects_automatic_protocol_resolved_as_8021ad(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["uuid-10"] = make_automatic_vlan_record(
        10,
        "vlan01",
        "MANAGEMENT",
    )

    inventory = make_inventory(
        existing_vlans,
        interfaces_info={
            "rows": [
                make_effective_vlan_row(
                    10,
                    "vlan01",
                    proto="802.1ad",
                ),
            ],
        },
    )

    with pytest.raises(ValueError, match="conflicts with TITAN configuration"):
        build_vlan_creation_plan(network_config, inventory)


def test_rejects_automatic_protocol_without_effective_interface(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["uuid-10"] = make_automatic_vlan_record(
        10,
        "vlan01",
        "MANAGEMENT",
    )

    inventory = make_inventory(
        existing_vlans,
        interfaces_info={"rows": []},
    )

    with pytest.raises(ValueError, match="expected exactly one effective interface"):
        build_vlan_creation_plan(network_config, inventory)

@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("tag", "20", "Effective VLAN tag mismatch"),
        ("parent", "vtnet0", "Effective VLAN parent mismatch"),
        ("pcp", "1", "Effective VLAN PCP mismatch"),
    ],
)
def test_rejects_inconsistent_automatic_vlan_runtime_data(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
    field: str,
    value: str,
    error: str,
) -> None:
    existing_vlans["uuid-10"] = make_automatic_vlan_record(
        10,
        "vlan01",
        "MANAGEMENT",
    )

    effective_row = make_effective_vlan_row(10, "vlan01")
    effective_row["vlan"][field] = value

    inventory = make_inventory(
        existing_vlans,
        interfaces_info={"rows": [effective_row]},
    )

    with pytest.raises(ValueError, match=error):
        build_vlan_creation_plan(network_config, inventory)

def test_rejects_duplicate_automatic_vlan_effective_interfaces(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["uuid-10"] = make_automatic_vlan_record(
        10,
        "vlan01",
        "MANAGEMENT",
    )

    effective_row = make_effective_vlan_row(10, "vlan01")

    inventory = make_inventory(
        existing_vlans,
        interfaces_info={
            "rows": [effective_row, effective_row.copy()],
        },
    )

    with pytest.raises(ValueError, match="expected exactly one effective interface"):
        build_vlan_creation_plan(network_config, inventory)

def test_rejects_automatic_vlan_without_effective_vlan_data(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["uuid-10"] = make_automatic_vlan_record(
        10,
        "vlan01",
        "MANAGEMENT",
    )

    inventory = make_inventory(
        existing_vlans,
        interfaces_info={
            "rows": [{"device": "vlan01"}],
        },
    )

    with pytest.raises(ValueError, match="missing effective VLAN data"):
        build_vlan_creation_plan(network_config, inventory)

def test_avoids_already_used_device_names(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["extra"] = make_vlan_record(200, "vlan05", "EXTRA")

    plan = build_vlan_creation_plan(network_config, make_inventory(existing_vlans))

    assert plan.creations[0].device == "vlan06"


def test_rejects_duplicate_existing_tags(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["duplicate"] = make_vlan_record(
        10,
        "vlan10",
        "MANAGEMENT",
    )
    with pytest.raises(ValueError, match="Duplicate VLAN tag"):
        build_vlan_creation_plan(network_config, make_inventory(existing_vlans))


def test_rejects_invalid_existing_tag(
    network_config: NetworkConfig,
) -> None:
    inventory = make_inventory({"invalid": {"tag": None, "vlanif": "vlan01"}})

    with pytest.raises(ValueError, match="Invalid VLAN tag"):
        build_vlan_creation_plan(network_config, inventory)


def test_rejects_invalid_inventory_structure(
    network_config: NetworkConfig,
) -> None:
    inventory = OPNsenseNetworkInventory(
        interfaces_export={},
        interfaces_info={},
        assignments={},
        vlans={},
    )

    with pytest.raises(ValueError, match="Invalid OPNsense VLAN inventory structure"):
        build_vlan_creation_plan(network_config, inventory)

def test_rejects_empty_parent_interface(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    with pytest.raises(ValueError, match="parent interface cannot be empty"):
        build_vlan_creation_plan(
            network_config,
            make_inventory(existing_vlans),
            parent_interface=" ",
        )


@pytest.fixture
def vlan_creation() -> VLANCreation:
    return VLANCreation(
        tag=50,
        parent_interface="vtnet1",
        pcp=0,
        proto="802.1q",
        description="VLAN50_DMZ",
        device="vlan05",
    )


def test_builds_expected_vlan_payload(vlan_creation: VLANCreation) -> None:
    payload = build_vlan_payload(vlan_creation)

    assert payload == {
        "vlan": {
            "if": "vtnet1",
            "tag": "50",
            "pcp": "0",
            "proto": "802.1q",
            "descr": "VLAN50_DMZ",
            "vlanif": "vlan05",
        }
    }


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("tag", 0, "Invalid VLAN tag"),
        ("tag", 4095, "Invalid VLAN tag"),
        ("parent_interface", " ", "parent interface cannot be empty"),
        ("pcp", -1, "Invalid VLAN PCP"),
        ("pcp", 8, "Invalid VLAN PCP"),
        ("proto", "802.1x", "Unsupported VLAN protocol"),
        ("description", " ", "description cannot be empty"),
        ("device", " ", "device name cannot be empty"),
    ],
)
def test_rejects_invalid_vlan_creation(
    vlan_creation: VLANCreation,
    field: str,
    value: object,
    error: str,
) -> None:
    invalid_creation = replace(vlan_creation, **{field: value})

    with pytest.raises(ValueError, match=error):
        build_vlan_payload(invalid_creation)


def test_build_payload_does_not_modify_vlan_creation(
    vlan_creation: VLANCreation,
) -> None:
    original = vlan_creation

    build_vlan_payload(vlan_creation)

    assert vlan_creation == original

@pytest.mark.parametrize(
    ("field", "value"),
    [
        (
            "if",
            {
                "vtnet0": {"value": "vtnet0", "selected": 1},
            },
        ),
        (
            "pcp",
            {
                "1": {"value": "1", "selected": 1},
            },
        ),
        (
            "proto",
            {
                "802.1ad": {"value": "802.1ad", "selected": 1},
            },
        ),
        ("descr", "WRONG_DESCRIPTION"),
    ],
)

def test_rejects_existing_vlan_configuration_conflict(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
    field: str,
    value: Any,
) -> None:
    existing_vlans["uuid-50"] = make_vlan_record(50, "vlan05", "DMZ")
    existing_vlans["uuid-50"][field] = value

    expected_error = (
        "existing VLANs use multiple"
        if field == "if"
        else "conflicts with TITAN configuration"
    )

    with pytest.raises(ValueError, match=expected_error):
        build_vlan_creation_plan(network_config, make_inventory(existing_vlans))


def test_rejects_boolean_vlan_tag(
    network_config: NetworkConfig,
) -> None:
    inventory = make_inventory({
        "invalid": make_vlan_record(10, "vlan01", "MANAGEMENT"),
    })
    inventory.vlans["vlan"]["vlan"]["invalid"]["tag"] = True

    with pytest.raises(ValueError, match="Invalid VLAN tag"):
        build_vlan_creation_plan(network_config, inventory)


def test_rejects_missing_vlan_record_fields(
    network_config: NetworkConfig,
) -> None:
    inventory = make_inventory({
        "invalid": {"tag": "10", "vlanif": "vlan01"},
    })

    with pytest.raises(ValueError, match="parent interface"):
        build_vlan_creation_plan(network_config, inventory)


def test_rejects_duplicate_existing_device_names(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["extra"] = make_vlan_record(200, "vlan01", "EXTRA")

    with pytest.raises(ValueError, match="Duplicate VLAN device"):
        build_vlan_creation_plan(network_config, make_inventory(existing_vlans))


def test_rejects_multiple_vlan_parents_even_when_explicitly_configured(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["uuid-200"] = make_vlan_record(
        200,
        "vlan20",
        "EXTRA",
        parent="vtnet0",
    )

    with pytest.raises(ValueError, match="existing VLANs use multiple"):
        build_vlan_creation_plan(
            network_config,
            make_inventory(existing_vlans),
            parent_interface="vtnet1",
        )


def test_normalizes_parent_interface_whitespace(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    plan = build_vlan_creation_plan(
        network_config,
        make_inventory(existing_vlans),
        parent_interface=" vtnet1 ",
    )

    assert all(
        item.parent_interface == "vtnet1"
        for item in plan.creations
    )


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("tag", True, "Invalid VLAN tag"),
        ("pcp", True, "Invalid VLAN PCP"),
    ],
)
def test_rejects_boolean_payload_values(
    vlan_creation: VLANCreation,
    field: str,
    value: object,
    error: str,
) -> None:
    invalid_creation = replace(vlan_creation, **{field: value})

    with pytest.raises(ValueError, match=error):
        build_vlan_payload(invalid_creation)
