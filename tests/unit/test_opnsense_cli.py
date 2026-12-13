"""Tests for the OPNsense CLI commands."""

from pathlib import Path
from typing import Any

import yaml
from typer.testing import CliRunner

from titan.cli import main
from titan.modules.network.planner import VLANCreation, VLANCreationPlan
from titan.modules.network.provisioner import VLANProvisioningResult
from titan.modules.network.reconcile import (
    NetworkDrift,
    NetworkDriftReport,
)
from titan.providers.opnsense.client import (
    OPNsenseAPIError,
    OPNsenseConnectionError,
    OPNsenseError,
)
from titan.providers.opnsense.firewall import OPNsenseFirewallProvider

runner = CliRunner()
CONFIG = Path("config/titan.example.yaml")


class FakeOPNsenseClient:
    """Mock OPNsense client for CLI tests."""

    response: Any = {"status": "ok"}
    error: OPNsenseError | None = None
    requested_path: str | None = None
    requested_paths: list[str] = []
    requested_posts: list[tuple[str, dict[str, Any] | None]] = []
    get_responses: dict[str, Any] = {}
    post_responses: dict[str, Any] = {}

    def __init__(self, **kwargs: Any) -> None:
        _ = kwargs

    def __enter__(self) -> "FakeOPNsenseClient":
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def get(self, path: str) -> Any:
        type(self).requested_path = path
        type(self).requested_paths.append(path)

        if self.error is not None:
            raise self.error

        return self.get_responses.get(path, self.response)

    def post(
        self,
        path: str,
        json_data: dict[str, Any] | None = None,
    ) -> Any:
        type(self).requested_posts.append((path, json_data))

        if self.error is not None:
            raise self.error

        return self.post_responses.get(path, self.response)


