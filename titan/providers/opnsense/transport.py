
"""Shared HTTP transport for the OPNsense API."""

from __future__ import annotations

import ssl
from typing import Any
from urllib.parse import unquote

import httpx

from titan.core.config import OPNsenseConfig


class OPNsenseError(Exception):
    """Base exception for OPNsense operations."""


class OPNsenseConnectionError(OPNsenseError):
    """Raised when the OPNsense API cannot be reached."""


class OPNsenseTLSError(OPNsenseConnectionError):
    """Raised when TLS verification fails."""


class OPNsenseTimeoutError(OPNsenseConnectionError):
    """Raised when an OPNsense API request times out."""


class OPNsenseAPIError(OPNsenseError):
    """Raised when the OPNsense API returns an error or invalid response."""


def _is_tls_error(exc: BaseException) -> bool:
    """Check whether an exception chain contains an SSL error."""
    current: BaseException | None = exc
    visited: set[int] = set()

    while current is not None and id(current) not in visited:
        visited.add(id(current))

        if isinstance(current, ssl.SSLError):
            return True

        current = current.__cause__ or current.__context__

    return False


class OPNsenseHTTPTransport:
    """Authenticated HTTP transport for the OPNsense API."""

    ALLOWED_METHODS = frozenset({"GET", "POST"})

    def __init__(
        self,
        config: OPNsenseConfig,
        api_key: str,
        api_secret: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("OPNsense API key cannot be empty.")

        if not api_secret or not api_secret.strip():
            raise ValueError("OPNsense API secret cannot be empty.")

        if api_key != api_key.strip():
            raise ValueError("OPNsense API key cannot contain surrounding whitespace.")

        if api_secret != api_secret.strip():
            raise ValueError("OPNsense API secret cannot contain surrounding whitespace.")

        if config.ca_cert is not None and not config.verify_ssl:
            raise ValueError("A custom CA certificate requires TLS verification.")

        verify: bool | ssl.SSLContext = config.verify_ssl

        if config.ca_cert is not None:
            verify = ssl.create_default_context(cafile=str(config.ca_cert))

        self._client = httpx.Client(
            base_url=f"{str(config.endpoint).rstrip('/')}/api/",
            auth=(api_key, api_secret),
            headers={"Accept": "application/json"},
            verify=verify,
            timeout=timeout,
            transport=transport,
        )

    def request(
        self,
        method: str,
        path: str,
        json_data: dict[str, Any] | None = None,
    ) -> Any:
        """Execute an API request and return its decoded JSON response."""
        method = method.upper()

        if method not in self.ALLOWED_METHODS:
            raise ValueError(f"Unsupported OPNsense HTTP method: {method}")

        normalized_path = path.lstrip("/")
        decoded_path = unquote(normalized_path)

        if not normalized_path:
            raise ValueError("OPNsense API path cannot be empty.")

        if (
            "://" in decoded_path
            or "\\" in decoded_path
            or any(part in {".", ".."} for part in decoded_path.split("/"))
        ):
            raise ValueError(
                "OPNsense API path must be relative and cannot contain traversal."
            )

        try:
            response = self._client.request(
                method,
                normalized_path,
                json=json_data,
            )
            response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise OPNsenseAPIError(
                f"OPNsense API returned HTTP {exc.response.status_code}."
            ) from exc

        except httpx.TimeoutException as exc:
            raise OPNsenseTimeoutError(
                "OPNsense API request timed out."
            ) from exc

        except httpx.ConnectError as exc:
            if _is_tls_error(exc):
                raise OPNsenseTLSError(
                    "TLS verification failed when connecting to OPNsense."
                ) from exc

            raise OPNsenseConnectionError(
                "Could not connect to the OPNsense API."
            ) from exc

        except httpx.RequestError as exc:
            raise OPNsenseConnectionError(
                "OPNsense API request failed."
            ) from exc

        if response.status_code == 204 or not response.content:
            return None

        try:
            return response.json()
        except ValueError as exc:
            raise OPNsenseAPIError(
                "OPNsense API returned invalid JSON."
            ) from exc

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> OPNsenseHTTPTransport:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
