"""Tests for the Proxmox preflight workflow."""

from typing import Any, cast

from titan.modules.virtualization.preflight import build_proxmox_preflight
from titan.orchestrator import StepStatus
from titan.providers.proxmox.client import ProxmoxClient


class FakeProxmoxClient:
    """Fake Proxmox client used by workflow tests."""

    def __init__(
        self,
        nodes: list[dict[str, Any]] | None = None,
        version_error: Exception | None = None,
    ) -> None:
        self.nodes = nodes if nodes is not None else []
        self.version_error = version_error
        self.calls: list[str] = []

    def get_version(self) -> dict[str, Any]:
        self.calls.append("get_version")

        if self.version_error is not None:
            raise self.version_error

        return {"version": "9.2"}

    def get_nodes(self) -> list[dict[str, Any]]:
        self.calls.append("get_nodes")
        return self.nodes


def test_preflight_executes_all_steps_successfully() -> None:
    client = FakeProxmoxClient(
        nodes=[{"node": "pve", "status": "online"}],
    )

    workflow = build_proxmox_preflight(
        client=cast(ProxmoxClient, client),
        node_name="pve",
    )

    report = workflow.run()

    assert report.succeeded
    assert client.calls == ["get_version", "get_nodes"]
    assert report.results["connect"].output == {"version": "9.2"}
    assert report.results["inspect_cluster"].output == [
        {"node": "pve", "status": "online"}
    ]
    assert report.results["validate_node"].output == {
        "node": "pve",
        "status": "online",
    }


def test_preflight_fails_when_configured_node_is_missing() -> None:
    client = FakeProxmoxClient(
        nodes=[{"node": "another-node", "status": "online"}],
    )

    workflow = build_proxmox_preflight(
        client=cast(ProxmoxClient, client),
        node_name="pve",
    )

    report = workflow.run()

    assert report.failed
    assert report.results["validate_node"].status == StepStatus.FAILED
    assert "Configured Proxmox node not found" in (
        report.results["validate_node"].error or ""
    )


def test_preflight_stops_after_connection_failure() -> None:
    client = FakeProxmoxClient(
        version_error=RuntimeError("Connection refused"),
    )

    workflow = build_proxmox_preflight(
        client=cast(ProxmoxClient, client),
        node_name="pve",
    )

    report = workflow.run()

    assert report.failed
    assert client.calls == ["get_version"]
    assert report.results["connect"].status == StepStatus.FAILED
    assert report.results["inspect_cluster"].status == StepStatus.SKIPPED
    assert report.results["validate_node"].status == StepStatus.SKIPPED