def set_credentials(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_OPNSENSE_API_KEY", "test-api-key")
    monkeypatch.setenv("TITAN_OPNSENSE_API_SECRET", "test-api-secret")


FIREWALL_UUID = "466771ee-44d3-43b6-98f3-595455689285"


def reset_firewall_fake() -> None:
    FakeOPNsenseClient.response = {"status": "ok"}
    FakeOPNsenseClient.error = None
    FakeOPNsenseClient.requested_path = None
    FakeOPNsenseClient.requested_paths = []
    FakeOPNsenseClient.requested_posts = []
    FakeOPNsenseClient.get_responses = {}
    FakeOPNsenseClient.post_responses = {}


def write_firewall_spec(tmp_path: Path) -> Path:
    spec_path = tmp_path / "firewall-rule.yaml"
    spec_path.write_text(
        yaml.safe_dump(
            {
                "description": "Allow administration HTTPS",
                "interface": "opt1",
                "action": "pass",
                "direction": "in",
                "ipprotocol": "inet",
                "protocol": "TCP",
                "source_net": "10.20.10.0/24",
                "destination_net": "10.20.40.10",
                "destination_port": "443",
                "sequence": 211,
            }
        ),
        encoding="utf-8",
    )
    return spec_path


def managed_firewall_inventory() -> dict[str, Any]:
    return {
        "total": 1,
        "rowCount": 1,
        "current": 1,
        "rows": [
            {
                "uuid": FIREWALL_UUID,
                "enabled": "1",
                "action": "pass",
                "interface": "opt1",
                "description": "[TITAN] Old administration rule",
                "is_automatic": False,
                "legacy": False,
            },
        ],
    }


def test_config_reports_ready_when_configuration_and_credentials_exist(
    monkeypatch,
) -> None:
    set_credentials(monkeypatch)

    result = runner.invoke(
        main.app,
        ["opnsense", "config", "--config", str(CONFIG)],
    )

    assert result.exit_code == 0
    assert "OPNsense configuration is ready" in result.output
    assert "https://change_me/" in result.output
    assert "API credentials: configured" in result.output
    assert "test-api-secret" not in result.output

def test_config_rejects_missing_opnsense_configuration(
    monkeypatch,
    tmp_path: Path,
) -> None:
    set_credentials(monkeypatch)

    raw_config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    raw_config.pop("opnsense", None)

    config_path = tmp_path / "titan.yaml"
    config_path.write_text(
        yaml.safe_dump(raw_config),
        encoding="utf-8",
    )

    result = runner.invoke(
        main.app,
        ["opnsense", "config", "--config", str(config_path)],
    )

    assert result.exit_code == 1
    assert "OPNsense configuration is missing" in result.output

def test_config_requires_credentials(monkeypatch) -> None:
    monkeypatch.delenv("TITAN_OPNSENSE_API_KEY", raising=False)
    monkeypatch.delenv("TITAN_OPNSENSE_API_SECRET", raising=False)

    result = runner.invoke(
        main.app,
        ["opnsense", "config", "--config", str(CONFIG)],
    )

    assert result.exit_code == 1
    assert "OPNsense API credentials are missing" in result.output


def test_config_rejects_invalid_yaml(tmp_path: Path) -> None:
    config_path = tmp_path / "invalid.yaml"
    config_path.write_text("opnsense: [invalid", encoding="utf-8")

    result = runner.invoke(
        main.app,
        ["opnsense", "config", "--config", str(config_path)],
    )

    assert result.exit_code == 1
    assert "Configuration validation failed" in result.output


def test_config_handles_missing_file(tmp_path: Path) -> None:
    config_path = tmp_path / "missing.yaml"

    result = runner.invoke(
        main.app,
        ["opnsense", "config", "--config", str(config_path)],
    )

    assert result.exit_code == 1
    assert "Configuration file not found" in result.output

def test_get_displays_json_response(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.response = {
        "status": "ok",
        "version": "test",
    }
    FakeOPNsenseClient.error = None
    FakeOPNsenseClient.requested_path = None

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        [
            "opnsense",
            "get",
            "core/firmware/status",
            "--config",
            str(CONFIG),
        ],
    )

    assert result.exit_code == 0
    assert "OPNsense API request successful" in result.output
    assert '"status": "ok"' in result.output
    assert FakeOPNsenseClient.requested_path == "core/firmware/status"


def test_get_requires_credentials(monkeypatch) -> None:
    monkeypatch.delenv("TITAN_OPNSENSE_API_KEY", raising=False)
    monkeypatch.delenv("TITAN_OPNSENSE_API_SECRET", raising=False)

    result = runner.invoke(
        main.app,
        [
            "opnsense",
            "get",
            "core/firmware/status",
            "--config",
            str(CONFIG),
        ],
    )

    assert result.exit_code == 1
    assert "OPNsense API credentials are missing" in result.output


def test_get_handles_api_error(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.error = OPNsenseAPIError(
        "OPNsense API returned HTTP 403."
    )

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        [
            "opnsense",
            "get",
            "core/firmware/status",
            "--config",
            str(CONFIG),
        ],
    )

    assert result.exit_code == 1
    assert "OPNsense API request failed" in result.output
    assert "HTTP 403" in result.output


def test_get_handles_connection_error(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.error = OPNsenseConnectionError(
        "Could not connect to the OPNsense API."
    )

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        [
            "opnsense",
            "get",
            "core/firmware/status",
            "--config",
            str(CONFIG),
        ],
    )

    assert result.exit_code == 1
    assert "OPNsense API request failed" in result.output
    assert "Could not connect" in result.output

def test_network_discover_displays_inventory(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.response = {"status": "ok"}
    FakeOPNsenseClient.error = None
    FakeOPNsenseClient.requested_paths = []

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "discover", "--config", str(CONFIG)],
    )

    assert result.exit_code == 0
    assert "OPNsense network discovery successful" in result.output
    assert "Read-only operation" in result.output
    assert "interfaces_export" in result.output
    assert "interfaces_info" in result.output
    assert "assignments" in result.output
    assert "vlans" in result.output
    assert len(FakeOPNsenseClient.requested_paths) == 4


def test_network_discover_rejects_missing_configuration(
    monkeypatch,
    tmp_path: Path,
) -> None:
    set_credentials(monkeypatch)

    raw_config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    raw_config.pop("opnsense", None)

    config_path = tmp_path / "titan.yaml"
    config_path.write_text(
        yaml.safe_dump(raw_config),
        encoding="utf-8",
    )

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "discover", "--config", str(config_path)],
    )

    assert result.exit_code == 1
    assert "OPNsense configuration is missing" in result.output


def test_network_discover_requires_credentials(monkeypatch) -> None:
    monkeypatch.delenv("TITAN_OPNSENSE_API_KEY", raising=False)
    monkeypatch.delenv("TITAN_OPNSENSE_API_SECRET", raising=False)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "discover", "--config", str(CONFIG)],
    )

    assert result.exit_code == 1
    assert "OPNsense API credentials are missing" in result.output


