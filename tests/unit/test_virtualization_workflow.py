"""Tests for the virtual machine provisioning workflow."""

from typing import cast
from unittest.mock import Mock, call

import pytest

from titan.modules.virtualization.models import VMProvisioningSpec
from titan.modules.virtualization.workflow import build_vm_provisioning_workflow
from titan.orchestrator import StepStatus
from titan.providers.proxmox.provisioner import ProxmoxProvisioner


@pytest.fixture
def spec() -> VMProvisioningSpec:
    """Return a valid VM provisioning specification."""
    return VMProvisioningSpec(
        vmid=200,
        name="test-server",
        template_vmid=9000,
        cores=2,
        memory_mb=2048,
        disk_gb=10,
        storage="local-lvm",
        bridge="vmbr1",
        vlan_id=40,
        ip_mode="dhcp",
        ciuser="titanadmin",
        ssh_public_key=(
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titanadmin"
        ),
    )


@pytest.fixture
def provisioner() -> Mock:
    """Return a mocked Proxmox provisioner."""
    mock = Mock(spec=ProxmoxProvisioner)
    mock.preflight.return_value = "preflight-ok"
    mock.clone.return_value = "UPID:pve:clone-task"
    mock.wait_for_task.return_value = {"status": "stopped", "exitstatus": "OK"}
    mock.resize_disk.return_value = "UPID:pve:resize-task"
    mock.verify.return_value = {"vmid": 200, "status": "stopped"}
    return mock


def test_vm_provisioning_workflow_succeeds(
    provisioner: Mock,
    spec: VMProvisioningSpec,
) -> None:
    """All provisioning steps execute successfully."""
    workflow = build_vm_provisioning_workflow(
        provisioner=cast(ProxmoxProvisioner, provisioner),
        spec=spec,
        task_timeout=120,
        poll_interval=1,
    )

    report = workflow.run()

    assert report.succeeded
    assert list(report.results) == [
        "preflight",
        "clone",
        "wait_for_clone",
        "configure",
        "resize_disk",
        "wait_for_resize",
        "verify",
    ]

    assert all(
        result.status == StepStatus.SUCCEEDED
        for result in report.results.values()
    )

    assert report.results["preflight"].output == "preflight-ok"
    assert report.results["clone"].output == "UPID:pve:clone-task"
    assert report.results["wait_for_clone"].output == {
        "status": "stopped",
        "exitstatus": "OK",
    }
    assert report.results["resize_disk"].output == "UPID:pve:resize-task"
    assert report.results["wait_for_resize"].output == {
        "resized": True,
        "task": {"status": "stopped", "exitstatus": "OK"},
    }
    assert report.results["verify"].output == {
        "vmid": 200,
        "status": "stopped",
    }

    assert provisioner.preflight.call_args_list == [call(spec)]
    assert provisioner.clone.call_args_list == [call(spec)]
    assert provisioner.configure.call_args_list == [call(spec)]
    assert provisioner.resize_disk.call_args_list == [call(spec)]
    assert provisioner.verify.call_args_list == [call(spec)]

    assert provisioner.wait_for_task.call_args_list == [
        call(
            "UPID:pve:clone-task",
            timeout=120,
            poll_interval=1,
        ),
        call(
            "UPID:pve:resize-task",
            timeout=120,
            poll_interval=1,
        ),
    ]


def test_vm_provisioning_skips_resize_task_when_not_required(
    provisioner: Mock,
    spec: VMProvisioningSpec,
) -> None:
    """The workflow succeeds when the disk already has the requested size."""
    provisioner.resize_disk.return_value = None

    workflow = build_vm_provisioning_workflow(
        provisioner=cast(ProxmoxProvisioner, provisioner),
        spec=spec,
    )

    report = workflow.run()

    assert report.succeeded
    assert report.results["wait_for_resize"].status == StepStatus.SUCCEEDED
    assert report.results["wait_for_resize"].output == {
        "resized": False,
        "message": "Disk already meets the requested size.",
    }

    assert provisioner.wait_for_task.call_count == 1
    provisioner.verify.assert_called_once_with(spec)


def test_vm_provisioning_stops_after_configuration_failure(
    provisioner: Mock,
    spec: VMProvisioningSpec,
) -> None:
    """A configuration failure prevents resizing and verification."""
    provisioner.configure.side_effect = RuntimeError("Configuration failed")

    workflow = build_vm_provisioning_workflow(
        provisioner=cast(ProxmoxProvisioner, provisioner),
        spec=spec,
    )

    report = workflow.run()

    assert report.failed
    assert not report.succeeded

    assert report.results["configure"].status == StepStatus.FAILED
    assert report.results["configure"].error == (
        "RuntimeError: Configuration failed"
    )

    assert report.results["resize_disk"].status == StepStatus.SKIPPED
    assert report.results["wait_for_resize"].status == StepStatus.SKIPPED
    assert report.results["verify"].status == StepStatus.SKIPPED

    provisioner.resize_disk.assert_not_called()
    provisioner.verify.assert_not_called()
