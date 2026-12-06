
"""Orchestrated Proxmox virtual machine provisioning workflow."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from titan.modules.virtualization.models import VMProvisioningSpec
from titan.orchestrator import (
    ExecutionContext,
    OrchestrationEngine,
    Step,
)

if TYPE_CHECKING:
    from titan.providers.proxmox.provisioner import ProxmoxProvisioner


def build_vm_provisioning_workflow(
    provisioner: ProxmoxProvisioner,
    spec: VMProvisioningSpec,
    task_timeout: float = 300,
    poll_interval: float = 2,
) -> OrchestrationEngine:
    """Build a sequential workflow to provision and verify a VM.

    The workflow performs a read-only preflight, clones the template,
    waits for Proxmox tasks, configures the VM, resizes its primary disk
    when required, and verifies the resulting configuration.

    The provisioner lifecycle remains the responsibility of the caller.
    """

    def preflight(context: ExecutionContext) -> Any:
        return provisioner.preflight(spec)

    def clone(context: ExecutionContext) -> str:
        return provisioner.clone(spec)

    def wait_for_clone(context: ExecutionContext) -> Any:
        upid = context.outputs["clone"]
        return provisioner.wait_for_task(
            upid,
            timeout=task_timeout,
            poll_interval=poll_interval,
        )

    def configure(context: ExecutionContext) -> None:
        provisioner.configure(spec)

    def resize_disk(context: ExecutionContext) -> str | None:
        return provisioner.resize_disk(spec)

    def wait_for_resize(context: ExecutionContext) -> dict[str, Any]:
        upid = context.outputs["resize_disk"]

        if upid is None:
            return {
                "resized": False,
                "message": "Disk already meets the requested size.",
            }

        task_result = provisioner.wait_for_task(
            upid,
            timeout=task_timeout,
            poll_interval=poll_interval,
        )

        return {
            "resized": True,
            "task": task_result,
        }

    def verify(context: ExecutionContext) -> Any:
        return provisioner.verify(spec)

    return OrchestrationEngine(
        [
            Step("preflight", preflight),
            Step("clone", clone, depends_on=("preflight",)),
            Step("wait_for_clone", wait_for_clone, depends_on=("clone",)),
            Step("configure", configure, depends_on=("wait_for_clone",)),
            Step("resize_disk", resize_disk, depends_on=("configure",)),
            Step("wait_for_resize", wait_for_resize, depends_on=("resize_disk",)),
            Step("verify", verify, depends_on=("wait_for_resize",)),
        ]
    )