def test_network_discover_handles_api_error(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.error = OPNsenseAPIError(
        "OPNsense API returned HTTP 403."
    )
    FakeOPNsenseClient.requested_paths = []

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "discover", "--config", str(CONFIG)],
    )

    assert result.exit_code == 1
    assert "OPNsense network discovery failed" in result.output
    assert "HTTP 403" in result.output

def test_network_plan_displays_reconciliation_report(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.error = None
    FakeOPNsenseClient.requested_paths = []

    report = NetworkDriftReport(
        findings=(
            NetworkDrift(
                status="MATCH",
                subject="VLAN 10 (MANAGEMENT)",
                message="Tag, parent, subnet and gateway match on vlan01.",
            ),
            NetworkDrift(
                status="MISSING",
                subject="VLAN 50 (DMZ)",
                message="VLAN tag 50 is not present on OPNsense.",
            ),
            NetworkDrift(
                status="WARNING",
                subject="LAN network conflict",
                message="LAN overlaps with the desired VPN subnet.",
            ),
        )
    )

    class FakeNetworkProvider:
        def __init__(self, client: Any) -> None:
            _ = client

        def discover(self) -> Any:
            return {"test": "inventory"}

    def fake_reconcile(network: Any, inventory: Any) -> NetworkDriftReport:
        _ = network, inventory
        return report

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)
    monkeypatch.setattr(
        main,
        "OPNsenseNetworkProvider",
        FakeNetworkProvider,
    )
    monkeypatch.setattr(main, "reconcile_network", fake_reconcile)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "plan", "--config", str(CONFIG)],
    )

    assert result.exit_code == 0
    assert "TITAN" in result.output
    assert "Network reconciliation" in result.output
    assert "VLAN 10 (MANAGEMENT)" in result.output
    assert "VLAN 50 (DMZ)" in result.output
    assert "LAN network conflict" in result.output
    assert "Matching: 1" in result.output
    assert "Missing: 1" in result.output
    assert "Warnings: 1" in result.output
    assert "Read-only operation" in result.output


def test_network_plan_rejects_missing_configuration(
    monkeypatch,
    tmp_path: Path,
) -> None:
    set_credentials(monkeypatch)

    raw_config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    raw_config.pop("opnsense", None)

    config_path = tmp_path / "titan.yaml"
    config_path.write_text(
        yaml.safe_dump(raw_config),
        encoding="utf-8",
    )

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "plan", "--config", str(config_path)],
    )

    assert result.exit_code == 1
    assert "OPNsense configuration is missing" in result.output


def test_network_plan_requires_credentials(monkeypatch) -> None:
    monkeypatch.delenv("TITAN_OPNSENSE_API_KEY", raising=False)
    monkeypatch.delenv("TITAN_OPNSENSE_API_SECRET", raising=False)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "plan", "--config", str(CONFIG)],
    )

    assert result.exit_code == 1
    assert "OPNsense API credentials are missing" in result.output


def test_network_plan_handles_api_error(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.error = OPNsenseAPIError(
        "OPNsense API returned HTTP 403."
    )

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "plan", "--config", str(CONFIG)],
    )

    assert result.exit_code == 1
    assert "OPNsense network planning failed" in result.output
    assert "HTTP 403" in result.output

    FakeOPNsenseClient.error = None


def test_network_plan_vlans_displays_creation_plan(monkeypatch) -> None:
    set_credentials(monkeypatch)

    class FakeProvider:
        def __init__(self, client) -> None:
            self.client = client

        def discover(self):
            return object()

    expected_plan = VLANCreationPlan(
        creations=(
            VLANCreation(
                tag=50,
                parent_interface="vtnet1",
                pcp=0,
                proto="802.1q",
                description="VLAN50_DMZ",
                device="vlan05",
            ),
            VLANCreation(
                tag=60,
                parent_interface="vtnet1",
                pcp=0,
                proto="802.1q",
                description="VLAN60_MONITORING",
                device="vlan06",
            ),
        )
    )

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)
    monkeypatch.setattr(main, "OPNsenseNetworkProvider", FakeProvider)
    monkeypatch.setattr(
        main,
        "build_vlan_creation_plan",
        lambda config, inventory: expected_plan,
    )

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "plan-vlans", "--config", str(CONFIG)],
    )

    assert result.exit_code == 0
    assert "OPNsense VLAN Creation Plan" in result.output
    assert "Read-only operation" in result.output
    assert "VLAN50_DMZ" in result.output
    assert "VLAN60_MONITORING" in result.output
    assert "vlan05" in result.output
    assert "VLANs to create: 2" in result.output
    assert "No VLANs have been created or applied" in result.output


