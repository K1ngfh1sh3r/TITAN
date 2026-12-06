"""Tests for virtualization provisioning models."""

import pytest
from pydantic import ValidationError

from titan.modules.virtualization.models import VMProvisioningSpec


def make_spec(**overrides: object) -> VMProvisioningSpec:
    """Build a valid VM provisioning specification for tests."""
    values: dict[str, object] = {
        "vmid": 103,
        "name": "titan-test-vm",
        "template_vmid": 9000,
        "cores": 2,
        "memory_mb": 2048,
        "disk_gb": 20,
        "storage": "local-lvm",
        "bridge": "vmbr1",
        "vlan_id": 20,
        "ip_mode": "dhcp",
        "ciuser": "titanadmin",
        "ssh_public_key": (
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titanadmin"
        ),
    }
    values.update(overrides)
    return VMProvisioningSpec(**values)


def test_valid_spec_is_accepted() -> None:
    spec = make_spec()

    assert spec.vmid == 103
    assert spec.template_vmid == 9000
    assert spec.vlan_id == 20
    assert spec.ip_mode == "dhcp"
    assert spec.ip_address is None
    assert spec.gateway is None
    assert spec.ciuser == "titanadmin"
    assert spec.ssh_public_key.startswith("ssh-ed25519 ")


def test_template_cannot_be_target_vm() -> None:
    with pytest.raises(ValidationError, match="Target VMID"):
        make_spec(vmid=9000)


@pytest.mark.parametrize("vmid", [0, 99, -1])
def test_invalid_vmid_is_rejected(vmid: int) -> None:
    with pytest.raises(ValidationError):
        make_spec(vmid=vmid)


@pytest.mark.parametrize(
    "name",
    ["", "invalid name", "-invalid", "invalid_name"],
)
def test_invalid_vm_name_is_rejected(name: str) -> None:
    with pytest.raises(ValidationError):
        make_spec(name=name)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cores", 0),
        ("memory_mb", 128),
        ("disk_gb", 2),
        ("vlan_id", 4095),
    ],
)
def test_invalid_resources_are_rejected(
    field: str,
    value: int,
) -> None:
    with pytest.raises(ValidationError):
        make_spec(**{field: value})


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make_spec(unexpected_option=True)


def test_spec_is_immutable() -> None:
    spec = make_spec()

    with pytest.raises(ValidationError):
        spec.vmid = 201  # type: ignore[misc]


def test_dhcp_mode_is_default() -> None:
    spec = make_spec()

    assert spec.ip_mode == "dhcp"
    assert spec.ip_address is None
    assert spec.gateway is None


def test_valid_static_ipv4_configuration() -> None:
    spec = make_spec(
        ip_mode="static",
        ip_address="10.20.40.10/24",
        gateway="10.20.40.1",
        dns_servers=["10.20.40.2", "1.1.1.1"],
    )

    assert str(spec.ip_address) == "10.20.40.10/24"
    assert str(spec.gateway) == "10.20.40.1"
    assert len(spec.dns_servers) == 2


def test_valid_static_ipv6_configuration() -> None:
    spec = make_spec(
        ip_mode="static",
        ip_address="2001:db8::10/64",
        gateway="2001:db8::1",
    )

    assert str(spec.ip_address) == "2001:db8::10/64"
    assert str(spec.gateway) == "2001:db8::1"


def test_static_mode_requires_ip_address() -> None:
    with pytest.raises(ValidationError, match="requires an IP address"):
        make_spec(
            ip_mode="static",
            gateway="10.20.40.1",
        )


def test_static_mode_requires_gateway() -> None:
    with pytest.raises(ValidationError, match="requires a gateway"):
        make_spec(
            ip_mode="static",
            ip_address="10.20.40.10/24",
        )


def test_static_gateway_must_belong_to_subnet() -> None:
    with pytest.raises(ValidationError, match="must belong"):
        make_spec(
            ip_mode="static",
            ip_address="10.20.40.10/24",
            gateway="10.20.30.1",
        )


def test_static_gateway_must_use_same_ip_version() -> None:
    with pytest.raises(ValidationError, match="same IP version"):
        make_spec(
            ip_mode="static",
            ip_address="10.20.40.10/24",
            gateway="2001:db8::1",
        )


def test_static_gateway_cannot_equal_vm_ip() -> None:
    with pytest.raises(ValidationError, match="cannot be the same"):
        make_spec(
            ip_mode="static",
            ip_address="10.20.40.10/24",
            gateway="10.20.40.10",
        )


def test_dhcp_rejects_static_ip_address() -> None:
    with pytest.raises(ValidationError, match="DHCP mode"):
        make_spec(ip_address="10.20.20.10/24")


def test_dhcp_rejects_static_gateway() -> None:
    with pytest.raises(ValidationError, match="DHCP mode"):
        make_spec(gateway="10.20.20.1")


def test_dns_servers_are_optional() -> None:
    spec = make_spec()

    assert spec.dns_servers == []


def test_invalid_dns_address_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_spec(dns_servers=["not-an-ip"])


def test_valid_ssh_ed25519_key_is_accepted() -> None:
    key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titan"

    spec = make_spec(ssh_public_key=key)

    assert spec.ssh_public_key == key


@pytest.mark.parametrize(
    "key",
    [
        "",
        "invalid-key",
        "ssh-ed25519",
    ],
)
def test_invalid_ssh_public_key_is_rejected(key: str) -> None:
    with pytest.raises(ValidationError):
        make_spec(ssh_public_key=key)


def test_ssh_public_key_is_required() -> None:
    with pytest.raises(ValidationError):
        make_spec(ssh_public_key=None)


@pytest.mark.parametrize(
    "username",
    ["", "TitanAdmin", "admin user", "admin;root", "1admin", "a" * 33],
)
def test_invalid_cloud_init_username_is_rejected(username: str) -> None:
    with pytest.raises(ValidationError):
        make_spec(ciuser=username)


def test_valid_cloud_init_username_is_accepted() -> None:
    spec = make_spec(ciuser="titanadmin")

    assert spec.ciuser == "titanadmin"


def test_unsupported_ip_mode_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_spec(ip_mode="automatic")
