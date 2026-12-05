
"""Read-only HTTP client for the Proxmox VE API."""

import ssl as ssl
from typing import Any

import httpx

from titan.core.config import ProxmoxConfig
from titan.providers.proxmox.transport import (
    ProxmoxAPIError,
    ProxmoxConnectionError,
    ProxmoxError,
    ProxmoxHTTPTransport,
    ProxmoxTimeoutError,
    ProxmoxTLSError,
)


class ProxmoxClient:
    """Read-only client for querying the Proxmox VE API."""

    def __init__(
        self,
        config: ProxmoxConfig,
        token_id: str,
        token_secret: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._transport = ProxmoxHTTPTransport(
            config=config,
            token_id=token_id,
            token_secret=token_secret,
            timeout=timeout,
            transport=transport,
        )

    def _get(self, path: str) -> Any:
        """Execute a read-only GET request."""
        return self._transport.request("GET", path)

    def get_version(self) -> dict[str, Any]:
        """Retrieve the Proxmox VE API version."""
        data = self._get("/version")

        if not isinstance(data, dict):
            raise ProxmoxAPIError("Unexpected Proxmox version response.")

        return data

    def get_nodes(self) -> list[dict[str, Any]]:
        """Retrieve the cluster nodes."""
        data = self._get("/nodes")

        if not isinstance(data, list):
            raise ProxmoxAPIError("Unexpected Proxmox nodes response.")

        return data

    def get_cluster_resources(self) -> list[dict[str, Any]]:
        """Retrieve the cluster resource inventory."""
        data = self._get("/cluster/resources")

        if not isinstance(data, list):
            raise ProxmoxAPIError("Unexpected cluster resources response.")

        return data

    def close(self) -> None:
        """Close the underlying HTTP transport."""
        self._transport.close()

    def __enter__(self) -> "ProxmoxClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


# Preserve the public exception imports from this module.
__all__ = [
    "ProxmoxAPIError",
    "ProxmoxClient",
    "ProxmoxConnectionError",
    "ProxmoxError",
    "ProxmoxTimeoutError",
    "ProxmoxTLSError",
]
