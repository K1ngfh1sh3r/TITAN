"""Read-only Proxmox preflight workflow."""

from typing import Any

from titan.orchestrator import (
    ExecutionContext,
    OrchestrationEngine,
    Step,
)
from titan.providers.proxmox.client import ProxmoxClient


def build_proxmox_preflight(
    client: ProxmoxClient,
    node_name: str,
) -> OrchestrationEngine:
    """Build a read-only workflow to validate Proxmox connectivity and node."""

    def connect(context: ExecutionContext) -> dict[str, Any]:
        return client.get_version()

    def inspect_cluster(context: ExecutionContext) -> list[dict[str, Any]]:
        return client.get_nodes()

    def validate_node(context: ExecutionContext) -> dict[str, Any]:
        nodes = context.outputs["inspect_cluster"]

        for node in nodes:
            if node.get("node") == node_name:
                return node

        raise ValueError(
            f"Configured Proxmox node not found in cluster: {node_name}"
        )

    return OrchestrationEngine(
        [
            Step("connect", connect),
            Step("inspect_cluster", inspect_cluster, depends_on=("connect",)),
            Step("validate_node", validate_node, depends_on=("inspect_cluster",)),
        ]
    )
