"""Models for virtual machine provisioning."""

from ipaddress import ip_interface
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    IPvAnyAddress,
    IPvAnyInterface,
    model_validator,
)


class VMProvisioningSpec(BaseModel):
    """Validated specification for a new Proxmox virtual machine."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    vmid: int = Field(ge=100, le=999_999_999)
    name: str = Field(
        min_length=1,
        max_length=63,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9-]*$",
    )
    template_vmid: int = Field(ge=100, le=999_999_999)

    cores: int = Field(ge=1, le=256)
    memory_mb: int = Field(ge=512, le=1_048_576)
    disk_gb: int = Field(ge=3, le=1_048_576)

    storage: str = Field(min_length=1)
    bridge: str = Field(min_length=1)
    vlan_id: int = Field(ge=1, le=4094)

    ip_mode: Literal["dhcp", "static"] = "dhcp"
    ip_address: IPvAnyInterface | None = None
    gateway: IPvAnyAddress | None = None
    dns_servers: list[IPvAnyAddress] = Field(default_factory=list)
    ciuser: str = Field(
        min_length=1,
        max_length=32,
        pattern=r"^[a-z_][a-z0-9_-]{0,31}$",
    )
    ssh_public_key: str

    @model_validator(mode="after")
    def validate_vm_ids(self) -> "VMProvisioningSpec":
        """Prevent using the template itself as the target VM."""
        if self.vmid == self.template_vmid:
            raise ValueError("Target VMID cannot match the template VMID.")

        return self

    @model_validator(mode="after")
    def validate_network_configuration(self) -> "VMProvisioningSpec":
        """Validate DHCP and static network configuration."""
        if self.ip_mode == "dhcp":
            if self.ip_address is not None or self.gateway is not None:
                raise ValueError(
                    "DHCP mode cannot define a static IP address or gateway."
                )

        if self.ip_mode == "static":
            if self.ip_address is None:
                raise ValueError(
                    "Static mode requires an IP address with a CIDR prefix."
                )

            if self.gateway is None:
                raise ValueError("Static mode requires a gateway.")

            interface = ip_interface(str(self.ip_address))

            if self.gateway.version != interface.version:
                raise ValueError(
                    "Gateway and IP address must use the same IP version."
                )

            if self.gateway not in interface.network:
                raise ValueError(
                    "Gateway must belong to the configured IP subnet."
                )

            if self.gateway == interface.ip:
                raise ValueError(
                    "Gateway cannot be the same as the VM IP address."
                )

        return self

    @model_validator(mode="after")
    def validate_ssh_public_key(self) -> "VMProvisioningSpec":
        """Reject empty, multiline or obviously invalid SSH public keys."""
        key = self.ssh_public_key

        if not key or key != key.strip() or "\n" in key or "\r" in key:
            raise ValueError(
                "SSH public key must be a non-empty single line without surrounding whitespace."
            )

        allowed_prefixes = (
            "ssh-ed25519 ",
            "ssh-rsa ",
            "ecdsa-sha2-",
            "sk-ssh-ed25519@openssh.com ",
            "sk-ecdsa-sha2-",
        )

        if not key.startswith(allowed_prefixes):
            raise ValueError("Unsupported SSH public key format.")

        if len(key.split()) < 2:
            raise ValueError("SSH public key is incomplete.")

        return self
