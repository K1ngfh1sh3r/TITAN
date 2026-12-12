"""Tests for the OPNsense firewall provider."""

from typing import Any

import httpx
import pytest

from titan.core.config import OPNsenseConfig
from titan.providers.opnsense.client import OPNsenseClient
from titan.providers.opnsense.firewall import (
    OPNsenseFirewallInventory,
    OPNsenseFirewallProvider,
    OPNsenseFirewallRule,
    OPNsenseFirewallRuleForm,
)


@pytest.fixture
def api_responses() -> dict[str, dict[str, Any]]:
    """Return representative OPNsense firewall API responses."""
    return {
        "/api/firewall/filter/search_rule": {
            "total": 2,
            "rowCount": 2,
            "current": 1,
            "rows": [
                {
                    "uuid": "rule-1",
                    "enabled": "1",
                    "action": "pass",
                    "interface": "opt1",
                    "direction": "in",
                    "ipprotocol": "inet",
                    "protocol": "TCP",
                    "source_net": "10.20.10.110/32",
                    "destination_net": "192.168.1.70/32",
                    "destination_port": "8006",
                    "sort_order": "400000.0000211",
                    "description": "Allow IT admin to Proxmox GUI",
                    "legacy": None,
                    "is_automatic": None,
                    "custom_field": "preserved",
                },
                {
                    "uuid": "rule-2",
                    "enabled": "0",
                    "action": "block",
                    "sort_order": "400000.0000311",
                    "description": "Disabled test rule",
                    "legacy": True,
                    "is_automatic": True,
                },
            ],
        },
        "/api/firewall/filter/get_rule/rule-1": {
            "rule": {
                "enabled": "1",
                "action": {
                    "pass": {"value": "Pass", "selected": 1},
                    "block": {"value": "Block", "selected": 0},
                },
                "interface": {
                    "opt1": {"value": "VLAN10_IT_ADMIN", "selected": 1},
                },
                "sequence": "211",
                "description": "Allow IT admin to Proxmox GUI",
            }
        },
    }


@pytest.fixture
def requested_paths() -> list[str]:
    return []


@pytest.fixture
def opnsense_client(
    api_responses: dict[str, dict[str, Any]],
    requested_paths: list[str],
) -> OPNsenseClient:
    """Create an OPNsense client backed by a mock HTTP transport."""

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        response_data = api_responses.get(request.url.path)

        if response_data is None:
            return httpx.Response(404, json={"error": "Not found"})

        return httpx.Response(200, json=response_data)

    config = OPNsenseConfig.model_validate(
        {"endpoint": "https://opnsense.test"}
    )

    return OPNsenseClient(
        config=config,
        api_key="test-key",
        api_secret="test-secret",
        transport=httpx.MockTransport(handler),
    )


def test_discover_returns_firewall_inventory(
    opnsense_client: OPNsenseClient,
) -> None:
    provider = OPNsenseFirewallProvider(opnsense_client)

    inventory = provider.discover()

    assert isinstance(inventory, OPNsenseFirewallInventory)
    assert inventory.total == 2
    assert inventory.row_count == 2
    assert inventory.current == 1
    assert len(inventory.rules) == 2

    first = inventory.rules[0]
    assert isinstance(first, OPNsenseFirewallRule)
    assert first.uuid == "rule-1"
    assert first.action == "pass"
    assert first.interface == "opt1"
    assert first.sort_order == "400000.0000211"
    assert first.legacy is None
    assert first.is_automatic is None
    assert first.raw["custom_field"] == "preserved"


def test_discover_preserves_automatic_rule_metadata(
    opnsense_client: OPNsenseClient,
) -> None:
    inventory = OPNsenseFirewallProvider(opnsense_client).discover()

    automatic_rule = inventory.rules[1]

    assert automatic_rule.legacy is True
    assert automatic_rule.is_automatic is True
    assert automatic_rule.enabled == "0"


