"""HTTP client for the OPNsense API."""

from typing import Any

import httpx

from titan.core.config import OPNsenseConfig
from titan.providers.opnsense.transport import (
    OPNsenseAPIError,
    OPNsenseConnectionError,
    OPNsenseError,
    OPNsenseHTTPTransport,
    OPNsenseTimeoutError,
    OPNsenseTLSError,
)


class OPNsenseClient:
    """Client for querying and managing the OPNsense API."""

    def __init__(
        self,
        config: OPNsenseConfig,
        api_key: str,
        api_secret: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._transport = OPNsenseHTTPTransport(
            config=config,
            api_key=api_key,
            api_secret=api_secret,
            timeout=timeout,
            transport=transport,
        )

    def get(self, path: str) -> Any:
        """Execute a GET request."""
        return self._transport.request("GET", path)

    def post(
        self,
        path: str,
        json_data: dict[str, Any] | None = None,
    ) -> Any:
        """Execute a POST request with an optional JSON payload."""
        return self._transport.request("POST", path, json_data=json_data)

    def close(self) -> None:
        """Close the underlying HTTP transport."""
        self._transport.close()

    def __enter__(self) -> "OPNsenseClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


__all__ = [
    "OPNsenseAPIError",
    "OPNsenseClient",
    "OPNsenseConnectionError",
    "OPNsenseError",
    "OPNsenseTimeoutError",
    "OPNsenseTLSError",
]
