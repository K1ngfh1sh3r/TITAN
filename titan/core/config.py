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


class VLANConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(ge=1, le=4094)
    name: str
    subnet: IPvAnyNetwork
    purpose: str


class NetworkConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_deny: bool = True
    vlans: list[VLANConfig]

    @field_validator("vlans")
    @classmethod
    def validate_unique_vlans(cls, vlans: list[VLANConfig]) -> list[VLANConfig]:
        """Validate VLAN IDs, names and subnet separation."""
        ids = [vlan.id for vlan in vlans]
        names = [vlan.name for vlan in vlans]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate VLAN IDs are not allowed")

        if len(names) != len(set(names)):
            raise ValueError("Duplicate VLAN names are not allowed")

        for index, vlan in enumerate(vlans):
            for other in vlans[index + 1 :]:
                if vlan.subnet.version == other.subnet.version and vlan.subnet.overlaps(
                    other.subnet
                ):
                    raise ValueError(
                        f"VLAN subnets overlap: "
                        f"{vlan.name} ({vlan.subnet}) and "
                        f"{other.name} ({other.subnet})"
                    )

        return vlans


class TITANConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: ProjectConfig
    proxmox: ProxmoxConfig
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
                raise FileNotFoundError(f"Proxmox CA certificate not found: {cert_path}")

            proxmox_config["ca_cert"] = cert_path

    return TITANConfig.model_validate(raw_config)
