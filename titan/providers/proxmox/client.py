"""Read-only HTTP client for the Proxmox VE API."""

import ssl
from typing import Any

import httpx

from titan.core.config import ProxmoxConfig


class ProxmoxError(Exception):
    """Base exception for Proxmox provider errors."""


class ProxmoxConnectionError(ProxmoxError):
    """Raised when Proxmox cannot be reached."""


class ProxmoxTLSError(ProxmoxConnectionError):
    """Raised when TLS verification or negotiation fails."""


class ProxmoxTimeoutError(ProxmoxConnectionError):
    """Raised when a Proxmox request times out."""


class ProxmoxAPIError(ProxmoxError):
    """Raised when Proxmox returns an invalid or unsuccessful response."""


def _is_tls_error(exc: BaseException) -> bool:
    """Check whether an exception chain contains an SSL error."""
    pending = [exc]
    visited: set[int] = set()

    while pending:
        current = pending.pop()

        if id(current) in visited:
            continue
        visited.add(id(current))

        if isinstance(current, ssl.SSLError):
            return True

        if current.__cause__ is not None:
            pending.append(current.__cause__)

        if current.__context__ is not None:
            pending.append(current.__context__)

    return False


class ProxmoxClient:
    """Minimal read-only client for the Proxmox VE REST API."""

    def __init__(
        self,
        config: ProxmoxConfig,
        token_id: str,
        token_secret: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if (
            not token_id
            or not token_secret
            or token_id != token_id.strip()
            or token_secret != token_secret.strip()
        ):
            raise ValueError(
                "Proxmox API token ID and secret must be non-empty "
                "and must not contain surrounding whitespace"
            )

        if config.ca_cert is not None and not config.verify_ssl:
            raise ValueError("A custom CA certificate requires TLS verification")

        verify: bool | ssl.SSLContext = config.verify_ssl

        if config.ca_cert is not None:
            try:
                verify = ssl.create_default_context(cafile=str(config.ca_cert))
            except (OSError, ssl.SSLError) as exc:
                raise ValueError("Could not load the Proxmox CA certificate") from exc

        endpoint = str(config.endpoint).rstrip("/")
        self._http = httpx.Client(
            base_url=f"{endpoint}/api2/json",
            headers={
                "Authorization": f"PVEAPIToken={token_id}={token_secret}",
                "Accept": "application/json",
            },
            verify=verify,
            timeout=timeout,
            transport=transport,
        )

    def _get(self, path: str) -> Any:
        """Perform a GET request and return the Proxmox data payload."""
        try:
            response = self._http.get(path)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ProxmoxAPIError(f"Proxmox API returned HTTP {exc.response.status_code}") from exc
        except httpx.TimeoutException as exc:
            raise ProxmoxTimeoutError("Proxmox request timed out") from exc
        except httpx.ConnectError as exc:
            if _is_tls_error(exc):
                raise ProxmoxTLSError(
                    "TLS verification or negotiation with Proxmox failed"
                ) from exc

            raise ProxmoxConnectionError("Could not establish a connection to Proxmox") from exc
        except httpx.RequestError as exc:
            raise ProxmoxConnectionError(f"Proxmox request failed: {type(exc).__name__}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProxmoxAPIError("Proxmox returned invalid JSON") from exc

        if not isinstance(payload, dict) or "data" not in payload:
            raise ProxmoxAPIError("Unexpected Proxmox API response format")

        return payload["data"]

    def get_version(self) -> dict[str, Any]:
        """Return Proxmox VE version information."""
        data = self._get("/version")
        if not isinstance(data, dict):
            raise ProxmoxAPIError("Unexpected version response")
        return data

    def get_nodes(self) -> list[dict[str, Any]]:
        """Return the list of Proxmox cluster nodes."""
        data = self._get("/nodes")
        if not isinstance(data, list):
            raise ProxmoxAPIError("Unexpected nodes response")
        return data

    def get_cluster_resources(self) -> list[dict[str, Any]]:
        """Return the resources available in the Proxmox cluster."""
        data = self._get("/cluster/resources")
        if not isinstance(data, list):
            raise ProxmoxAPIError("Unexpected cluster resources response")
        return data

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._http.close()

    def __enter__(self) -> "ProxmoxClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
