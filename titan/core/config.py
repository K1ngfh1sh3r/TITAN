
"""TITAN configuration models and loader."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    IPvAnyNetwork,
    field_validator,
    model_validator,
)


class ProjectConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    environment: str = "lab"


class ProxmoxConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: AnyHttpUrl
    node: str
    storage: str
    wan_bridge: str = "vmbr0"
    vlan_bridge: str = "vmbr1"
    verify_ssl: bool = True
    ca_cert: Path | None = None

    @field_validator("endpoint")
    @classmethod
    def validate_https_endpoint(cls, endpoint: AnyHttpUrl) -> AnyHttpUrl:
        """Require HTTPS for Proxmox API communication."""
        if endpoint.scheme != "https":
            raise ValueError("Proxmox endpoint must use HTTPS")

        return endpoint


class OPNsenseConfig(BaseModel):
    """OPNsense API connection settings."""

    model_config = ConfigDict(extra="forbid")

    endpoint: AnyHttpUrl
    verify_ssl: bool = True
    ca_cert: Path | None = None

    @field_validator("endpoint")
    @classmethod
    def validate_https_endpoint(cls, endpoint: AnyHttpUrl) -> AnyHttpUrl:
        """Require HTTPS for OPNsense API communication."""
        if endpoint.scheme != "https":
            raise ValueError("OPNsense endpoint must use HTTPS")

        return endpoint


class VLANConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(ge=1, le=4094)
    name: str
    subnet: IPvAnyNetwork
    purpose: str


class NetworkConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_deny: bool = True
    lan_subnet: IPvAnyNetwork
    wireguard_subnet: IPvAnyNetwork
    parent_interface: str | None = None
    vlans: list[VLANConfig]

    @field_validator("parent_interface")
    @classmethod
    def validate_parent_interface(cls, value: str | None) -> str | None:
        """Normalize and validate an optional VLAN parent interface."""
        if value is None:
            return None

        normalized = value.strip()
        if not normalized:
            raise ValueError("VLAN parent interface cannot be empty")

        return normalized

    @field_validator("vlans")
    @classmethod
    def validate_unique_vlans(cls, vlans: list[VLANConfig]) -> list[VLANConfig]:
        """Validate VLAN IDs and names."""
        ids = [vlan.id for vlan in vlans]
        names = [vlan.name for vlan in vlans]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate VLAN IDs are not allowed")

        if len(names) != len(set(names)):
            raise ValueError("Duplicate VLAN names are not allowed")

        return vlans

    @model_validator(mode="after")
    def validate_network_separation(self) -> "NetworkConfig":
        """Reject overlapping LAN, WireGuard and VLAN networks."""
        networks: list[tuple[str, IPvAnyNetwork]] = [
            ("LAN", self.lan_subnet),
            ("WireGuard", self.wireguard_subnet),
        ]

        networks.extend(
            (f"VLAN {vlan.id} ({vlan.name})", vlan.subnet)
            for vlan in self.vlans
        )

        for index, (name, subnet) in enumerate(networks):
            for other_name, other_subnet in networks[index + 1 :]:
                if subnet.version != other_subnet.version:
                    continue

                if subnet.overlaps(other_subnet):
                    if name.startswith("VLAN") and other_name.startswith("VLAN"):
                        raise ValueError(
                            f"VLAN subnets overlap: {name} ({subnet}) "
                            f"and {other_name} ({other_subnet})"
                        )

                    raise ValueError(
                        f"Network subnets overlap: {name} ({subnet}) "
                        f"and {other_name} ({other_subnet})"
                    )

        return self


class TITANConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: ProjectConfig
    proxmox: ProxmoxConfig
    opnsense: OPNsenseConfig | None = None
    network: NetworkConfig


def load_config(path: Path) -> TITANConfig:
    """Load and validate a TITAN YAML configuration."""

    config_path = path.expanduser().resolve()

    if not config_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with config_path.open("r", encoding="utf-8") as config_file:
        raw_config: Any = yaml.safe_load(config_file)

    if not isinstance(raw_config, dict):
        raise ValueError("Configuration must contain a YAML mapping")

    proxmox_config = raw_config.get("proxmox")

    if isinstance(proxmox_config, dict):
        ca_cert = proxmox_config.get("ca_cert")

        if ca_cert is not None:
            cert_path = Path(ca_cert).expanduser()

            if not cert_path.is_absolute():
                cert_path = config_path.parent / cert_path

            cert_path = cert_path.resolve()

            if not cert_path.is_file():
                raise FileNotFoundError(
                    f"Proxmox CA certificate not found: {cert_path}"
                )

            proxmox_config["ca_cert"] = cert_path

    opnsense_config = raw_config.get("opnsense")

    if isinstance(opnsense_config, dict):
        ca_cert = opnsense_config.get("ca_cert")

        if ca_cert is not None:
            cert_path = Path(ca_cert).expanduser()

            if not cert_path.is_absolute():
                cert_path = config_path.parent / cert_path

            cert_path = cert_path.resolve()

            if not cert_path.is_file():
                raise FileNotFoundError(
                    f"OPNsense CA certificate not found: {cert_path}"
                )

            opnsense_config["ca_cert"] = cert_path

    return TITANConfig.model_validate(raw_config)