def test_network_plan_vlans_requires_credentials(monkeypatch) -> None:
    monkeypatch.delenv("TITAN_OPNSENSE_API_KEY", raising=False)
    monkeypatch.delenv("TITAN_OPNSENSE_API_SECRET", raising=False)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "plan-vlans", "--config", str(CONFIG)],
    )

    assert result.exit_code == 1
    assert "OPNsense API credentials are missing" in result.output


def make_expected_vlan_plan() -> VLANCreationPlan:
    return VLANCreationPlan(
        creations=(
            VLANCreation(
                tag=50,
                parent_interface="vtnet1",
                pcp=0,
                proto="802.1q",
                description="VLAN50_DMZ",
                device="vlan05",
            ),
            VLANCreation(
                tag=60,
                parent_interface="vtnet1",
                pcp=0,
                proto="802.1q",
                description="VLAN60_MONITORING",
                device="vlan06",
            ),
        )
    )


def install_fake_vlan_dependencies(monkeypatch, expected_plan):
    class FakeProvider:
        def __init__(self, client) -> None:
            self.client = client

        def discover(self):
            return object()

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)
    monkeypatch.setattr(main, "OPNsenseNetworkProvider", FakeProvider)
    monkeypatch.setattr(
        main,
        "build_vlan_creation_plan",
        lambda config, inventory: expected_plan,
    )


def test_create_vlans_defaults_to_dry_run(monkeypatch) -> None:
    set_credentials(monkeypatch)
    expected_plan = make_expected_vlan_plan()
    install_fake_vlan_dependencies(monkeypatch, expected_plan)

    class ForbiddenProvisioner:
        def __init__(self, *args, **kwargs) -> None:
            raise AssertionError("Provisioner must not run in dry-run mode")

    monkeypatch.setattr(main, "VLANProvisioner", ForbiddenProvisioner)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "create-vlans", "--config", str(CONFIG)],
    )

    assert result.exit_code == 0
    assert "VLANs to create: 2" in result.output
    assert "Dry-run mode" in result.output
    assert "no changes were made" in result.output

def test_create_vlans_apply_after_confirmation(monkeypatch) -> None:
    set_credentials(monkeypatch)
    expected_plan = make_expected_vlan_plan()
    install_fake_vlan_dependencies(monkeypatch, expected_plan)

    calls: list[tuple[Any, Any]] = []

    class FakeProvisioner:
        def __init__(self, client, provider) -> None:
            self.client = client
            self.provider = provider

        def provision(self, config, plan):
            calls.append((config, plan))
            return VLANProvisioningResult(
                created=(50, 60),
                already_present=(),
            )

    monkeypatch.setattr(main, "VLANProvisioner", FakeProvisioner)
    monkeypatch.setattr(main.typer, "confirm", lambda *args, **kwargs: True)

    result = runner.invoke(
        main.app,
        [
            "opnsense",
            "network",
            "create-vlans",
            "--config",
            str(CONFIG),
            "--apply",
        ],
    )

    assert result.exit_code == 0
    assert len(calls) == 1
    assert "VLAN provisioning completed" in result.output
    assert "Created: [50, 60]" in result.output


def test_create_vlans_refuses_without_confirmation(monkeypatch) -> None:
    set_credentials(monkeypatch)
    expected_plan = make_expected_vlan_plan()
    install_fake_vlan_dependencies(monkeypatch, expected_plan)

    class ForbiddenProvisioner:
        def __init__(self, *args, **kwargs) -> None:
            raise AssertionError("Provisioner must not run after refusal")

    monkeypatch.setattr(main, "VLANProvisioner", ForbiddenProvisioner)
    monkeypatch.setattr(main.typer, "confirm", lambda *args, **kwargs: False)

    result = runner.invoke(
        main.app,
        [
            "opnsense",
            "network",
            "create-vlans",
            "--config",
            str(CONFIG),
            "--apply",
        ],
    )

    assert result.exit_code == 0
    assert "Operation cancelled" in result.output
    assert "No changes were made" in result.output


