
"""Tests for the OPNsense network provider."""


import httpx
import pytest

from titan.core.config import OPNsenseConfig
from titan.providers.opnsense.client import OPNsenseAPIError, OPNsenseClient
from titan.providers.opnsense.network import (
    OPNsenseNetworkInventory,
    OPNsenseNetworkProvider,
)


@pytest.fixture
def api_responses() -> dict[str, dict[str, object]]:
    """Return representative raw API responses."""
    return {
        "/api/interfaces/overview/export": {
            "interfaces": [{"name": "wan", "device": "vtnet0"}]
        },
        "/api/interfaces/overview/interfaces_info": {
            "items": [{"identifier": "wan", "status": "up"}]
        },
        "/api/interfaces/assignment/get": {
            "assignments": {"wan": "vtnet0", "lan": "vtnet1"}
        },
        "/api/interfaces/vlan_settings/get": {
            "vlan": {
                "vlan": {
                    "uuid-1": {
                        "if": {"vtnet1": 1},
                        "tag": "40",
                        "pcp": {"0": 1},
                        "proto": {"802.1q": 1},
                        "descr": "VLAN40_SERVERS",
                        "vlanif": "vlan04",
                     }
                 }
             }
        },
    }


@pytest.fixture
def requested_paths() -> list[str]:
    return []


@pytest.fixture
def opnsense_client(
    api_responses: dict[str, dict[str, object]],
    requested_paths: list[str],
) -> OPNsenseClient:
    """Create an OPNsense client backed by a mock HTTP transport."""

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)

        response_data = api_responses.get(request.url.path)

        if response_data is None:
            return httpx.Response(404, json={"error": "Not found"})

        return httpx.Response(200, json=response_data)

    config = OPNsenseConfig.model_validate({"endpoint": "https://opnsense.test"})

    return OPNsenseClient(
        config=config,
        api_key="test-key",
        api_secret="test-secret",
        transport=httpx.MockTransport(handler),
    )


def test_discover_returns_all_network_data(
    opnsense_client: OPNsenseClient,
) -> None:
    provider = OPNsenseNetworkProvider(opnsense_client)

    inventory = provider.discover()

    assert isinstance(inventory, OPNsenseNetworkInventory)
    assert inventory.interfaces_export == {
        "interfaces": [{"name": "wan", "device": "vtnet0"}]
    }
    assert inventory.interfaces_info == {
        "items": [{"identifier": "wan", "status": "up"}]
    }
    assert inventory.assignments == {
        "assignments": {"wan": "vtnet0", "lan": "vtnet1"}
    }
    assert inventory.vlans == {
    "vlan": {
        "vlan": {
            "uuid-1": {
                "if": {"vtnet1": 1},
                "tag": "40",
                "pcp": {"0": 1},
                "proto": {"802.1q": 1},
                "descr": "VLAN40_SERVERS",
                "vlanif": "vlan04",
            }
        }
    }
}

def test_discover_calls_only_expected_get_endpoints(
    opnsense_client: OPNsenseClient,
    requested_paths: list[str],
) -> None:
    provider = OPNsenseNetworkProvider(opnsense_client)

    provider.discover()

    assert requested_paths == [
        "/api/interfaces/overview/export",
        "/api/interfaces/overview/interfaces_info",
        "/api/interfaces/assignment/get",
        "/api/interfaces/vlan_settings/get",
    ]


def test_discover_propagates_api_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": "Forbidden"})

    client = OPNsenseClient(
        config=OPNsenseConfig.model_validate({"endpoint": "https://opnsense.test"}),
        api_key="test-key",
        api_secret="test-secret",
        transport=httpx.MockTransport(handler),
    )

    try:
        provider = OPNsenseNetworkProvider(client)

        with pytest.raises(OPNsenseAPIError):
            provider.discover()
    finally:
        client.close()


def test_discover_stops_after_first_failed_request(
    requested_paths: list[str],
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        return httpx.Response(403, json={"error": "Forbidden"})

    client = OPNsenseClient(
        config=OPNsenseConfig.model_validate({"endpoint": "https://opnsense.test"}),
        api_key="test-key",
        api_secret="test-secret",
        transport=httpx.MockTransport(handler),
    )

    try:
        provider = OPNsenseNetworkProvider(client)

        with pytest.raises(OPNsenseAPIError):
            provider.discover()

        assert requested_paths == ["/api/interfaces/overview/export"]
    finally:
        client.close()
