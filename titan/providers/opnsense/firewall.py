"""OPNsense firewall discovery and rule management."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from titan.modules.network.firewall import OPNsenseFirewallRuleSpec
from titan.providers.opnsense.client import OPNsenseClient


@dataclass(frozen=True)
class OPNsenseFirewallRule:
    """Normalized firewall rule with its complete original API payload."""

    uuid: str
    enabled: str | None
    action: str | None
    interface: str | None
    direction: str | None
    ipprotocol: str | None
    protocol: str | None
    source_net: str | None
    destination_net: str | None
    destination_port: str | None
    sort_order: str | None
    description: str | None
    legacy: bool | None
    is_automatic: bool | None
    raw: dict[str, Any]

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> OPNsenseFirewallRule:
        """Build a normalized rule without discarding unknown API fields."""
        uuid = data.get("uuid")
        if not isinstance(uuid, str) or not uuid:
            raise ValueError("Firewall rule has no valid UUID")

        def optional_string(key: str) -> str | None:
            value = data.get(key)
            return value if isinstance(value, str) else None

        def optional_bool(key: str) -> bool | None:
            value = data.get(key)
            return value if isinstance(value, bool) else None

        return cls(
            uuid=uuid,
            enabled=optional_string("enabled"),
            action=optional_string("action"),
            interface=optional_string("interface"),
            direction=optional_string("direction"),
            ipprotocol=optional_string("ipprotocol"),
            protocol=optional_string("protocol"),
            source_net=optional_string("source_net"),
            destination_net=optional_string("destination_net"),
            destination_port=optional_string("destination_port"),
            sort_order=optional_string("sort_order"),
            description=optional_string("description"),
            legacy=optional_bool("legacy"),
            is_automatic=optional_bool("is_automatic"),
            raw=dict(data),
        )

@dataclass(frozen=True)
class OPNsenseFirewallRuleForm:
    """Validated raw form returned by the OPNsense get_rule endpoint."""

    raw: dict[str, Any]

    @classmethod
    def from_api(cls, response: Any) -> OPNsenseFirewallRuleForm:
        """Validate and preserve the complete OPNsense rule form."""
        if not isinstance(response, dict):
            raise ValueError("Invalid OPNsense firewall rule response")

        rule = response.get("rule")
        if not isinstance(rule, dict) or not rule:
            raise ValueError("OPNsense firewall rule form is missing or empty")

        for field, value in rule.items():
            if not isinstance(field, str) or not field:
                raise ValueError("Invalid field name in firewall rule form")

            if not isinstance(value, (str, int, float, bool, list, dict)):
                raise ValueError(f"Unsupported value in firewall rule field: {field}")

            if isinstance(value, dict):
                for option, details in value.items():
                    if not isinstance(option, str) or not isinstance(details, dict):
                        continue

                    if "selected" not in details:
                        continue

                    selected = details["selected"]
                    if isinstance(selected, bool) or selected not in (0, 1):
                        raise ValueError(
                            f"Invalid selection state in firewall field: {field}"
                        )

        return cls(raw=dict(rule))

    def selected_values(self) -> dict[str, tuple[str, ...]]:
        """Extract selected option keys without modifying the original form."""
        selections: dict[str, tuple[str, ...]] = {}

        for field, value in self.raw.items():
            if not isinstance(value, dict):
                continue

            selected = tuple(
                option
                for option, details in value.items()
                if isinstance(details, dict) and details.get("selected") == 1
            )

            if any(
                isinstance(details, dict) and "selected" in details
                for details in value.values()
            ):
                selections[field] = selected

        return selections

@dataclass(frozen=True)
class OPNsenseFirewallInventory:
    """Firewall rules returned by the OPNsense search endpoint."""

    total: int
    row_count: int
    current: int
    rules: tuple[OPNsenseFirewallRule, ...]

    @property
    def is_complete(self) -> bool:
        """Return whether this response appears to contain the full inventory."""
        return self.current == 1 and len(self.rules) == self.total


class OPNsenseFirewallProvider:
    """Provider for OPNsense firewall discovery and rule management."""

    SEARCH_RULE_PATH = "firewall/filter/search_rule"
    GET_RULE_PATH = "firewall/filter/get_rule"
    ADD_RULE_PATH = "firewall/filter/add_rule"
    SET_RULE_PATH = "firewall/filter/set_rule"
    DELETE_RULE_PATH = "firewall/filter/del_rule"
    APPLY_PATH = "firewall/filter/apply"

    def __init__(self, client: OPNsenseClient) -> None:
        self._client = client

    @staticmethod
    def _validate_uuid(uuid: str) -> str:
        """Validate a rule identifier before using it in an API path."""
        if (
            not isinstance(uuid, str)
            or not uuid
            or any(not (char.isalnum() or char == "-") for char in uuid)
        ):
            raise ValueError("Invalid firewall rule UUID")

        return uuid

    def discover(self) -> OPNsenseFirewallInventory:
        """Retrieve the firewall rules returned by the OPNsense search endpoint."""
        response = self._client.get(self.SEARCH_RULE_PATH)

        if not isinstance(response, dict):
            raise ValueError("Invalid OPNsense firewall search response")

        rows = response.get("rows")
        if not isinstance(rows, list):
            raise ValueError("OPNsense firewall response has no valid rows list")

        rules: list[OPNsenseFirewallRule] = []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid firewall rule entry in API response")
            rules.append(OPNsenseFirewallRule.from_api(row))

        total = response.get("total")
        row_count = response.get("rowCount")
        current = response.get("current")

        if isinstance(total, bool) or not isinstance(total, int) or total < 0:
            raise ValueError("Invalid total in firewall response")

        if isinstance(row_count, bool) or not isinstance(row_count, int) or row_count < 0:
            raise ValueError("Invalid rowCount in firewall response")

        if isinstance(current, bool) or not isinstance(current, int) or current < 1:
            raise ValueError("Invalid current page in firewall response")

        if row_count != len(rules):
            raise ValueError(
                "Firewall response rowCount does not match the number of returned rows"
            )

        if total < len(rules):
            raise ValueError("Firewall response total is lower than returned rows")

        return OPNsenseFirewallInventory(
            total=total,
            row_count=row_count,
            current=current,
            rules=tuple(rules),
        )

    def get_rule(self, uuid: str) -> OPNsenseFirewallRuleForm:
        """Retrieve and validate one complete firewall rule form."""
        uuid = self._validate_uuid(uuid)
        response = self._client.get(f"{self.GET_RULE_PATH}/{uuid}")
        return OPNsenseFirewallRuleForm.from_api(response)


    def create_rule(self, spec: OPNsenseFirewallRuleSpec) -> str:
        """Create a TITAN-managed firewall rule and verify that OPNsense stored it."""
        description = (
            spec.description
            if spec.description.startswith("[TITAN] ")
            else f"[TITAN] {spec.description}"
        )

        payload = {
            "rule": {
                "enabled": "1" if spec.enabled else "0",
                "action": spec.action,
                "quick": "1" if spec.quick else "0",
                "interface": [spec.interface],
                "direction": spec.direction,
                "ipprotocol": spec.ipprotocol,
                "protocol": spec.protocol,
                "source_net": spec.source_net,
                "source_port": spec.source_port,
                "destination_net": spec.destination_net,
                "destination_port": spec.destination_port,
                "sequence": str(spec.sequence),
                "description": description,
            }
        }

        response = self._client.post(self.ADD_RULE_PATH, json_data=payload)

        if not isinstance(response, dict) or response.get("result") != "saved":
            raise ValueError("OPNsense did not confirm the firewall rule creation")

        uuid = response.get("uuid")
        if not isinstance(uuid, str) or not uuid.strip():
            raise ValueError("OPNsense did not return a valid firewall rule UUID")

        uuid = self._validate_uuid(uuid)

        created_rule = self.get_rule(uuid)
        if created_rule.raw.get("description") != description:
            raise ValueError("Firewall rule creation could not be verified")

        return uuid



    @staticmethod
    def _rule_payload(spec: OPNsenseFirewallRuleSpec) -> dict[str, Any]:
        """Build the supported OPNsense API payload from a validated spec."""
        description = (
            spec.description
            if spec.description.startswith("[TITAN] ")
            else f"[TITAN] {spec.description}"
        )

        return {
            "rule": {
                "enabled": "1" if spec.enabled else "0",
                "action": spec.action,
                "quick": "1" if spec.quick else "0",
                "interface": [spec.interface],
                "direction": spec.direction,
                "ipprotocol": spec.ipprotocol,
                "protocol": spec.protocol,
                "source_net": spec.source_net,
                "source_port": spec.source_port,
                "destination_net": spec.destination_net,
                "destination_port": spec.destination_port,
                "sequence": str(spec.sequence),
                "description": description,
            }
        }

    def _get_managed_rule(self, uuid: str) -> OPNsenseFirewallRule:
        """Find a complete, explicitly TITAN-managed, non-automatic rule."""
        uuid = self._validate_uuid(uuid)
        inventory = self.discover()

        if not inventory.is_complete:
            raise ValueError("Cannot modify firewall rules with an incomplete inventory")

        rule = next((item for item in inventory.rules if item.uuid == uuid), None)

        if rule is None:
            raise ValueError("Firewall rule not found in inventory")

        if rule.is_automatic is True or rule.legacy is True:
            raise ValueError("Automatic or legacy firewall rules are read-only")

        if not isinstance(rule.description, str) or not rule.description.startswith(
            "[TITAN] "
        ):
            raise ValueError("Firewall rule is not managed by TITAN")

        return rule

    def update_rule(self, uuid: str, spec: OPNsenseFirewallRuleSpec) -> None:
        """Update an existing TITAN-managed rule and verify the stored description."""
        uuid = self._validate_uuid(uuid)
        self._get_managed_rule(uuid)

        payload = self._rule_payload(spec)
        response = self._client.post(
            f"{self.SET_RULE_PATH}/{uuid}",
            json_data=payload,
        )

        if not isinstance(response, dict) or response.get("result") != "saved":
            raise ValueError("OPNsense did not confirm the firewall rule update")

        updated_rule = self.get_rule(uuid)
        expected_description = payload["rule"]["description"]

        if updated_rule.raw.get("description") != expected_description:
            raise ValueError("Firewall rule update could not be verified")

    def delete_rule(self, uuid: str) -> None:
        """Delete an existing TITAN-managed firewall rule."""
        uuid = self._validate_uuid(uuid)
        self._get_managed_rule(uuid)

        response = self._client.post(
            f"{self.DELETE_RULE_PATH}/{uuid}",
            json_data={},
        )

        if not isinstance(response, dict) or response.get("result") != "deleted":
            raise ValueError("OPNsense did not confirm the firewall rule deletion")

    def apply(self) -> None:
        """Apply pending firewall changes on OPNsense."""
        response = self._client.post(
            self.APPLY_PATH,
            json_data={},
        )

        if not isinstance(response, dict) or response.get("status") != "ok":
            raise ValueError("OPNsense did not confirm firewall changes application")