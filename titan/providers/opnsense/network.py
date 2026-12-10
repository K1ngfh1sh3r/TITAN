
"""Read-only network discovery for OPNsense."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from titan.providers.opnsense.client import OPNsenseClient


@dataclass(frozen=True)
class OPNsenseNetworkInventory:
    """Raw network information retrieved from OPNsense."""

    interfaces_export: Any
    interfaces_info: Any
    assignments: Any
    vlans: Any


class OPNsenseNetworkProvider:
    """Read-only provider for OPNsense network discovery."""

    INTERFACES_EXPORT_PATH = "interfaces/overview/export"
    INTERFACES_INFO_PATH = "interfaces/overview/interfaces_info"
    ASSIGNMENTS_PATH = "interfaces/assignment/get"
    VLANS_PATH = "interfaces/vlan_settings/get"

    def __init__(self, client: OPNsenseClient) -> None:
        self._client = client

    def discover(self) -> OPNsenseNetworkInventory:
        """Retrieve the network configuration without modifying OPNsense."""
        interfaces_export = self._client.get(self.INTERFACES_EXPORT_PATH)
        interfaces_info = self._client.get(self.INTERFACES_INFO_PATH)
        assignments = self._client.get(self.ASSIGNMENTS_PATH)
        vlans = self._client.get(self.VLANS_PATH)

        return OPNsenseNetworkInventory(
            interfaces_export=interfaces_export,
            interfaces_info=interfaces_info,
            assignments=assignments,
            vlans=vlans,
        )


__all__ = [
    "OPNsenseNetworkInventory",
    "OPNsenseNetworkProvider",
]
