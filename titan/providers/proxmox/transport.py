
"""Shared HTTP transport for the Proxmox VE API."""

from __future__ import annotations

import ssl
from typing import Any

import httpx

from titan.core.config import ProxmoxConfig


class ProxmoxError(Exception):
    """Base exception for Proxmox operations."""


class ProxmoxConnectionError(ProxmoxError):
    """Raised when the Proxmox API cannot be reached."""


class ProxmoxTLSError(ProxmoxConnectionError):
    """Raised when TLS verification fails."""


class ProxmoxTimeoutError(ProxmoxConnectionError):
    """Raised when a Proxmox API request times out."""


class ProxmoxAPIError(ProxmoxError):
    """Raised when the Proxmox API returns an error or invalid response."""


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


class ProxmoxHTTPTransport:
    """Authenticated HTTP transport shared by Proxmox providers."""

    ALLOWED_METHODS = frozenset({"GET", "POST", "PUT"})

    def __init__(
        self,
        config: ProxmoxConfig,
        token_id: str,
        token_secret: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not token_id or not token_id.strip():
            raise ValueError("Proxmox token ID cannot be empty.")

        if not token_secret or not token_secret.strip():
            raise ValueError("Proxmox token secret cannot be empty.")

        if token_id != token_id.strip():
            raise ValueError("Proxmox token ID cannot contain surrounding whitespace.")

        if token_secret != token_secret.strip():
            raise ValueError("Proxmox token secret cannot contain surrounding whitespace.")

        if config.ca_cert is not None and not config.verify_ssl:
            raise ValueError("A custom CA certificate requires TLS verification.")

        verify: bool | ssl.SSLContext = config.verify_ssl

        if config.ca_cert is not None:
            verify = ssl.create_default_context(cafile=str(config.ca_cert))

        self._client = httpx.Client(
            base_url=f"{str(config.endpoint).rstrip('/')}/api2/json",
            headers={
                "Authorization": f"PVEAPIToken={token_id}={token_secret}",
                "Accept": "application/json",
            },
            verify=verify,
            timeout=timeout,
            transport=transport,
        )


    def request(
        self,
        method: str,
        path: str,
        data: dict[str, Any] | None = None,
    ) -> Any:
        """Execute an API request and return its data payload."""
        method = method.upper()

        if method not in self.ALLOWED_METHODS:
            raise ValueError(f"Unsupported Proxmox HTTP method: {method}")

        try:
            response = self._client.request(
                method,
                path,
                data=data,
            )
            response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            try:
                error_payload = exc.response.json()
            except ValueError:
                error_payload = {}

            details = ""

            if isinstance(error_payload, dict):
                message = error_payload.get("message")
                errors = error_payload.get("errors")

                if message:
                    details += f" Message: {message}"

                if isinstance(errors, dict):
                    details += f" Field errors: {errors}"

            raise ProxmoxAPIError(
                f"Proxmox API returned HTTP {exc.response.status_code}."
                f"{details}"
            ) from exc

        except httpx.TimeoutException as exc:
            raise ProxmoxTimeoutError(
                "Proxmox API request timed out."
            ) from exc

        except httpx.ConnectError as exc:
            if _is_tls_error(exc):
                raise ProxmoxTLSError(
                    "TLS verification failed when connecting to Proxmox."
                ) from exc

            raise ProxmoxConnectionError(
                "Could not connect to the Proxmox API."
            ) from exc

        except httpx.RequestError as exc:
            raise ProxmoxConnectionError(
                "Proxmox API request failed."
            ) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProxmoxAPIError(
                "Proxmox API returned invalid JSON."
            ) from exc

        if not isinstance(payload, dict) or "data" not in payload:
            raise ProxmoxAPIError(
                "Proxmox API returned an unexpected response."
            )

        return payload["data"]


    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> ProxmoxHTTPTransport:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
