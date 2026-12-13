"""Tests for firewall rule specifications."""

import pytest
from pydantic import ValidationError

from titan.modules.network.firewall import OPNsenseFirewallRuleSpec


def make_spec(**overrides: str) -> OPNsenseFirewallRuleSpec:
    values = {
        "description": "Allow administration",
        "interface": "opt1",
        "source_net": "10.20.10.0/24",
        "protocol": "TCP",
        "destination_net": "192.168.1.70/32",
    }
    values.update(overrides)
    return OPNsenseFirewallRuleSpec.model_validate(values)


def test_firewall_rule_spec_accepts_valid_rule() -> None:
    spec = make_spec()

    assert spec.description == "Allow administration"
    assert spec.source_net == "10.20.10.0/24"
    assert spec.protocol == "TCP"
    assert spec.destination_net == "192.168.1.70/32"


@pytest.mark.parametrize(
    "field",
    ["description", "source_net", "protocol", "destination_net"],
)
def test_firewall_rule_spec_rejects_empty_fields(field: str) -> None:
    with pytest.raises(ValidationError):
        make_spec(**{field: "   "})


def test_firewall_rule_spec_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        make_spec(unknown_field="unexpected")


def test_firewall_rule_spec_is_immutable() -> None:
    spec = make_spec()

    with pytest.raises(ValidationError):
        spec.description = "Modified"  # type: ignore[misc]

@pytest.mark.parametrize(
    "field,value",
    [
        ("source_net", "not a valid alias!"),
        ("destination_net", "10.20.999.0/24"),
        ("protocol", "INVALID"),
        ("destination_port", "70000"),
        ("destination_port", "80:70000"),
        ("destination_port", "80:90:100"),
    ],
)
def test_firewall_rule_spec_rejects_invalid_values(
    field: str,
    value: str,
) -> None:
    with pytest.raises(ValidationError):
        make_spec(**{field: value})


def test_firewall_rule_spec_accepts_any_and_port_range() -> None:
    spec = make_spec(
        source_net="any",
        destination_net="WEB_SERVERS",
        destination_port="8000:8100",
    )

    assert spec.source_net == "any"
    assert spec.destination_net == "WEB_SERVERS"
    assert spec.destination_port == "8000:8100"