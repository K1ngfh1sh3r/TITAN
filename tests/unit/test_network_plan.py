
"""Tests for network planning."""

import ipaddress

import pytest

from titan.core.config import NetworkConfig
from titan.modules.network.plan import build_network_plan


@pytest.fixture
def network_config() -> NetworkConfig:
    """Return a representative TITAN network configuration."""
    return NetworkConfig.model_validate(
        {
            "default_deny": True,
            "lan_subnet": "10.20.1.0/24",
            "wireguard_subnet": "10.20.100.0/24",
            "vlans": [
                {
                    "id": 10,
                    "name": "MANAGEMENT",
                    "subnet": "10.20.10.0/24",
                    "purpose": "Infrastructure administration",
                },
                {
                    "id": 40,
                    "name": "SERVERS",
                    "subnet": "10.20.40.0/24",
                    "purpose": "Internal servers",
                },
                {
                    "id": 99,
                    "name": "VPN",
                    "subnet": "10.20.99.0/24",
                    "purpose": "WireGuard remote access",
                },
            ],
        }
    )


def test_build_network_plan(network_config: NetworkConfig) -> None:
    plan = build_network_plan(network_config)

    assert plan.default_deny is True
    assert len(plan.vlans) == 3


def test_vlan_gateway_is_first_host(network_config: NetworkConfig) -> None:
    plan = build_network_plan(network_config)

    servers = next(vlan for vlan in plan.vlans if vlan.vlan_id == 40)

    assert servers.gateway == ipaddress.ip_address("10.20.40.1")
    assert servers.subnet == ipaddress.ip_network("10.20.40.0/24")


def test_vlan_network_and_broadcast_addresses(
    network_config: NetworkConfig,
) -> None:
    plan = build_network_plan(network_config)

    servers = next(vlan for vlan in plan.vlans if vlan.vlan_id == 40)

    assert servers.network_address == ipaddress.ip_address("10.20.40.0")
    assert servers.broadcast_address == ipaddress.ip_address("10.20.40.255")


def test_vlan_purpose_is_preserved(network_config: NetworkConfig) -> None:
    plan = build_network_plan(network_config)

    servers = next(vlan for vlan in plan.vlans if vlan.vlan_id == 40)

    assert servers.name == "SERVERS"
    assert servers.purpose == "Internal servers"


def test_small_subnet_is_rejected() -> None:
    config = NetworkConfig.model_validate(
        {
            "default_deny": True,
            "lan_subnet": "10.20.1.0/24",
            "wireguard_subnet": "10.20.100.0/24",
            "vlans": [
                {
                    "id": 40,
                    "name": "SERVERS",
                    "subnet": "10.20.40.0/31",
                    "purpose": "Internal servers",
                }
            ],
        }
    )

    with pytest.raises(ValueError, match="too small"):
        build_network_plan(config)


def test_plan_is_immutable(network_config: NetworkConfig) -> None:
    plan = build_network_plan(network_config)

    with pytest.raises(AttributeError):
        plan.default_deny = False  # type: ignore[misc]