def test_create_vlans_requires_credentials(monkeypatch) -> None:
    monkeypatch.delenv("TITAN_OPNSENSE_API_KEY", raising=False)
    monkeypatch.delenv("TITAN_OPNSENSE_API_SECRET", raising=False)

    result = runner.invoke(
        main.app,
        ["opnsense", "network", "create-vlans", "--config", str(CONFIG)],
    )

    assert result.exit_code == 1
    assert "OPNsense API credentials are missing" in result.output

def test_firewall_discover_displays_inventory(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.requested_paths = []
    FakeOPNsenseClient.error = None
    FakeOPNsenseClient.response = {
        "total": 2,
        "rowCount": 2,
        "current": 1,
        "rows": [
            {
                "uuid": "466771ee-44d3-43b6-98f3-595455689285",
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
                "is_automatic": False,
                "legacy": False,
            },
            {
                "uuid": "02f4bab031b57d1e30553ce08e0ec131",
                "enabled": "1",
                "action": "block",
                "interface": None,
                "direction": "in",
                "ipprotocol": "inet",
                "protocol": "",
                "source_net": None,
                "destination_net": None,
                "destination_port": None,
                "sort_order": "000001.1000001",
                "description": "Automatic system rule",
                "is_automatic": True,
                "legacy": True,
            },
        ],
    }

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        ["opnsense", "firewall", "discover", "--config", str(CONFIG)],
    )

    assert result.exit_code == 0
    assert "Firewall discovery successful" in result.output
    assert "Read-only operation" in result.output
    assert "Total API rules" in result.output
    assert "Allow IT admin to Proxmox GUI" in result.output
    assert "Automatic" in result.output
    assert "Non-automatic" in result.output

    assert FakeOPNsenseClient.requested_paths == [
        OPNsenseFirewallProvider.SEARCH_RULE_PATH,
    ]


def test_firewall_discover_preserves_unclassified_rules(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.requested_paths = []
    FakeOPNsenseClient.error = None
    FakeOPNsenseClient.response = {
        "total": 1,
        "rowCount": 1,
        "current": 1,
        "rows": [
            {
                "uuid": "02f4bab031b57d1e30553ce08e0ec131",
                "enabled": "1",
                "action": "block",
                "is_automatic": None,
                "legacy": None,
            },
        ],
    }

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        ["opnsense", "firewall", "discover", "--config", str(CONFIG)],
    )

    assert result.exit_code == 0
    assert "Unclassified" in result.output
    assert "Non-automatic" not in result.output


def test_firewall_discover_handles_api_error(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.requested_paths = []
    FakeOPNsenseClient.error = OPNsenseAPIError("HTTP 403")

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        ["opnsense", "firewall", "discover", "--config", str(CONFIG)],
    )

    assert result.exit_code == 1
    assert "OPNsense firewall discovery failed" in result.output


def test_firewall_discover_warns_on_incomplete_inventory(monkeypatch) -> None:
    set_credentials(monkeypatch)

    FakeOPNsenseClient.requested_paths = []
    FakeOPNsenseClient.error = None
    FakeOPNsenseClient.response = {
        "total": 2,
        "rowCount": 1,
        "current": 1,
        "rows": [
            {
                "uuid": "466771ee-44d3-43b6-98f3-595455689285",
                "enabled": "1",
                "action": "pass",
                "description": "Test firewall rule",
                "is_automatic": False,
            },
        ],
    }

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        ["opnsense", "firewall", "discover", "--config", str(CONFIG)],
    )

    assert result.exit_code == 0
    output = " ".join(result.output.split())

    assert "WARNING" in output
    assert "may be incomplete" in output
    assert "No pagination is currently implemented" in output
    assert "Actually returned" in output
    assert "API rowCount" in output
    assert FakeOPNsenseClient.requested_paths == [
        OPNsenseFirewallProvider.SEARCH_RULE_PATH,
    ]


def test_firewall_create_dry_run_does_not_connect(
    tmp_path: Path,
    monkeypatch,
) -> None:
    spec_path = write_firewall_spec(tmp_path)
    reset_firewall_fake()

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        [
            "opnsense", "firewall", "create",
            "--spec", str(spec_path),
        ],
    )

    assert result.exit_code == 0
    assert "Dry-run mode" in result.output
    assert FakeOPNsenseClient.requested_paths == []
    assert FakeOPNsenseClient.requested_posts == []


