
"""Tests for TITAN configuration validation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from titan.core.config import TITANConfig, load_config

EXAMPLE_CONFIG = Path("config/titan.example.yaml")


def test_example_configuration_loads() -> None:
    config = load_config(EXAMPLE_CONFIG)

    assert config.project.name == "TITAN"
    assert config.proxmox.wan_bridge == "vmbr0"
    assert config.proxmox.vlan_bridge == "vmbr1"
    assert str(config.network.lan_subnet) == "10.20.1.0/24"
    assert str(config.network.wireguard_subnet) == "10.20.100.0/24"
    assert len(config.network.vlans) == 9


def test_vlan_ids_are_unique() -> None:
    with pytest.raises(ValidationError):
        TITANConfig.model_validate(
            {
                "project": {"name": "ARES"},
                "proxmox": {
                    "endpoint": "https://localhost:8006",
                    "node": "pve",
                    "storage": "local-lvm",
                },
                "network": {
                    "lan_subnet": "10.20.1.0/24",
                    "wireguard_subnet": "10.20.100.0/24",
                    "vlans": [
                        {
                            "id": 10,
                            "name": "MANAGEMENT",
                            "subnet": "10.20.10.0/24",
                            "purpose": "Administration",
                        },
                        {
                            "id": 10,
                            "name": "DEVELOPMENT",
                            "subnet": "10.20.20.0/24",
                            "purpose": "Development",
                        },
                    ],
                },
            }
        )


def test_unknown_configuration_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        TITANConfig.model_validate(
            {
                "project": {"name": "ARES"},
                "proxmox": {
                    "endpoint": "https://localhost:8006",
                    "node": "pve",
                    "storage": "local-lvm",
                    "unknown_option": True,
                },
                "network": {
                    "lan_subnet": "10.20.1.0/24",
                    "wireguard_subnet": "10.20.100.0/24",
                    "vlans": [],
                },
            }
        )


def test_ca_certificate_relative_path_is_resolved(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    cert_dir = config_dir / "certs"
    cert_dir.mkdir(parents=True)

    cert_file = cert_dir / "proxmox-ca.pem"
    cert_file.write_text("test certificate", encoding="utf-8")

    config_file = config_dir / "titan.yaml"
    config_file.write_text(
        """
project:
  name: TEST
  environment: lab
proxmox:
  endpoint: "https://localhost:8006"
  node: pve
  storage: local-lvm
  ca_cert: certs/proxmox-ca.pem
network:
  lan_subnet: 10.20.1.0/24
  wireguard_subnet: 10.20.100.0/24
  vlans:
    - id: 10
      name: MANAGEMENT
      subnet: 10.20.10.0/24
      purpose: Administration
""",
        encoding="utf-8",
    )

    config = load_config(config_file)

    assert config.proxmox.ca_cert == cert_file.resolve()


def test_ca_certificate_missing_file_is_rejected(tmp_path: Path) -> None:
    config_file = tmp_path / "titan.yaml"
    config_file.write_text(
        """
project:
  name: TEST
proxmox:
  endpoint: "https://localhost:8006"
  node: pve
  storage: local-lvm
  ca_cert: certs/missing.pem
network:
  lan_subnet: 10.20.1.0/24
  wireguard_subnet: 10.20.100.0/24
  vlans:
    - id: 10
      name: MANAGEMENT
      subnet: 10.20.10.0/24
      purpose: Administration
""",
        encoding="utf-8",
    )

    with pytest.raises(FileNotFoundError, match="CA certificate not found"):
        load_config(config_file)


def test_proxmox_http_endpoint_is_rejected() -> None:
    with pytest.raises(ValidationError, match="must use HTTPS"):
        TITANConfig.model_validate(
            {
                "project": {"name": "TITAN"},
                "proxmox": {
                    "endpoint": "http://localhost:8006",
                    "node": "pve",
                    "storage": "local-lvm",
                },
                "network": {
                    "lan_subnet": "10.20.1.0/24",
                    "wireguard_subnet": "10.20.100.0/24",
                    "vlans": [],
                },
            }
        )


def test_overlapping_vlan_subnets_are_rejected() -> None:
    with pytest.raises(ValidationError, match="VLAN subnets overlap"):
        TITANConfig.model_validate(
            {
                "project": {"name": "TITAN"},
                "proxmox": {
                    "endpoint": "https://localhost:8006",
                    "node": "pve",
                    "storage": "local-lvm",
                },
                "network": {
                    "lan_subnet": "10.20.1.0/24",
                    "wireguard_subnet": "10.20.100.0/24",
                    "vlans": [
                        {
                            "id": 10,
                            "name": "MANAGEMENT",
                            "subnet": "10.20.10.0/24",
                            "purpose": "Administration",
                        },
                        {
                            "id": 20,
                            "name": "DEVELOPMENT",
                            "subnet": "10.20.10.128/25",
                            "purpose": "Development",
                        },
                    ],
                },
            }
        )


def test_lan_and_wireguard_subnets_must_not_overlap() -> None:
    with pytest.raises(ValidationError, match="Network subnets overlap"):
        TITANConfig.model_validate(
            {
                "project": {"name": "TITAN"},
                "proxmox": {
                    "endpoint": "https://localhost:8006",
                    "node": "pve",
                    "storage": "local-lvm",
                },
                "network": {
                    "lan_subnet": "10.20.1.0/24",
                    "wireguard_subnet": "10.20.1.128/25",
                    "vlans": [],
                },
            }
        )


def test_duplicate_vlan_names_are_rejected() -> None:
    with pytest.raises(ValidationError, match="Duplicate VLAN names"):
        TITANConfig.model_validate(
            {
                "project": {"name": "TITAN"},
                "proxmox": {
                    "endpoint": "https://localhost:8006",
                    "node": "pve",
                    "storage": "local-lvm",
                },
                "network": {
                    "lan_subnet": "10.20.1.0/24",
                    "wireguard_subnet": "10.20.100.0/24",
                    "vlans": [
                        {
                            "id": 10,
                            "name": "MANAGEMENT",
                            "subnet": "10.20.10.0/24",
                            "purpose": "Administration",
                        },
                        {
                            "id": 20,
                            "name": "MANAGEMENT",
                            "subnet": "10.20.20.0/24",
                            "purpose": "Development",
                        },
                    ],
                },
            }
        )
