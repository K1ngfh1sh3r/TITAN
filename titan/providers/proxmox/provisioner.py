"""Proxmox VE virtual machine provisioning provider."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from urllib.parse import quote, unquote

import httpx

from titan.core.config import ProxmoxConfig
from titan.modules.virtualization.models import VMProvisioningSpec
from titan.providers.proxmox.transport import (
    ProxmoxAPIError,
    ProxmoxHTTPTransport,
    ProxmoxTimeoutError,
)


@dataclass(frozen=True, slots=True)
class ProvisioningPreflight:
    """Successful read-only checks required before cloning a VM."""

    node: str
    template_vmid: int
    target_vmid: int
    template_name: str
    storage: str
    bridge: str
    vlan_id: int

@dataclass(frozen=True, slots=True)
class ProvisioningVerification:
    """Read-only verification result for a provisioned virtual machine."""

    vmid: int
    name: str
    status: str
    cores: int
    memory_mb: int
    disk_gb: Decimal
    bridge: str
    vlan_id: int
    ip_mode: str


class ProxmoxProvisioner:
    """Provision virtual machines through the Proxmox VE API."""

    def __init__(
        self,
        config: ProxmoxConfig,
        token_id: str,
        token_secret: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._config = config
        self._node = config.node

        if not self._node or not self._node.strip():
            raise ValueError("Proxmox node cannot be empty.")

        self._node_path = quote(self._node, safe="")

        self._transport = ProxmoxHTTPTransport(
            config=config,
            token_id=token_id,
            token_secret=token_secret,
            timeout=timeout,
            transport=transport,
        )

    def _get(self, path: str) -> Any:
        """Execute a read-only API request."""
        return self._transport.request("GET", path)

    def _post(self, path: str, data: dict[str, Any]) -> Any:
        """Execute a Proxmox API POST request."""
        return self._transport.request("POST", path, data=data)

    def _put(self, path: str, data: dict[str, Any]) -> Any:
        """Execute a Proxmox API PUT request."""
        return self._transport.request("PUT", path, data=data)

    def _node_endpoint(self, suffix: str) -> str:
        """Build an endpoint scoped to the configured node."""
        return f"/nodes/{self._node_path}/{suffix.lstrip('/')}"

    def _get_vm_config(self, vmid: int) -> dict[str, Any]:
        """Retrieve a virtual machine configuration."""
        data = self._get(
            self._node_endpoint(f"qemu/{vmid}/config")
        )

        if not isinstance(data, dict):
            raise ProxmoxAPIError(
                f"Proxmox returned an unexpected configuration for VM {vmid}."
            )

        return data

    def _get_template_config(self, template_vmid: int) -> dict[str, Any]:
        """Retrieve the configuration of a template."""
        return self._get_vm_config(template_vmid)

    def _get_vm_status(self, vmid: int) -> dict[str, Any]:
        """Retrieve the current status of a virtual machine."""
        data = self._get(
            self._node_endpoint(f"qemu/{vmid}/status/current")
        )

        if not isinstance(data, dict):
            raise ProxmoxAPIError(
                "Proxmox returned an unexpected VM status response."
            )

        return data

    def _get_cluster_resources(self) -> list[dict[str, Any]]:
        """Retrieve cluster resources."""
        data = self._get("/cluster/resources")

        if not isinstance(data, list):
            raise ProxmoxAPIError(
                "Proxmox returned an unexpected cluster resources response."
            )

        return [item for item in data if isinstance(item, dict)]

    def _get_node_network(self) -> list[dict[str, Any]]:
        """Retrieve network interfaces and bridges on the node."""
        data = self._get(self._node_endpoint("network"))

        if not isinstance(data, list):
            raise ProxmoxAPIError(
                "Proxmox returned an unexpected node network response."
            )

        return [item for item in data if isinstance(item, dict)]

    def _get_node_storage(self) -> list[dict[str, Any]]:
        """Retrieve storage configuration available on the node."""
        data = self._get(self._node_endpoint("storage"))

        if not isinstance(data, list):
            raise ProxmoxAPIError(
                "Proxmox returned an unexpected node storage response."
            )

        return [item for item in data if isinstance(item, dict)]

    @staticmethod
    def _find_primary_disk(vm_config: dict[str, Any]) -> tuple[str, str]:
        """Find the primary usable disk, preferring scsi0."""
        disk_pattern = re.compile(r"^(scsi|virtio|sata|ide)(\d+)$")
        candidates: list[tuple[int, int, str, str]] = []
        priorities = {"scsi": 0, "virtio": 1, "sata": 2, "ide": 3}

        for key, value in vm_config.items():
            match = disk_pattern.fullmatch(key)
            if match is None or not isinstance(value, str) or not value.strip():
                continue

            lowered = value.lower()
            if "media=cdrom" in lowered or "cloudinit" in lowered:
                continue

            device_type, index = match.groups()
            candidates.append(
                (priorities[device_type], int(index), key, value)
            )

        if not candidates:
            raise ProxmoxAPIError("The VM has no usable disk to resize.")

        candidates.sort()
        _, _, disk_name, disk_config = candidates[0]
        return disk_name, disk_config

    @staticmethod
    def _disk_size_gib(disk_config: str) -> Decimal:
        """Extract a disk size from a Proxmox disk configuration."""
        match = re.search(
            r"(?:^|,)size=(\d+(?:\.\d+)?)([KMGTP])(?:,|$)",
            disk_config,
            flags=re.IGNORECASE,
        )

        if match is None:
            raise ProxmoxAPIError(
                "Could not determine the current VM disk size."
            )

        amount = Decimal(match.group(1))
        unit = match.group(2).upper()
        factors = {
            "K": Decimal(1) / Decimal(1024**2),
            "M": Decimal(1) / Decimal(1024),
            "G": Decimal(1),
            "T": Decimal(1024),
            "P": Decimal(1024**2),
        }
        return amount * factors[unit]

    @classmethod
    def _has_vm_disk(cls, template_config: dict[str, Any]) -> bool:
        """Check that the template has at least one usable VM disk."""
        try:
            cls._find_primary_disk(template_config)
        except ProxmoxAPIError:
            return False
        return True

    @staticmethod
    def _network_device_config(
        existing_net0: Any,
        bridge: str,
        vlan_id: int,
    ) -> str:
        """Preserve the cloned network model and MAC while setting its VLAN."""
        if not isinstance(existing_net0, str) or not existing_net0.strip():
            raise ProxmoxAPIError(
                "The cloned VM has no network interface net0."
            )

        model = existing_net0.split(",", maxsplit=1)[0].strip()

        if not model.startswith(("virtio", "e1000", "rtl8139", "vmxnet3")):
            raise ProxmoxAPIError(
                "The cloned VM has an unsupported net0 network model."
            )

        return f"{model},bridge={bridge},tag={vlan_id}"

    @staticmethod
    def _cloud_init_network_config(
        spec: VMProvisioningSpec,
    ) -> str:
        """Build the Cloud-Init IPv4 or IPv6 network configuration."""
        if spec.ip_mode == "dhcp":
            return "ip=dhcp"

        if spec.ip_address is None or spec.gateway is None:
            raise ProxmoxAPIError(
                "Static Cloud-Init configuration requires an IP and gateway."
            )

        return f"ip={spec.ip_address},gw={spec.gateway}"

    def preflight(self, spec: VMProvisioningSpec) -> ProvisioningPreflight:
        """Run read-only checks before creating a virtual machine."""
        template_config = self._get_template_config(spec.template_vmid)

        if template_config.get("template") not in (1, True, "1"):
            raise ProxmoxAPIError(
                f"VM {spec.template_vmid} is not a Proxmox template."
            )

        template_status = self._get_vm_status(spec.template_vmid)

        if template_status.get("status") != "stopped":
            raise ProxmoxAPIError(
                f"Template {spec.template_vmid} must be stopped before cloning."
            )

        if not self._has_vm_disk(template_config):
            raise ProxmoxAPIError(
                f"Template {spec.template_vmid} has no usable VM disk."
            )

        resources = self._get_cluster_resources()

        target_exists = any(
            str(resource.get("vmid")) == str(spec.vmid)
            for resource in resources
        )

        if target_exists:
            raise ProxmoxAPIError(
                f"Target VMID {spec.vmid} already exists in the cluster."
            )

        network = self._get_node_network()

        bridge = next(
            (
                item
                for item in network
                if item.get("iface") == spec.bridge
                and item.get("type") == "bridge"
            ),
            None,
        )

        if bridge is None:
            raise ProxmoxAPIError(
                f"Bridge {spec.bridge} does not exist on node {self._node}."
            )

        if bridge.get("active") not in (1, True, "1"):
            raise ProxmoxAPIError(
                f"Bridge {spec.bridge} is not active."
            )

        if bridge.get("bridge_vlan_aware") not in (1, True, "1"):
            raise ProxmoxAPIError(
                f"Bridge {spec.bridge} is not VLAN-aware."
            )

        storages = self._get_node_storage()

        storage = next(
            (
                item
                for item in storages
                if item.get("storage") == spec.storage
            ),
            None,
        )

        if storage is None:
            raise ProxmoxAPIError(
                f"Storage {spec.storage} is not available on node {self._node}."
            )

        if storage.get("active") not in (1, True, "1"):
            raise ProxmoxAPIError(
                f"Storage {spec.storage} is not active."
            )

        content = storage.get("content", "")

        if isinstance(content, str):
            supported_content = {
                item.strip() for item in content.split(",")
            }
        elif isinstance(content, list):
            supported_content = set(content)
        else:
            supported_content = set()

        if "images" not in supported_content:
            raise ProxmoxAPIError(
                f"Storage {spec.storage} does not support VM disk images."
            )

        template_name = str(
            template_config.get("name", f"template-{spec.template_vmid}")
        )

        return ProvisioningPreflight(
            node=self._node,
            template_vmid=spec.template_vmid,
            target_vmid=spec.vmid,
            template_name=template_name,
            storage=spec.storage,
            bridge=spec.bridge,
            vlan_id=spec.vlan_id,
        )

    def clone(self, spec: VMProvisioningSpec) -> str:
        """Clone a template after successful read-only preflight checks."""
        self.preflight(spec)

        data = self._post(
            self._node_endpoint(
                f"qemu/{spec.template_vmid}/clone"
            ),
            {
                "newid": spec.vmid,
                "name": spec.name,
                "full": 1,
                "storage": spec.storage,
            },
        )

        if not isinstance(data, str) or not data.strip():
            raise ProxmoxAPIError(
                "Proxmox did not return a valid clone task identifier."
            )

        if "/" in data or "\\" in data:
            raise ProxmoxAPIError(
                "Proxmox returned an invalid clone task identifier."
            )

        return data


    def configure(self, spec: VMProvisioningSpec) -> None:
        """Configure resources, networking and Cloud-Init on a cloned VM.
        The VM must already exist and be stopped. This method modifies
        the VM configuration but does not start the VM.
        """
        status = self._get_vm_status(spec.vmid)

        if status.get("status") != "stopped":
            raise ProxmoxAPIError(
                f"VM {spec.vmid} must be stopped before configuration."
            )

        current_config = self._get_vm_config(spec.vmid)

        net0 = self._network_device_config(
            current_config.get("net0"),
            spec.bridge,
            spec.vlan_id,
        )

        config: dict[str, Any] = {
            "cores": spec.cores,
            "memory": spec.memory_mb,
            "net0": net0,
            "ipconfig0": self._cloud_init_network_config(spec),
            "ciuser": spec.ciuser,
            "sshkeys": quote(spec.ssh_public_key.strip(), safe=""),
        }

        if spec.dns_servers:
            config["nameserver"] = " ".join(
                str(server) for server in spec.dns_servers
            )

        self._put(
            self._node_endpoint(f"qemu/{spec.vmid}/config"),
            config,
        )


    def resize_disk(self, spec: VMProvisioningSpec) -> str | None:
        """Grow the primary disk without ever shrinking it.

        Return the Proxmox UPID when the resize operation is asynchronous.
        Return None when no resize operation is required or no UPID is returned.
        """
        status = self._get_vm_status(spec.vmid)

        if status.get("status") != "stopped":
            raise ProxmoxAPIError(
                f"VM {spec.vmid} must be stopped before disk resizing."
            )

        vm_config = self._get_vm_config(spec.vmid)
        disk_name, disk_config = self._find_primary_disk(vm_config)
        current_size = self._disk_size_gib(disk_config)
        requested_size = Decimal(spec.disk_gb)

        if current_size >= requested_size:
            return None

        additional_size = requested_size - current_size
        size_argument = f"+{format(additional_size.normalize(), 'f')}G"

        data = self._put(
            self._node_endpoint(f"qemu/{spec.vmid}/resize"),
            {
                "disk": disk_name,
                "size": size_argument,
            },
        )

        if data is None:
            return None

        if not isinstance(data, str) or not data.strip():
            raise ProxmoxAPIError(
                "Proxmox did not return a valid resize task identifier."
            )

        if "/" in data or "\\" in data:
            raise ProxmoxAPIError(
                "Proxmox returned an invalid resize task identifier."
            )

        return data


    def get_task_status(self, upid: str) -> dict[str, Any]:
        """Retrieve the status of an asynchronous Proxmox task."""
        if not upid or not upid.strip() or "/" in upid or "\\" in upid:
            raise ValueError("Invalid Proxmox task identifier.")

        task_path = quote(upid, safe="")
        data = self._get(
            self._node_endpoint(f"tasks/{task_path}/status")
        )

        if not isinstance(data, dict):
            raise ProxmoxAPIError(
                "Proxmox returned an unexpected task status response."
            )

        return data

    def wait_for_task(
        self,
        upid: str,
        timeout: float = 300.0,
        poll_interval: float = 2.0,
    ) -> dict[str, Any]:
        """Wait for a Proxmox task and raise if it fails or times out."""
        if timeout <= 0:
            raise ValueError("Task timeout must be greater than zero.")

        if poll_interval <= 0:
            raise ValueError("Task poll interval must be greater than zero.")

        deadline = time.monotonic() + timeout

        while True:
            status = self.get_task_status(upid)

            if status.get("status") == "stopped":
                if status.get("exitstatus") != "OK":
                    raise ProxmoxAPIError(
                        "Proxmox task failed: "
                        f"{status.get('exitstatus', 'unknown error')}."
                    )

                return status

            remaining = deadline - time.monotonic()

            if remaining <= 0:
                raise ProxmoxTimeoutError(
                    "Timed out while waiting for the Proxmox task."
                )

            time.sleep(min(poll_interval, remaining))

    def verify(self, spec: VMProvisioningSpec) -> ProvisioningVerification:
        """Verify the actual VM configuration against its provisioning spec.

        This method is read-only. It never starts or modifies the VM.
        The VM must remain stopped after provisioning.
        """
        status = self._get_vm_status(spec.vmid)

        if status.get("status") != "stopped":
            raise ProxmoxAPIError(
                f"VM {spec.vmid} must be stopped after provisioning."
            )

        vm_config = self._get_vm_config(spec.vmid)

        if vm_config.get("name") != spec.name:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} name mismatch: "
                f"expected {spec.name!r}, got {vm_config.get('name')!r}."
            )

        try:
            actual_cores = int(vm_config["cores"])
            actual_memory = int(vm_config["memory"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} has invalid CPU or memory configuration."
            ) from exc

        if actual_cores != spec.cores:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} CPU mismatch: "
                f"expected {spec.cores} cores, got {actual_cores}."
            )

        if actual_memory != spec.memory_mb:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} memory mismatch: "
                f"expected {spec.memory_mb} MB, got {actual_memory} MB."
            )

        net0 = vm_config.get("net0")

        if not isinstance(net0, str) or not net0.strip():
            raise ProxmoxAPIError(
                f"VM {spec.vmid} has no valid network interface net0."
            )

        network_options: dict[str, str] = {}

        for item in net0.split(",")[1:]:
            key, separator, value = item.partition("=")
            if separator:
                network_options[key] = value

        if network_options.get("bridge") != spec.bridge:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} bridge mismatch: "
                f"expected {spec.bridge!r}, "
                f"got {network_options.get('bridge')!r}."
            )

        if network_options.get("tag") != str(spec.vlan_id):
            raise ProxmoxAPIError(
                f"VM {spec.vmid} VLAN mismatch: "
                f"expected {spec.vlan_id}, "
                f"got {network_options.get('tag')!r}."
            )

        expected_ip_config = self._cloud_init_network_config(spec)
        actual_ip_config = vm_config.get("ipconfig0")

        if actual_ip_config != expected_ip_config:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} Cloud-Init network mismatch: "
                f"expected {expected_ip_config!r}, "
                f"got {actual_ip_config!r}."
            )

        if vm_config.get("ciuser") != spec.ciuser:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} Cloud-Init user mismatch: "
                f"expected {spec.ciuser!r}, "
                f"got {vm_config.get('ciuser')!r}."
            )

        actual_ssh_keys = vm_config.get("sshkeys")

        if not isinstance(actual_ssh_keys, str):
            raise ProxmoxAPIError(
                f"VM {spec.vmid} has no valid SSH public key configuration."
            )

        actual_ssh_keys = unquote(actual_ssh_keys)

        if actual_ssh_keys != spec.ssh_public_key:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} SSH public key configuration mismatch."
            )

        disk_name, disk_config = self._find_primary_disk(vm_config)

        if not disk_config.startswith(f"{spec.storage}:"):
            raise ProxmoxAPIError(
                f"VM {spec.vmid} disk storage mismatch: "
                f"expected {spec.storage!r}."
            )

        actual_disk_size = self._disk_size_gib(disk_config)
        expected_disk_size = Decimal(spec.disk_gb)

        if actual_disk_size < expected_disk_size:
            raise ProxmoxAPIError(
                f"VM {spec.vmid} disk size mismatch: "
                f"expected at least {spec.disk_gb} GB, "
                f"got {actual_disk_size} GB on {disk_name}."
            )

        return ProvisioningVerification(
            vmid=spec.vmid,
            name=spec.name,
            status="stopped",
            cores=actual_cores,
            memory_mb=actual_memory,
            disk_gb=actual_disk_size,
            bridge=spec.bridge,
            vlan_id=spec.vlan_id,
            ip_mode=spec.ip_mode,
        )

    def close(self) -> None:
        """Close the underlying HTTP transport."""
        self._transport.close()

    def __enter__(self) -> ProxmoxProvisioner:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


__all__ = [
    "ProxmoxProvisioner",
    "ProvisioningPreflight",
]
