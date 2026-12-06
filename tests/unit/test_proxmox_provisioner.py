"""Unit tests for the Proxmox VM provisioning provider."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx
import pytest

from titan.core.config import ProxmoxConfig
from titan.modules.virtualization.models import VMProvisioningSpec
from titan.providers.proxmox.provisioner import ProxmoxProvisioner
from titan.providers.proxmox.transport import (
    ProxmoxAPIError,
    ProxmoxTimeoutError,
)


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


def make_config() -> ProxmoxConfig:
    """Build a test Proxmox configuration."""
    return ProxmoxConfig(
        endpoint="https://proxmox.example.test:8006",
        node="pve",
        storage="local-lvm",
        verify_ssl=True,
    )


def successful_responses() -> dict[str, Any]:
    """Return simulated responses for a successful preflight."""
    return {
        "/api2/json/nodes/pve/qemu/9000/config": {
            "template": 1,
            "name": "debian-13-cloudinit-template",
            "scsi0": "local-lvm:base-9000-disk-0,size=3G",
            "ide2": "local-lvm:vm-9000-cloudinit,media=cdrom",
        },
        "/api2/json/nodes/pve/qemu/9000/status/current": {
            "status": "stopped",
        },
        "/api2/json/cluster/resources": [
            {
                "type": "qemu",
                "vmid": 100,
                "name": "ares-opnsense",
            },
            {
                "type": "qemu",
                "vmid": 9000,
                "name": "debian-13-cloudinit-template",
            },
        ],
        "/api2/json/nodes/pve/network": [
            {
                "iface": "vmbr0",
                "type": "bridge",
                "active": 1,
                "bridge_vlan_aware": 0,
            },
            {
                "iface": "vmbr1",
                "type": "bridge",
                "active": 1,
                "bridge_vlan_aware": 1,
            },
        ],
        "/api2/json/nodes/pve/storage": [
            {
                "storage": "local",
                "active": 1,
                "content": "iso,backup",
            },
            {
                "storage": "local-lvm",
                "active": 1,
                "content": "images,rootdir",
            },
        ],
    }


def make_provisioner(
    handler: Callable[[httpx.Request], httpx.Response],
) -> ProxmoxProvisioner:
    """Create a provisioner backed by an HTTPX mock transport."""
    return ProxmoxProvisioner(
        config=make_config(),
        token_id="test-token@pam!titan",
        token_secret="test-secret",
        transport=httpx.MockTransport(handler),
    )


def response(data: Any, status_code: int = 200) -> httpx.Response:
    """Build a simulated Proxmox API response."""
    return httpx.Response(
        status_code,
        json={"data": data},
    )


def test_preflight_succeeds_with_valid_infrastructure() -> None:
    responses = successful_responses()
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        result = provisioner.preflight(make_spec())

    assert result.node == "pve"
    assert result.template_vmid == 9000
    assert result.target_vmid == 103
    assert result.template_name == "debian-13-cloudinit-template"
    assert result.storage == "local-lvm"
    assert result.bridge == "vmbr1"
    assert result.vlan_id == 20
    assert len(requested_paths) == 5


def test_preflight_rejects_non_template() -> None:
    responses = successful_responses()
    responses["/api2/json/nodes/pve/qemu/9000/config"]["template"] = 0

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="not a Proxmox template"):
            provisioner.preflight(make_spec())


def test_preflight_rejects_running_template() -> None:
    responses = successful_responses()
    responses[
        "/api2/json/nodes/pve/qemu/9000/status/current"
    ]["status"] = "running"

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="must be stopped"):
            provisioner.preflight(make_spec())


def test_preflight_rejects_template_without_disk() -> None:
    responses = successful_responses()
    responses[
        "/api2/json/nodes/pve/qemu/9000/config"
    ]["scsi0"] = None

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="no usable VM disk"):
            provisioner.preflight(make_spec())


def test_preflight_rejects_existing_target_vmid() -> None:
    responses = successful_responses()
    responses["/api2/json/cluster/resources"].append(
        {
            "type": "qemu",
            "vmid": 103,
            "name": "existing-vm",
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="already exists"):
            provisioner.preflight(make_spec())


def test_preflight_rejects_missing_bridge() -> None:
    responses = successful_responses()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/network"):
            return response([])
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="does not exist"):
            provisioner.preflight(make_spec())


def test_preflight_rejects_inactive_bridge() -> None:
    responses = successful_responses()
    responses["/api2/json/nodes/pve/network"][1]["active"] = 0

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="is not active"):
            provisioner.preflight(make_spec())


def test_preflight_rejects_non_vlan_aware_bridge() -> None:
    responses = successful_responses()
    responses[
        "/api2/json/nodes/pve/network"
    ][1]["bridge_vlan_aware"] = 0

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="not VLAN-aware"):
            provisioner.preflight(make_spec())


def test_preflight_rejects_storage_without_vm_images() -> None:
    responses = successful_responses()
    responses[
        "/api2/json/nodes/pve/storage"
    ][1]["content"] = "backup,iso"

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="does not support VM disk images"):
            provisioner.preflight(make_spec())


def test_clone_sends_full_clone_request_after_preflight() -> None:
    responses = successful_responses()
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        if request.method == "POST":
            return response("UPID:pve:12345678:ABCDEF:qmclone:9000:root@pam:")

        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        upid = provisioner.clone(make_spec())

    assert upid == "UPID:pve:12345678:ABCDEF:qmclone:9000:root@pam:"

    clone_requests = [request for request in requests if request.method == "POST"]
    assert len(clone_requests) == 1

    clone_request = clone_requests[0]
    assert clone_request.url.path.endswith("/qemu/9000/clone")

    form_data = httpx.QueryParams(clone_request.content.decode())

    assert form_data["newid"] == "103"
    assert form_data["name"] == "titan-test-vm"
    assert form_data["full"] == "1"
    assert form_data["storage"] == "local-lvm"


def test_clone_does_not_send_post_when_preflight_fails() -> None:
    responses = successful_responses()
    responses[
        "/api2/json/nodes/pve/qemu/9000/status/current"
    ]["status"] = "running"

    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError):
            provisioner.clone(make_spec())

    assert "POST" not in methods


def test_clone_rejects_invalid_task_identifier() -> None:
    responses = successful_responses()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return response(None)
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="valid clone task identifier"):
            provisioner.clone(make_spec())


def test_wait_for_task_returns_successful_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return response(
            {
                "status": "stopped",
                "exitstatus": "OK",
            }
        )

    with make_provisioner(handler) as provisioner:
        result = provisioner.wait_for_task("UPID:pve:test:", timeout=5)

    assert result["status"] == "stopped"
    assert result["exitstatus"] == "OK"


def test_wait_for_task_raises_when_task_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return response(
            {
                "status": "stopped",
                "exitstatus": "ERROR: clone failed",
            }
        )

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="clone failed"):
            provisioner.wait_for_task("UPID:pve:test:", timeout=5)


def test_wait_for_task_raises_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from titan.providers.proxmox import provisioner as provisioner_module

    def handler(request: httpx.Request) -> httpx.Response:
        return response({"status": "running"})

    clock_values = iter([0.0, 2.0])
    monkeypatch.setattr(
        provisioner_module.time,
        "monotonic",
        lambda: next(clock_values),
    )

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxTimeoutError, match="Timed out"):
            provisioner.wait_for_task(
                "UPID:pve:test:",
                timeout=1,
                poll_interval=0.1,
            )


@pytest.mark.parametrize(
    ("timeout", "poll_interval"),
    [
        (0, 1),
        (-1, 1),
        (1, 0),
        (1, -1),
    ],
)
def test_wait_for_task_rejects_invalid_timing(
    timeout: float,
    poll_interval: float,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return response({"status": "running"})

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ValueError):
            provisioner.wait_for_task(
                "UPID:pve:test:",
                timeout=timeout,
                poll_interval=poll_interval,
            )


def test_get_task_status_rejects_invalid_upid() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return response({})

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ValueError, match="Invalid Proxmox task identifier"):
            provisioner.get_task_status("../invalid")


def test_configure_applies_dhcp_and_vm_resources() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        if request.method == "GET" and request.url.path.endswith(
            "/status/current"
        ):
            return response({"status": "stopped"})

        if request.method == "GET" and request.url.path.endswith("/config"):
            return response({
                "net0": "virtio=BC:24:11:22:33:44,bridge=vmbr1",
            })

        if request.method == "PUT":
            return response(None)

        raise AssertionError(
            f"Unexpected request: {request.method} {request.url}"
        )

    with make_provisioner(handler) as provisioner:
        provisioner.configure(make_spec())

    config_requests = [
        request for request in requests if request.method == "PUT"
    ]
    assert len(config_requests) == 1

    data = httpx.QueryParams(config_requests[0].content.decode())

    assert data["cores"] == "2"
    assert data["memory"] == "2048"
    assert data["ipconfig0"] == "ip=dhcp"
    assert data["net0"] == (
        "virtio=BC:24:11:22:33:44,bridge=vmbr1,tag=20"
    )
    assert data["ciuser"] == "titanadmin"
    assert data["sshkeys"] == quote(
        "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titanadmin",
        safe="",
    )
    assert "agent" not in data


def test_configure_applies_static_cloud_init() -> None:
    requests: list[httpx.Request] = []

    spec = make_spec(
        vlan_id=40,
        ip_mode="static",
        ip_address="10.20.40.10/24",
        gateway="10.20.40.1",
        dns_servers=["10.20.40.2", "1.1.1.1"],
        ssh_public_key="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titan",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        if request.method == "GET" and request.url.path.endswith(
            "/status/current"
        ):
            return response({"status": "stopped"})

        if request.method == "GET" and request.url.path.endswith("/config"):
            return response({
                "net0": "virtio=BC:24:11:22:33:44,bridge=vmbr1",
            })

        if request.method == "PUT":
            return response(None)

        raise AssertionError(
            f"Unexpected request: {request.method} {request.url}"
        )

    with make_provisioner(handler) as provisioner:
        provisioner.configure(spec)

    config_request = next(
        request for request in requests if request.method == "PUT"
    )
    data = httpx.QueryParams(config_request.content.decode())

    assert data["ipconfig0"] == "ip=10.20.40.10/24,gw=10.20.40.1"
    assert data["nameserver"] == "10.20.40.2 1.1.1.1"
    assert data["sshkeys"] == quote(spec.ssh_public_key.strip(), safe="")
    assert data["ciuser"] == "titanadmin"
    assert data["net0"].endswith("bridge=vmbr1,tag=40")

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        if request.method == "GET" and request.url.path.endswith(
            "/status/current"
        ):
            return response({"status": "stopped"})

        if request.method == "GET" and request.url.path.endswith("/config"):
            return response({
                "net0": "virtio=BC:24:11:22:33:44,bridge=vmbr1",
            })

        if request.method == "PUT":
            return response(None)

        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    with make_provisioner(handler) as provisioner:
        provisioner.configure(spec)

    config_request = next(
        request for request in requests if request.method == "PUT"
    )
    data = httpx.QueryParams(config_request.content.decode())

    assert data["ipconfig0"] == "ip=10.20.40.10/24,gw=10.20.40.1"
    assert data["nameserver"] == "10.20.40.2 1.1.1.1"
    assert data["sshkeys"] == quote(spec.ssh_public_key.strip(), safe="")
    assert data["net0"].endswith("bridge=vmbr1,tag=40")


def test_configure_rejects_running_vm() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "running"})

        raise AssertionError("Configuration must stop after status check.")

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="must be stopped"):
            provisioner.configure(make_spec())


def test_configure_rejects_missing_network_interface() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response({})

        raise AssertionError("Unexpected request.")

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="no network interface"):
            provisioner.configure(make_spec())


def test_preflight_rejects_existing_lxc_target_vmid() -> None:
    responses = successful_responses()
    responses["/api2/json/cluster/resources"].append(
        {
            "type": "lxc",
            "vmid": 103,
            "name": "existing-container",
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="already exists"):
            provisioner.preflight(make_spec())


def test_preflight_rejects_template_with_only_cdrom() -> None:
    responses = successful_responses()
    template = responses["/api2/json/nodes/pve/qemu/9000/config"]
    template.pop("scsi0")
    template["ide0"] = "local:iso/debian.iso,media=cdrom"

    def handler(request: httpx.Request) -> httpx.Response:
        return response(responses[request.url.path])

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="no usable VM disk"):
            provisioner.preflight(make_spec())


def test_resize_disk_grows_primary_disk_by_required_amount() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response({
                "scsi0": "local-lvm:vm-103-disk-0,size=3G",
                "ide2": "local-lvm:vm-103-cloudinit,media=cdrom",
            })

        if request.method == "PUT":
            return response("UPID:pve:00001234:00005678:resize:103:root@pam:")

        raise AssertionError(
            f"Unexpected request: {request.method} {request.url}"
        )

    with make_provisioner(handler) as provisioner:
        upid = provisioner.resize_disk(make_spec(disk_gb=20))

    assert upid == "UPID:pve:00001234:00005678:resize:103:root@pam:"

    resize_requests = [
        request for request in requests
        if request.url.path.endswith("/resize")
    ]
    assert len(resize_requests) == 1

    data = httpx.QueryParams(resize_requests[0].content.decode())
    assert data["disk"] == "scsi0"
    assert data["size"] == "+17G"


def test_resize_disk_does_nothing_when_disk_is_already_large_enough() -> None:
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)

        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response({
                "scsi0": "local-lvm:vm-103-disk-0,size=25G",
            })

        raise AssertionError("No resize request should be sent.")

    with make_provisioner(handler) as provisioner:
        upid = provisioner.resize_disk(make_spec(disk_gb=20))

    assert upid is None
    assert methods == ["GET", "GET"]


def test_resize_disk_rejects_running_vm() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "running"})

        raise AssertionError("No further request should be sent.")

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="must be stopped"):
            provisioner.resize_disk(make_spec())


def test_resize_disk_rejects_unknown_disk_size() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response({
                "scsi0": "local-lvm:vm-103-disk-0",
            })

        raise AssertionError("No resize request should be sent.")

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="determine the current"):
            provisioner.resize_disk(make_spec())


def test_find_primary_disk_ignores_cdrom_and_cloud_init() -> None:
    config = {
        "ide2": "local-lvm:vm-103-cloudinit,media=cdrom",
        "ide0": "local:iso/debian.iso,media=cdrom",
        "scsi0": "local-lvm:vm-103-disk-0,size=3G",
    }

    assert ProxmoxProvisioner._find_primary_disk(config) == (
        "scsi0",
        "local-lvm:vm-103-disk-0,size=3G",
    )

def test_verify_succeeds_with_valid_dhcp_configuration() -> None:
    requests: list[httpx.Request] = []

    vm_config = {
        "name": "titan-test-vm",
        "cores": 2,
        "memory": 2048,
        "net0": "virtio=BC:24:11:22:33:44,bridge=vmbr1,tag=20",
        "ipconfig0": "ip=dhcp",
        "ciuser": "titanadmin",
        "sshkeys": (
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titanadmin"
        ),
        "scsi0": "local-lvm:vm-103-disk-0,size=20G",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response(vm_config)

        raise AssertionError(
            f"Unexpected request: {request.method} {request.url}"
        )

    with make_provisioner(handler) as provisioner:
        result = provisioner.verify(make_spec())

    assert result.vmid == 103
    assert result.name == "titan-test-vm"
    assert result.status == "stopped"
    assert result.cores == 2
    assert result.memory_mb == 2048
    assert result.disk_gb == 20
    assert result.bridge == "vmbr1"
    assert result.vlan_id == 20
    assert result.ip_mode == "dhcp"
    assert [request.method for request in requests] == ["GET", "GET"]

def test_verify_accepts_url_encoded_ssh_public_key() -> None:
    """Verification accepts a URL-encoded SSH key returned by Proxmox."""
    vm_config = {
        "name": "titan-test-vm",
        "cores": 2,
        "memory": 2048,
        "net0": "virtio=BC:24:11:22:33:44,bridge=vmbr1,tag=20",
        "ipconfig0": "ip=dhcp",
        "ciuser": "titanadmin",
        "sshkeys": (
            "ssh-ed25519%20"
            "AAAAC3NzaC1lZDI1NTE5AAAAITest%20titanadmin"
        ),
        "scsi0": "local-lvm:vm-103-disk-0,size=20G",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response(vm_config)

        raise AssertionError(
            f"Unexpected request: {request.method} {request.url}"
        )

    with make_provisioner(handler) as provisioner:
        result = provisioner.verify(make_spec())

    assert result.vmid == 103
    assert result.status == "stopped"


def test_verify_succeeds_with_valid_static_configuration() -> None:
    spec = make_spec(
        vlan_id=40,
        ip_mode="static",
        ip_address="10.20.40.10/24",
        gateway="10.20.40.1",
        dns_servers=["10.20.40.2", "1.1.1.1"],
        ssh_public_key="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titan",
    )

    vm_config = {
        "name": "titan-test-vm",
        "cores": 2,
        "memory": 2048,
        "net0": "virtio=BC:24:11:22:33:44,bridge=vmbr1,tag=40",
        "ipconfig0": "ip=10.20.40.10/24,gw=10.20.40.1",
        "nameserver": "10.20.40.2 1.1.1.1",
        "ciuser": "titanadmin",
        "sshkeys": spec.ssh_public_key,
        "scsi0": "local-lvm:vm-103-disk-0,size=25G",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response(vm_config)

        raise AssertionError(
            f"Unexpected request: {request.method} {request.url}"
        )

    with make_provisioner(handler) as provisioner:
        result = provisioner.verify(spec)

    assert result.disk_gb == 25
    assert result.vlan_id == 40
    assert result.ip_mode == "static"


def test_verify_rejects_running_vm() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "running"})

        raise AssertionError("Verification must stop after the status check.")

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="must be stopped"):
            provisioner.verify(make_spec())


def test_verify_rejects_vlan_mismatch() -> None:
    vm_config = {
        "name": "titan-test-vm",
        "cores": 2,
        "memory": 2048,
        "net0": "virtio=BC:24:11:22:33:44,bridge=vmbr1,tag=30",
        "ipconfig0": "ip=dhcp",
        "ciuser": "titanadmin",
        "sshkeys": (
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titanadmin"
        ),
        "scsi0": "local-lvm:vm-103-disk-0,size=20G",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response(vm_config)

        raise AssertionError(
            f"Unexpected request: {request.method} {request.url}"
        )

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="VLAN mismatch"):
            provisioner.verify(make_spec())


def test_verify_rejects_disk_smaller_than_requested() -> None:
    vm_config = {
        "name": "titan-test-vm",
        "cores": 2,
        "memory": 2048,
        "net0": "virtio=BC:24:11:22:33:44,bridge=vmbr1,tag=20",
        "ipconfig0": "ip=dhcp",
        "ciuser": "titanadmin",
        "sshkeys": (
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titanadmin"
        ),
        "scsi0": "local-lvm:vm-103-disk-0,size=10G",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/status/current"):
            return response({"status": "stopped"})

        if request.url.path.endswith("/config"):
            return response(vm_config)

        raise AssertionError(
            f"Unexpected request: {request.method} {request.url}"
        )

    with make_provisioner(handler) as provisioner:
        with pytest.raises(ProxmoxAPIError, match="disk size mismatch"):
            provisioner.verify(make_spec())