def test_firewall_create_applies_and_verifies_rule(
    tmp_path: Path,
    monkeypatch,
) -> None:
    set_credentials(monkeypatch)
    spec_path = write_firewall_spec(tmp_path)
    reset_firewall_fake()

    FakeOPNsenseClient.post_responses = {
        OPNsenseFirewallProvider.ADD_RULE_PATH: {
            "result": "saved",
            "uuid": FIREWALL_UUID,
        },
    }
    FakeOPNsenseClient.get_responses = {
        f"{OPNsenseFirewallProvider.GET_RULE_PATH}/{FIREWALL_UUID}": {
            "rule": {
                "description": "[TITAN] Allow administration HTTPS",
            },
        },
    }

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        [
            "opnsense", "firewall", "create",
            "--spec", str(spec_path),
            "--config", str(CONFIG),
            "--apply",
        ],
        input="y\n",
    )

    assert result.exit_code == 0, result.output
    assert "created and verified" in result.output
    assert FIREWALL_UUID in result.output
    assert len(FakeOPNsenseClient.requested_posts) == 1
    assert FakeOPNsenseClient.requested_posts[0][0] == (
        OPNsenseFirewallProvider.ADD_RULE_PATH
    )
    assert FakeOPNsenseClient.requested_paths == [
        f"{OPNsenseFirewallProvider.GET_RULE_PATH}/{FIREWALL_UUID}",
    ]


def test_firewall_update_applies_only_managed_rule(
    tmp_path: Path,
    monkeypatch,
) -> None:
    set_credentials(monkeypatch)
    spec_path = write_firewall_spec(tmp_path)
    reset_firewall_fake()

    FakeOPNsenseClient.get_responses = {
        OPNsenseFirewallProvider.SEARCH_RULE_PATH: managed_firewall_inventory(),
        f"{OPNsenseFirewallProvider.GET_RULE_PATH}/{FIREWALL_UUID}": {
            "rule": {
                "description": "[TITAN] Allow administration HTTPS",
            },
        },
    }
    FakeOPNsenseClient.post_responses = {
        f"{OPNsenseFirewallProvider.SET_RULE_PATH}/{FIREWALL_UUID}": {
            "result": "saved",
        },
    }

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        [
            "opnsense", "firewall", "update", FIREWALL_UUID,
            "--spec", str(spec_path),
            "--config", str(CONFIG),
            "--apply",
        ],
        input="y\n",
    )

    assert result.exit_code == 0, result.output
    assert "updated and verified" in result.output
    assert FakeOPNsenseClient.requested_paths == [
        OPNsenseFirewallProvider.SEARCH_RULE_PATH,
        f"{OPNsenseFirewallProvider.GET_RULE_PATH}/{FIREWALL_UUID}",
    ]
    assert len(FakeOPNsenseClient.requested_posts) == 1
    assert FakeOPNsenseClient.requested_posts[0][0] == (
        f"{OPNsenseFirewallProvider.SET_RULE_PATH}/{FIREWALL_UUID}"
    )


def test_firewall_delete_applies_only_managed_rule(
    monkeypatch,
) -> None:
    set_credentials(monkeypatch)
    reset_firewall_fake()

    FakeOPNsenseClient.response = managed_firewall_inventory()
    FakeOPNsenseClient.post_responses = {
        f"{OPNsenseFirewallProvider.DELETE_RULE_PATH}/{FIREWALL_UUID}": {
            "result": "deleted",
        },
    }

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        [
            "opnsense", "firewall", "delete", FIREWALL_UUID,
            "--config", str(CONFIG),
            "--apply",
        ],
        input="y\n",
    )

    assert result.exit_code == 0, result.output
    assert "Firewall rule deleted" in result.output
    assert FakeOPNsenseClient.requested_paths == [
        OPNsenseFirewallProvider.SEARCH_RULE_PATH,
    ]
    assert FakeOPNsenseClient.requested_posts == [
        (
            f"{OPNsenseFirewallProvider.DELETE_RULE_PATH}/{FIREWALL_UUID}",
            {},
        ),
    ]


def test_firewall_apply_requires_confirmation(
    monkeypatch,
) -> None:
    set_credentials(monkeypatch)
    reset_firewall_fake()

    monkeypatch.setattr(main, "OPNsenseClient", FakeOPNsenseClient)

    result = runner.invoke(
        main.app,
        [
            "opnsense", "firewall", "apply",
            "--config", str(CONFIG),
            "--apply",
        ],
        input="n\n",
    )

    assert result.exit_code == 0
    assert "Operation cancelled" in result.output
    assert FakeOPNsenseClient.requested_posts == []
    assert FakeOPNsenseClient.requested_paths == []
