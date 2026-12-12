
"""Safely provision missing VLANs on OPNsense."""

from __future__ import annotations

from dataclasses import dataclass

from titan.core.config import NetworkConfig
from titan.modules.network.planner import (
    VLANCreation,
    VLANCreationPlan,
    build_vlan_creation_plan,
    build_vlan_payload,
    parse_vlan_inventory,
)
from titan.providers.opnsense.client import OPNsenseClient, OPNsenseError
from titan.providers.opnsense.network import (
    OPNsenseNetworkInventory,
    OPNsenseNetworkProvider,
)


@dataclass(frozen=True)
class VLANProvisioningResult:
    """Summary of VLANs successfully created or already present."""

    created: tuple[int, ...]
    already_present: tuple[int, ...]


class VLANProvisioningError(RuntimeError):
    """Raised when VLAN provisioning cannot safely continue."""


class VLANProvisioner:
    """Create missing VLANs and verify each creation against live inventory."""

    CREATE_ENDPOINT = "interfaces/vlan_settings/add_item"

    def __init__(
        self,
        client: OPNsenseClient,
        provider: OPNsenseNetworkProvider,
    ) -> None:
        self._client = client
        self._provider = provider

    @staticmethod
    def _find_vlan(
        inventory: tuple[VLANCreation, ...],
        tag: int,
    ) -> VLANCreation | None:
        """Find a normalized VLAN by tag."""
        return next((vlan for vlan in inventory if vlan.tag == tag), None)

    @staticmethod
    def _validate_inventory(
        config: NetworkConfig,
        inventory: OPNsenseNetworkInventory,
        parent_interface: str,
    ) -> tuple[tuple[VLANCreation, ...], VLANCreationPlan]:
        """Normalize inventory while preserving the original VLAN parent."""
        normalized = parse_vlan_inventory(inventory)
        plan = build_vlan_creation_plan(
            config,
            inventory,
            parent_interface=parent_interface,
        )
        return normalized, plan

    def provision(
        self,
        config: NetworkConfig,
        plan: VLANCreationPlan,
    ) -> VLANProvisioningResult:
        """Create planned VLANs sequentially and verify each one."""
        created: list[int] = []
        already_present: list[int] = []

        for creation in plan.creations:
            try:
                inventory = self._provider.discover()
            except OPNsenseError as exc:
                raise VLANProvisioningError(
                    f"Unable to refresh inventory before VLAN {creation.tag}."
                ) from exc

            try:
                normalized, refreshed_plan = self._validate_inventory(
                    config,
                    inventory,
                    creation.parent_interface,
                )
            except ValueError as exc:
                raise VLANProvisioningError(
                    f"VLAN {creation.tag} planning drift detected: "
                    "the refreshed inventory is invalid or an existing VLAN "
                    "does not match the requested configuration. "
                    "Provisioning stopped."
                ) from exc

            existing = self._find_vlan(normalized, creation.tag)

            if existing is not None:
                if existing == creation:
                    already_present.append(creation.tag)
                    continue

                raise VLANProvisioningError(
                    f"VLAN {creation.tag} already exists but does not "
                    "match the complete planned configuration, including "
                    "its device. Provisioning stopped."
                )

            refreshed_creation = next(
                (
                    item
                    for item in refreshed_plan.creations
                    if item.tag == creation.tag
                ),
                None,
            )

            if refreshed_creation != creation:
                raise VLANProvisioningError(
                    f"VLAN {creation.tag} planning drift detected. "
                    "Provisioning stopped."
                )

            try:
                self._client.post(
                    self.CREATE_ENDPOINT,
                    json_data=build_vlan_payload(creation),
                )
            except OPNsenseError as exc:
                # The request may have reached OPNsense even if the response failed.
                try:
                    updated_inventory = self._provider.discover()
                except OPNsenseError as discovery_exc:
                    raise VLANProvisioningError(
                        f"VLAN {creation.tag} creation request failed and "
                        "its final state could not be verified. "
                        f"Previously created VLANs: {created}."
                    ) from discovery_exc

                try:
                    updated, _ = self._validate_inventory(
                        config,
                        updated_inventory,
                        creation.parent_interface,
                    )
                except ValueError as validation_exc:
                    raise VLANProvisioningError(
                        f"VLAN {creation.tag} creation request failed and "
                        "the refreshed inventory is invalid. "
                        f"Previously created VLANs: {created}."
                    ) from validation_exc

                existing_after_error = self._find_vlan(
                    updated,
                    creation.tag,
                )

                if existing_after_error != creation:
                    raise VLANProvisioningError(
                        f"VLAN {creation.tag} creation failed verification. "
                        f"Previously created VLANs: {created}."
                    ) from exc

                created.append(creation.tag)
                continue

            try:
                updated_inventory = self._provider.discover()
            except OPNsenseError as exc:
                raise VLANProvisioningError(
                    f"VLAN {creation.tag} may have been created, but "
                    "post-creation verification failed. "
                    f"Previously verified VLANs: {created}."
                ) from exc

            try:
                updated, _ = self._validate_inventory(
                    config,
                    updated_inventory,
                    creation.parent_interface,
                )
            except ValueError as exc:
                raise VLANProvisioningError(
                    f"VLAN {creation.tag} was created, but the refreshed "
                    "inventory is invalid. Provisioning stopped."
                ) from exc

            existing_after_creation = self._find_vlan(
                updated,
                creation.tag,
            )

            if existing_after_creation != creation:
                raise VLANProvisioningError(
                    f"VLAN {creation.tag} was not found in the expected "
                    "configuration after creation. "
                    f"Previously verified VLANs: {created}."
                )

            created.append(creation.tag)

        return VLANProvisioningResult(
            created=tuple(created),
            already_present=tuple(already_present),
        )


__all__ = [
    "VLANProvisioner",
    "VLANProvisioningError",
    "VLANProvisioningResult",
]