def test_discover_rejects_invalid_rows(
    opnsense_client: OPNsenseClient,
) -> None:
    provider = OPNsenseFirewallProvider(opnsense_client)

    class InvalidClient:
        def get(self, path: str) -> dict[str, Any]:
            return {
                "total": 1,
                "rowCount": 1,
                "current": 1,
                "rows": [{"action": "pass"}],
            }

    provider = OPNsenseFirewallProvider(InvalidClient())  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="UUID"):
        provider.discover()



def test_provider_uses_only_search_endpoint(
    opnsense_client: OPNsenseClient,
    requested_paths: list[str],
) -> None:
    OPNsenseFirewallProvider(opnsense_client).discover()

    assert requested_paths == ["/api/firewall/filter/search_rule"]


def test_discover_marks_partial_inventory(
    api_responses: dict[str, dict[str, Any]],
    opnsense_client: OPNsenseClient,
) -> None:
    api_responses["/api/firewall/filter/search_rule"]["total"] = 3

    inventory = OPNsenseFirewallProvider(opnsense_client).discover()

    assert inventory.is_complete is False
    assert len(inventory.rules) == 2


def test_discover_marks_complete_inventory(
    opnsense_client: OPNsenseClient,
) -> None:
    inventory = OPNsenseFirewallProvider(opnsense_client).discover()

    assert inventory.is_complete is True


def test_discover_rejects_inconsistent_row_count(
    api_responses: dict[str, dict[str, Any]],
    opnsense_client: OPNsenseClient,
) -> None:
    api_responses["/api/firewall/filter/search_rule"]["rowCount"] = 1

    with pytest.raises(ValueError, match="rowCount"):
        OPNsenseFirewallProvider(opnsense_client).discover()

def test_get_rule_returns_validated_form(
    opnsense_client: OPNsenseClient,
    requested_paths: list[str],
) -> None:
    form = OPNsenseFirewallProvider(opnsense_client).get_rule("rule-1")

    assert isinstance(form, OPNsenseFirewallRuleForm)
    assert form.raw["enabled"] == "1"
    assert form.raw["sequence"] == "211"
    assert form.raw["description"] == "Allow IT admin to Proxmox GUI"

    assert form.selected_values() == {
        "action": ("pass",),
        "interface": ("opt1",),
    }

    assert requested_paths == ["/api/firewall/filter/get_rule/rule-1"]


def test_firewall_rule_form_preserves_unselected_options() -> None:
    form = OPNsenseFirewallRuleForm.from_api(
        {
            "rule": {
                "action": {
                    "pass": {"value": "Pass", "selected": 1},
                    "block": {"value": "Block", "selected": 0},
                },
                "icmptype": {
                    "any": {"value": "Any", "selected": 0},
                },
                "enabled": "1",
                "categories": [],
            }
        }
    )

    assert form.selected_values() == {
        "action": ("pass",),
        "icmptype": (),
    }
    assert form.raw["enabled"] == "1"
    assert form.raw["categories"] == []


@pytest.mark.parametrize(
    "response",
    [
        None,
        [],
        {},
        {"rule": None},
        {"rule": {}},
        {"rule": {"action": {"pass": {"value": "Pass", "selected": 2}}}},
        {"rule": {"action": {"pass": {"value": "Pass", "selected": True}}}},
        {"rule": {"": "invalid"}},
        {"rule": {"unsupported": object()}},
    ],
)
def test_firewall_rule_form_rejects_invalid_response(
    response: Any,
) -> None:
    with pytest.raises(ValueError):
        OPNsenseFirewallRuleForm.from_api(response)


@pytest.mark.parametrize("uuid", ["", " ", "../rule-1", "rule/1", "rule\\1"])
def test_get_rule_rejects_invalid_uuid(
    opnsense_client: OPNsenseClient,
    requested_paths: list[str],
    uuid: str,
) -> None:
    with pytest.raises(ValueError, match="UUID"):
        OPNsenseFirewallProvider(opnsense_client).get_rule(uuid)

    assert requested_paths == []