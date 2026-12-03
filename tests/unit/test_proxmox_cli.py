"""Tests for the Proxmox CLI commands."""

from typer.testing import CliRunner

from titan.cli import main
from titan.providers.proxmox.client import ProxmoxAPIError

runner = CliRunner()
CONFIG = "config/titan.example.yaml"


def test_status_requires_credentials(monkeypatch) -> None:
    monkeypatch.delenv("TITAN_PROXMOX_TOKEN_ID", raising=False)
    monkeypatch.delenv("TITAN_PROXMOX_TOKEN_SECRET", raising=False)

    result = runner.invoke(
        main.app,
        ["proxmox", "status", "--config", CONFIG],
    )

    assert result.exit_code == 1
    assert "credentials are missing" in result.output


def test_status_displays_cluster_information(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_ID", "test@pve!automation")
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_SECRET", "test-secret")

    class FakeProxmoxClient:
        def __init__(self, **kwargs) -> None:
            assert kwargs["token_id"] == "test@pve!automation"
            assert kwargs["token_secret"] == "test-secret"

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get_version(self):
            return {"version": "9.2"}

        def get_nodes(self):
            return [{"node": "CHANGE_ME", "status": "online"}]

    monkeypatch.setattr(main, "ProxmoxClient", FakeProxmoxClient)

    result = runner.invoke(
        main.app,
        ["proxmox", "status", "--config", CONFIG],
    )

    assert result.exit_code == 0
    assert "connection successful" in result.output
    assert "9.2" in result.output
    assert "CHANGE_ME" in result.output
    assert "online" in result.output
    assert "test-secret" not in result.output


def test_status_handles_api_errors(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_ID", "test@pve!automation")
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_SECRET", "test-secret")

    class FailingProxmoxClient:
        def __init__(self, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get_version(self):
            raise ProxmoxAPIError("Proxmox API returned HTTP 401")

    monkeypatch.setattr(main, "ProxmoxClient", FailingProxmoxClient)

    result = runner.invoke(
        main.app,
        ["proxmox", "status", "--config", CONFIG],
    )

    assert result.exit_code == 1
    assert "Proxmox connection failed" in result.output
    assert "HTTP 401" in result.output


def test_status_rejects_unknown_configured_node(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_ID", "test@pve!automation")
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_SECRET", "test-secret")

    class FakeProxmoxClient:
        def __init__(self, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get_version(self):
            return {"version": "9.2"}

        def get_nodes(self):
            return [{"node": "another-node", "status": "online"}]

    monkeypatch.setattr(main, "ProxmoxClient", FakeProxmoxClient)

    result = runner.invoke(
        main.app,
        ["proxmox", "status", "--config", CONFIG],
    )

    assert result.exit_code == 1
    assert "Configured Proxmox node not found in cluster" in result.output

def test_inventory_displays_all_resource_categories(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_ID", "test@pve!automation")
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_SECRET", "test-secret")

    class FakeProxmoxClient:
        def __init__(self, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get_cluster_resources(self):
            return [
                {"type": "node", "node": "pve", "status": "online"},
                {
                    "type": "qemu",
                    "vmid": 100,
                    "name": "debian-server",
                    "status": "running",
                },
                {
                    "type": "lxc",
                    "vmid": 200,
                    "name": "monitoring",
                    "status": "running",
                },
                {
                    "type": "storage",
                    "storage": "local-lvm",
                    "node": "pve",
                    "status": "available",
                },
            ]

    monkeypatch.setattr(main, "ProxmoxClient", FakeProxmoxClient)

    result = runner.invoke(
        main.app,
        ["proxmox", "inventory", "--config", CONFIG],
    )

    assert result.exit_code == 0
    assert "inventory retrieved successfully" in result.output
    assert "Total resources: 4" in result.output
    assert "Nodes" in result.output
    assert "pve" in result.output
    assert "Virtual machines" in result.output
    assert "debian-server" in result.output
    assert "Containers" in result.output
    assert "monitoring" in result.output
    assert "Storages" in result.output
    assert "local-lvm" in result.output
    assert "test-secret" not in result.output


def test_inventory_handles_empty_resources(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_ID", "test@pve!automation")
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_SECRET", "test-secret")

    class FakeProxmoxClient:
        def __init__(self, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get_cluster_resources(self):
            return []

    monkeypatch.setattr(main, "ProxmoxClient", FakeProxmoxClient)

    result = runner.invoke(
        main.app,
        ["proxmox", "inventory", "--config", CONFIG],
    )

    assert result.exit_code == 0
    assert "Total resources: 0" in result.output
    assert "No nodes found" in result.output
    assert "No virtual machines found" in result.output
    assert "No containers found" in result.output
    assert "No storages found" in result.output


def test_inventory_requires_credentials(monkeypatch) -> None:
    monkeypatch.delenv("TITAN_PROXMOX_TOKEN_ID", raising=False)
    monkeypatch.delenv("TITAN_PROXMOX_TOKEN_SECRET", raising=False)

    result = runner.invoke(
        main.app,
        ["proxmox", "inventory", "--config", CONFIG],
    )

    assert result.exit_code == 1
    assert "credentials are missing" in result.output


def test_inventory_handles_api_errors(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_ID", "test@pve!automation")
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_SECRET", "test-secret")

    class FailingProxmoxClient:
        def __init__(self, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get_cluster_resources(self):
            raise ProxmoxAPIError("Proxmox API returned HTTP 401")

    monkeypatch.setattr(main, "ProxmoxClient", FailingProxmoxClient)

    result = runner.invoke(
        main.app,
        ["proxmox", "inventory", "--config", CONFIG],
    )

    assert result.exit_code == 1
    assert "Proxmox inventory failed" in result.output
    assert "HTTP 401" in result.output

def test_inventory_displays_unknown_resource_types(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_ID", "test@pve!automation")
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_SECRET", "test-secret")

    class FakeProxmoxClient:
        def __init__(self, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get_cluster_resources(self):
            return [
                {
                    "type": "node",
                    "node": "pve",
                    "status": "online",
                },
                {
                    "type": "unknown-resource",
                    "vmid": 300,
                    "name": "future-resource",
                    "node": "pve",
                    "status": "available",
                },
            ]

    monkeypatch.setattr(main, "ProxmoxClient", FakeProxmoxClient)

    result = runner.invoke(
        main.app,
        ["proxmox", "inventory", "--config", CONFIG],
    )

    assert result.exit_code == 0
    assert "Total resources: 2" in result.output
    assert "Other resources" in result.output
    assert "unknown-resource" in result.output
    assert "future-resource" in result.output
