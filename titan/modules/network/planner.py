
"""Build a local VLAN creation plan from TITAN config and OPNsense inventory."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from titan.core.config import NetworkConfig
from titan.providers.opnsense.network import OPNsenseNetworkInventory


@dataclass(frozen=True)
class VLANCreation:
    """Description of a VLAN to create on OPNsense."""

    tag: int
    parent_interface: str
    pcp: int
    proto: str
    description: str
    device: str


@dataclass(frozen=True)
class VLANCreationPlan:
    """Local plan containing VLANs missing from OPNsense."""

    creations: tuple[VLANCreation, ...]

    @property
    def is_empty(self) -> bool:
        """Return whether no VLAN creation is required."""
        return not self.creations


def _extract_vlan_records(payload: Any) -> list[Mapping[str, Any]]:
    """Extract VLAN records from the OPNsense VLAN inventory response."""
    if not isinstance(payload, Mapping):
        raise ValueError("Invalid OPNsense VLAN inventory: expected an object")

    try:
        records = payload["vlan"]["vlan"]
    except (KeyError, TypeError) as exc:
        raise ValueError("Invalid OPNsense VLAN inventory structure") from exc

    if isinstance(records, Mapping):
        values = list(records.values())
    elif isinstance(records, list):
        values = records
    else:
        raise ValueError("Invalid OPNsense VLAN records: expected an object or list")

    if not all(isinstance(record, Mapping) for record in values):
        raise ValueError("Invalid OPNsense VLAN record")

    return values

def _selected_option(value: Any, field: str, tag: int) -> str:
    """Extract exactly one selected option from an OPNsense field."""
    if not isinstance(value, Mapping):
        raise ValueError(
            f"Invalid VLAN {field} for tag {tag}: expected selected option mapping"
        )

    selected: list[str] = []

    for key, option in value.items():
        if isinstance(option, Mapping):
            if "selected" not in option:
                raise ValueError(
                    f"Invalid VLAN {field} for tag {tag}: "
                    f"missing selection marker for option {key!r}"
                )
            marker = option["selected"]
        else:
            marker = option

        if isinstance(marker, bool):
            is_selected = marker
        elif isinstance(marker, int) and marker in {0, 1}:
            is_selected = marker == 1
        elif isinstance(marker, str) and marker.lower() in {
            "0",
            "1",
            "true",
            "false",
        }:
            is_selected = marker.lower() in {"1", "true"}
        else:
            raise ValueError(
                f"Invalid VLAN {field} for tag {tag}: "
                f"invalid selection marker for option {key!r}"
            )

        if is_selected:
            selected.append(str(key))

    if len(selected) != 1:
        raise ValueError(
            f"Invalid VLAN {field} for tag {tag}: expected exactly one selected option"
        )

    return selected[0]

def _resolve_automatic_vlan_protocol(
    device: str,
    tag: int,
    parent: str,
    pcp: int,
    interfaces_info: Any,
) -> str:
    """Resolve an Automatic VLAN protocol from its effective interface state."""
    if not isinstance(interfaces_info, Mapping):
        raise ValueError(
            f"Cannot resolve Automatic protocol for VLAN {tag}: "
            "invalid interfaces_info structure"
        )

    rows = interfaces_info.get("rows")

    if not isinstance(rows, list):
        raise ValueError(
            f"Cannot resolve Automatic protocol for VLAN {tag}: "
            "interfaces_info.rows is missing or invalid"
        )

    matches = [
        row
        for row in rows
        if isinstance(row, Mapping) and row.get("device") == device
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Cannot resolve Automatic protocol for VLAN {tag}: "
            f"expected exactly one effective interface for {device}, "
            f"found {len(matches)}"
        )

    effective_vlan = matches[0].get("vlan")

    if not isinstance(effective_vlan, Mapping):
        raise ValueError(
            f"Cannot resolve Automatic protocol for VLAN {tag}: "
            f"missing effective VLAN data for {device}"
        )

    raw_effective_tag = effective_vlan.get("tag")
    raw_effective_pcp = effective_vlan.get("pcp")
    effective_parent = effective_vlan.get("parent")
    effective_proto = effective_vlan.get("proto")

    if (
        isinstance(raw_effective_tag, bool)
        or not isinstance(raw_effective_tag, (str, int))
        or isinstance(raw_effective_pcp, bool)
        or not isinstance(raw_effective_pcp, (str, int))
    ):
        raise ValueError(
            f"Invalid effective VLAN tag or PCP for VLAN {tag} on {device}"
        )

    try:
        effective_tag = int(raw_effective_tag)
        effective_pcp = int(raw_effective_pcp)
    except ValueError as exc:
        raise ValueError(
            f"Invalid effective VLAN tag or PCP for VLAN {tag} on {device}"
        ) from exc

    if effective_tag != tag:
        raise ValueError(
            f"Effective VLAN tag mismatch for {device}: "
            f"expected {tag}, found {effective_tag}"
        )

    if effective_parent != parent:
        raise ValueError(
            f"Effective VLAN parent mismatch for {device}: "
            f"expected {parent}, found {effective_parent!r}"
        )

    if effective_pcp != pcp:
        raise ValueError(
            f"Effective VLAN PCP mismatch for {device}: "
            f"expected {pcp}, found {effective_pcp}"
        )

    if effective_proto not in {"802.1q", "802.1ad"}:
        raise ValueError(
            f"Unsupported effective VLAN protocol for tag {tag}: "
            f"{effective_proto!r}"
        )

    return effective_proto


def _parse_vlan_record(
    record: Mapping[str, Any],
    interfaces_info: Any,
) -> VLANCreation:
    """Validate and normalize one existing OPNsense VLAN record."""
    raw_tag = record.get("tag")

    if isinstance(raw_tag, bool) or not isinstance(raw_tag, (str, int)):
        raise ValueError(f"Invalid VLAN tag in OPNsense inventory: {raw_tag!r}")

    try:
        tag = int(raw_tag)
    except ValueError as exc:
        raise ValueError(
            f"Invalid VLAN tag in OPNsense inventory: {raw_tag!r}"
        ) from exc

    if not 1 <= tag <= 4094:
        raise ValueError(f"Invalid VLAN tag in OPNsense inventory: {tag}")

    parent = _selected_option(record.get("if"), "parent interface", tag)
    raw_pcp = _selected_option(record.get("pcp"), "PCP", tag)
    raw_proto = _selected_option(record.get("proto"), "protocol", tag)

    try:
        pcp = int(raw_pcp)
    except ValueError as exc:
        raise ValueError(f"Invalid VLAN PCP for tag {tag}: {raw_pcp!r}") from exc

    if not 0 <= pcp <= 7:
        raise ValueError(f"Invalid VLAN PCP for tag {tag}: {pcp}")

    description = record.get("descr")
    device = record.get("vlanif")

    if not isinstance(description, str) or not description.strip():
        raise ValueError(f"Invalid VLAN description for tag {tag}")

    if not isinstance(device, str) or not device.strip():
        raise ValueError(f"Invalid VLAN device name for tag {tag}")

    if raw_proto == "":
        proto = _resolve_automatic_vlan_protocol(
            device=device,
            tag=tag,
            parent=parent,
            pcp=pcp,
            interfaces_info=interfaces_info,
        )
    elif raw_proto in {"802.1q", "802.1ad"}:
        proto = raw_proto
    else:
        raise ValueError(
            f"Unsupported VLAN protocol for tag {tag}: {raw_proto!r}"
        )

    return VLANCreation(
        tag=tag,
        parent_interface=parent,
        pcp=pcp,
        proto=proto,
        description=description,
        device=device,
    )

def parse_vlan_inventory(
    inventory: OPNsenseNetworkInventory,
) -> tuple[VLANCreation, ...]:
    """Validate and normalize the complete OPNsense VLAN inventory."""
    records = _extract_vlan_records(inventory.vlans)

    existing_by_tag: dict[int, VLANCreation] = {}
    used_devices: set[str] = set()

    for record in records:
        existing = _parse_vlan_record(record, inventory.interfaces_info)

        if existing.tag in existing_by_tag:
            raise ValueError(
                f"Duplicate VLAN tag in OPNsense inventory: {existing.tag}"
            )

        if existing.device in used_devices:
            raise ValueError(
                f"Duplicate VLAN device in OPNsense inventory: {existing.device}"
            )

        existing_by_tag[existing.tag] = existing
        used_devices.add(existing.device)

    return tuple(existing_by_tag.values())

def _matches_expected_vlan(
    existing: VLANCreation,
    expected: VLANCreation,
) -> bool:
    """Check whether an existing VLAN matches the desired configuration."""
    return (
        existing.tag == expected.tag
        and existing.parent_interface == expected.parent_interface
        and existing.pcp == expected.pcp
        and existing.proto == expected.proto
        and existing.description == expected.description
    )



def resolve_vlan_parent_interface(
    config: NetworkConfig,
    inventory: OPNsenseNetworkInventory,
    parent_interface: str | None = None,
) -> str:
    """Resolve and validate the physical parent used for VLAN provisioning."""
    if parent_interface is not None:
        if not isinstance(parent_interface, str) or not parent_interface.strip():
            raise ValueError("VLAN parent interface cannot be empty")
        parent_interface = parent_interface.strip()

    configured_parent = config.parent_interface

    if parent_interface and configured_parent and parent_interface != configured_parent:
        raise ValueError(
            f"Conflicting VLAN parent configuration: "
            f"argument={parent_interface}, config={configured_parent}"
        )

    requested_parent = parent_interface or configured_parent
    existing_vlans = parse_vlan_inventory(inventory)
    detected_parents = {vlan.parent_interface for vlan in existing_vlans}

    if len(detected_parents) > 1:
        raise ValueError(
            "Cannot resolve VLAN parent: existing VLANs use multiple "
            f"parent interfaces: {sorted(detected_parents)}"
        )

    detected_parent = next(iter(detected_parents), None) if detected_parents else None

    if (
        requested_parent is not None
        and detected_parent is not None
        and requested_parent != detected_parent
        and len(detected_parents) == 1
    ):
        raise ValueError(
            f"Configured VLAN parent {requested_parent} conflicts with "
            f"existing VLAN parent {detected_parent}"
        )

    selected_parent = requested_parent or detected_parent

    if selected_parent is None:
        raise ValueError(
            "Cannot determine the VLAN parent interface: no existing VLAN "
            "provides a parent and network.parent_interface is not configured."
        )

    payload = inventory.interfaces_info
    if not isinstance(payload, Mapping):
        raise ValueError("Cannot validate VLAN parent: invalid interfaces_info")

    rows = payload.get("rows")
    if not isinstance(rows, list):
        raise ValueError(
            "Cannot validate VLAN parent: interfaces_info.rows is missing or invalid"
        )

    matches = [
        row
        for row in rows
        if isinstance(row, Mapping) and row.get("device") == selected_parent
    ]

    if len(matches) != 1:
        raise ValueError(
            f"VLAN parent interface {selected_parent} must appear exactly once "
            f"in interfaces_info; found {len(matches)}"
        )

    parent_row = matches[0]

    if isinstance(parent_row.get("vlan"), Mapping):
        raise ValueError(
            f"VLAN parent interface {selected_parent} is itself a VLAN interface"
        )

    enabled = parent_row.get("enabled")
    if enabled is False or enabled == 0 or (
        isinstance(enabled, str) and enabled.lower() in {"0", "false", "no"}
    ):
        raise ValueError(f"VLAN parent interface {selected_parent} is disabled")

    status = parent_row.get("status")
    if isinstance(status, str) and status.lower() in {"down", "disabled", "inactive"}:
        raise ValueError(
            f"VLAN parent interface {selected_parent} is not operational "
            f"(status={status})"
        )

    return selected_parent


def build_vlan_creation_plan(
    config: NetworkConfig,
    inventory: OPNsenseNetworkInventory,
    parent_interface: str | None = None,
) -> VLANCreationPlan:
    """Build a VLAN creation plan without changing OPNsense."""
    parent_interface = resolve_vlan_parent_interface(
        config,
        inventory,
        parent_interface,
    )
    existing_vlans = parse_vlan_inventory(inventory)
    existing_by_tag = {
        vlan.tag: vlan
        for vlan in existing_vlans
    }
    used_devices = {
        vlan.device
        for vlan in existing_vlans
    }

    creations: list[VLANCreation] = []
    next_device_number = 1

    for vlan in sorted(config.vlans, key=lambda item: item.id):
        normalized_name = re.sub(
            r"[^A-Z0-9]+",
            "_",
            vlan.name.upper(),
        ).strip("_")

        expected = VLANCreation(
            tag=vlan.id,
            parent_interface=parent_interface,
            pcp=0,
            proto="802.1q",
            description=f"VLAN{vlan.id}_{normalized_name}",
            device="",
        )
        existing_vlan = existing_by_tag.get(vlan.id)

        if existing_vlan is not None:
            if not _matches_expected_vlan(existing_vlan, expected):
                raise ValueError(
                    f"Existing VLAN {vlan.id} conflicts with TITAN configuration: "
                    f"expected parent={expected.parent_interface}, "
                    f"pcp={expected.pcp}, proto={expected.proto}, "
                    f"description={expected.description}; "
                    f"found parent={existing_vlan.parent_interface}, "
                    f"pcp={existing_vlan.pcp}, proto={existing_vlan.proto}, "
                    f"description={existing_vlan.description}"
                )

            continue

        while True:
            device = f"vlan{next_device_number:02d}"
            next_device_number += 1

            if device not in used_devices:
                break

        used_devices.add(device)

        creations.append(
            VLANCreation(
                tag=expected.tag,
                parent_interface=expected.parent_interface,
                pcp=expected.pcp,
                proto=expected.proto,
                description=expected.description,
                device=device,
            )
        )

    return VLANCreationPlan(creations=tuple(creations))


def build_vlan_payload(creation: VLANCreation) -> dict[str, dict[str, str]]:
    """Build and validate the JSON payload for an OPNsense VLAN creation."""
    if isinstance(creation.tag, bool) or not isinstance(creation.tag, int):
        raise ValueError(f"Invalid VLAN tag: {creation.tag!r}")

    if not 1 <= creation.tag <= 4094:
        raise ValueError(f"Invalid VLAN tag: {creation.tag}")

    if not isinstance(creation.parent_interface, str) or not creation.parent_interface.strip():
        raise ValueError("VLAN parent interface cannot be empty")

    if isinstance(creation.pcp, bool) or not isinstance(creation.pcp, int):
        raise ValueError(f"Invalid VLAN PCP value: {creation.pcp!r}")

    if not 0 <= creation.pcp <= 7:
        raise ValueError(f"Invalid VLAN PCP value: {creation.pcp}")

    if creation.proto not in {"802.1q", "802.1ad"}:
        raise ValueError(f"Unsupported VLAN protocol: {creation.proto}")

    if not isinstance(creation.description, str) or not creation.description.strip():
        raise ValueError("VLAN description cannot be empty")

    if not isinstance(creation.device, str) or not creation.device.strip():
        raise ValueError("VLAN device name cannot be empty")

    return {
        "vlan": {
            "if": creation.parent_interface,
            "tag": str(creation.tag),
            "pcp": str(creation.pcp),
            "proto": creation.proto,
            "descr": creation.description,
            "vlanif": creation.device,
        }
    }


__all__ = [
    "VLANCreation",
    "VLANCreationPlan",
    "build_vlan_creation_plan",
    "build_vlan_payload",
    "parse_vlan_inventory",
    "resolve_vlan_parent_interface",
]
