
"""Tests for safe OPNsense VLAN provisioning."""

from __future__ import annotations

from typing import Any, cast

import pytest

from titan.core.config import NetworkConfig
from titan.modules.network.planner import (
    VLANCreationPlan,
    build_vlan_creation_plan,
)
from titan.modules.network.provisioner import (
    VLANProvisioner,
    VLANProvisioningError,
)
from titan.providers.opnsense.client import OPNsenseClient, OPNsenseError
from titan.providers.opnsense.network import (
    OPNsenseNetworkInventory,
    OPNsenseNetworkProvider,
)


@pytest.fixture
def network_config() -> NetworkConfig:
    return NetworkConfig(
        default_deny=True,
        lan_subnet="10.20.99.0/24",
        wireguard_subnet="10.20.50.0/24",
        vlans=[
            {
                "id": vlan_id,
                "name": name,
                "subnet": "10.20.51.0/24" if vlan_id == 50 else f"10.20.{vlan_id}.0/24",
                "purpose": name,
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
    )


@pytest.fixture
def existing_vlans() -> dict[str, dict[str, Any]]:
    return {
        f"uuid-{vlan_id}": {
            "if": {"vtnet1": 1},
            "tag": str(vlan_id),
            "pcp": {"0": 1},
            "proto": {"802.1q": 1},
            "descr": f"VLAN{vlan_id}_{name}",
            "vlanif": f"vlan{index:02d}",
        }
        for index, (vlan_id, name) in enumerate(
            [
                (10, "MANAGEMENT"),
                (20, "DEVELOPMENT"),
                (30, "BUSINESS"),
                (40, "SERVERS"),
            ],
            start=1,
        )
    }


def make_inventory(
    records: dict[str, dict[str, Any]],
) -> OPNsenseNetworkInventory:
    return OPNsenseNetworkInventory(
        interfaces_export={},
        interfaces_info={
            "rows": [
                {
                    "device": "vtnet1",
                    "enabled": True,
                    "status": "up",
                }
            ]
        },
        assignments={},
        vlans={"vlan": {"vlan": records}},
    )


class FakeProvider:
    """Mutable fake network provider."""

    def __init__(self, records: dict[str, dict[str, Any]]) -> None:
        self.records = records
        self.discovery_count = 0

    def discover(self) -> OPNsenseNetworkInventory:
        self.discovery_count += 1
        return make_inventory(self.records)


class FakeClient:
    """Fake OPNsense client that simulates VLAN creation."""

    def __init__(self, provider: FakeProvider) -> None:
        self.provider = provider
        self.post_calls: list[tuple[str, dict[str, Any]]] = []
        self.post_error: OPNsenseError | None = None
        self.persist_before_error = False

    def post(
        self,
        path: str,
        json_data: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        assert json_data is not None
        self.post_calls.append((path, json_data))

        if self.post_error is not None and not self.persist_before_error:
            raise self.post_error

        vlan = json_data["vlan"]
        tag = str(vlan["tag"])

        self.provider.records[f"created-{tag}"] = {
            "if": {str(vlan["if"]): 1},
            "tag": tag,
            "pcp": {str(vlan["pcp"]): 1},
            "proto": {str(vlan["proto"]): 1},
            "descr": str(vlan["descr"]),
            "vlanif": str(vlan["vlanif"]),
        }

        if self.post_error is not None:
            raise self.post_error

        return {"result": "saved"}


@pytest.fixture
def provisioner_setup(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> tuple[VLANProvisioner, FakeClient, FakeProvider, VLANCreationPlan]:
    provider = FakeProvider(existing_vlans)
    client = FakeClient(provider)

    plan = build_vlan_creation_plan(
        network_config,
        make_inventory(existing_vlans),
    )

    provisioner = VLANProvisioner(
        cast(OPNsenseClient, client),
        cast(OPNsenseNetworkProvider, provider),
    )

    return provisioner, client, provider, plan


def test_creates_missing_vlan_and_verifies_it(
    network_config: NetworkConfig,
    provisioner_setup: tuple[
        VLANProvisioner,
        FakeClient,
        FakeProvider,
        VLANCreationPlan,
    ],
) -> None:
    provisioner, client, provider, plan = provisioner_setup

    result = provisioner.provision(network_config, VLANCreationPlan(plan.creations[:1]))

    assert result.created == (50,)
    assert result.already_present == ()
    assert len(client.post_calls) == 1
    assert client.post_calls[0][0] == "interfaces/vlan_settings/add_item"
    assert provider.discovery_count >= 2


def test_does_not_recreate_vlan_that_already_matches(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
) -> None:
    existing_vlans["uuid-50"] = {
        "if": {"vtnet1": 1},
        "tag": "50",
        "pcp": {"0": 1},
        "proto": {"802.1q": 1},
        "descr": "VLAN50_DMZ",
        "vlanif": "vlan05",
    }

    provider = FakeProvider(existing_vlans)
    client = FakeClient(provider)
    plan = build_vlan_creation_plan(
        network_config,
        make_inventory(existing_vlans),
    )

    # Include the existing VLAN deliberately to test idempotency.
    creation = build_vlan_creation_plan(
        network_config,
        make_inventory(
            {
                key: value
                for key, value in existing_vlans.items()
                if key != "uuid-50"
            }
        ),
    ).creations[0]

    result = VLANProvisioner(
        cast(OPNsenseClient, client),
        cast(OPNsenseNetworkProvider, provider),
    ).provision(network_config, VLANCreationPlan((creation,)))

    assert result.created == ()
    assert result.already_present == (50,)
    assert client.post_calls == []
    assert plan.creations[0].tag == 60


def test_stops_when_existing_vlan_does_not_match(
    network_config: NetworkConfig,
    existing_vlans: dict[str, dict[str, Any]],
    provisioner_setup: tuple[
        VLANProvisioner,
        FakeClient,
        FakeProvider,
        VLANCreationPlan,
    ],
) -> None:
    provisioner, client, provider, plan = provisioner_setup

    existing_vlans["conflicting-50"] = {
        "if": {"vtnet1": 1},
        "tag": "50",
        "pcp": {"0": 1},
        "proto": {"802.1q": 1},
        "descr": "WRONG_DESCRIPTION",
        "vlanif": "vlan05",
    }

    with pytest.raises(VLANProvisioningError, match="does not match"):
        provisioner.provision(
            network_config,
            VLANCreationPlan(plan.creations[:1]),
        )

    assert client.post_calls == []
    assert provider.discovery_count == 1


def test_accepts_post_error_if_vlan_was_created_and_verified(
    network_config: NetworkConfig,
    provisioner_setup: tuple[
        VLANProvisioner,
        FakeClient,
        FakeProvider,
        VLANCreationPlan,
    ],
) -> None:
    provisioner, client, _, plan = provisioner_setup
    client.post_error = OPNsenseError("Simulated connection interruption")
    client.persist_before_error = True

    result = provisioner.provision(
        network_config,
        VLANCreationPlan(plan.creations[:1]),
    )

    assert result.created == (50,)
    assert result.already_present == ()


def test_stops_if_post_fails_without_creating_vlan(
    network_config: NetworkConfig,
    provisioner_setup: tuple[
        VLANProvisioner,
        FakeClient,
        FakeProvider,
        VLANCreationPlan,
    ],
) -> None:
    provisioner, client, _, plan = provisioner_setup
    client.post_error = OPNsenseError("Simulated API failure")

    with pytest.raises(VLANProvisioningError, match="creation failed verification"):
        provisioner.provision(
            network_config,
            VLANCreationPlan(plan.creations[:1]),
        )

    assert len(client.post_calls) == 1


def test_provisions_multiple_vlans_sequentially(
    network_config: NetworkConfig,
    provisioner_setup: tuple[
        VLANProvisioner,
        FakeClient,
        FakeProvider,
        VLANCreationPlan,
    ],
) -> None:
    provisioner, client, _, plan = provisioner_setup

    result = provisioner.provision(network_config, plan)

    assert result.created == (50, 60, 70, 80)
    assert result.already_present == ()
    assert len(client.post_calls) == 4


def test_empty_plan_does_not_call_api(
    network_config: NetworkConfig,
    provisioner_setup: tuple[
        VLANProvisioner,
        FakeClient,
        FakeProvider,
        VLANCreationPlan,
    ],
) -> None:
    provisioner, client, provider, _ = provisioner_setup

    result = provisioner.provision(network_config, VLANCreationPlan(()))

    assert result.created == ()
    assert result.already_present == ()
    assert client.post_calls == []
    assert provider.discovery_count == 0


def test_stops_on_planning_drift(
    network_config: NetworkConfig,
    provisioner_setup: tuple[
        VLANProvisioner,
        FakeClient,
        FakeProvider,
        VLANCreationPlan,
    ],
) -> None:
    provisioner, client, provider, plan = provisioner_setup

    # Occupy the planned device name after the plan was built.
    provider.records["unexpected"] = {
        "tag": "200",
        "vlanif": "vlan05",
    }

    with pytest.raises(VLANProvisioningError, match="planning drift"):
        provisioner.provision(
            network_config,
            VLANCreationPlan(plan.creations[:1]),
        )

    assert client.post_calls == []


def test_stops_before_post_when_vlan_parent_changes(
    network_config: NetworkConfig,
    provisioner_setup: tuple[
        VLANProvisioner,
        FakeClient,
        FakeProvider,
        VLANCreationPlan,
    ],
) -> None:
    provisioner, client, provider, plan = provisioner_setup

    for record in provider.records.values():
        record["if"] = {"vtnet0": 1}

    with pytest.raises(VLANProvisioningError, match="planning drift"):
        provisioner.provision(
            network_config,
            VLANCreationPlan(plan.creations[:1]),
        )

    assert client.post_calls == []
    assert provider.discovery_count == 1
