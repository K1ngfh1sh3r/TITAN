"""Tests for the virtual machine provisioning CLI."""

from pathlib import Path

from typer.testing import CliRunner

from titan.cli import main
from titan.orchestrator import ExecutionReport, StepResult, StepStatus

runner = CliRunner()
CONFIG = Path("config/titan.example.yaml")


def create_spec(tmp_path: Path, **overrides: object) -> Path:
    """Create a temporary valid VM specification."""
    values: dict[str, object] = {
        "vmid": 200,
        "name": "debian-server",
        "template_vmid": 9000,
        "cores": 2,
        "memory_mb": 2048,
        "disk_gb": 20,
        "vlan_id": 40,
        "ip_mode": "dhcp",
        "ciuser": "titanadmin",
        "ssh_public_key": (
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest titanadmin"
        ),
    }
    values.update(overrides)

    spec_path = tmp_path / "vm.yaml"

    import yaml

    spec_path.write_text(
        yaml.safe_dump(values),
        encoding="utf-8",
    )
    return spec_path


def invoke_provision(spec_path: Path):
    return runner.invoke(
        main.app,
        [
            "vm",
            "provision",
            "--spec",
            str(spec_path),
            "--config",
            str(CONFIG),
        ],
    )


def set_credentials(monkeypatch) -> None:
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_ID", "test@pve!automation")
    monkeypatch.setenv("TITAN_PROXMOX_TOKEN_SECRET", "test-secret")


def test_provision_requires_credentials(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("TITAN_PROXMOX_TOKEN_ID", raising=False)
    monkeypatch.delenv("TITAN_PROXMOX_TOKEN_SECRET", raising=False)

    result = invoke_provision(create_spec(tmp_path))

    assert result.exit_code == 1
    assert "credentials are missing" in result.output


def test_provision_rejects_invalid_spec(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)

    spec_path = tmp_path / "invalid.yaml"
    spec_path.write_text("vmid: [invalid", encoding="utf-8")

    result = invoke_provision(spec_path)

    assert result.exit_code == 1
    assert "VM provisioning configuration failed" in result.output


def test_provision_rejects_unknown_vlan(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)

    result = invoke_provision(create_spec(tmp_path, vlan_id=999))

    assert result.exit_code == 1
    assert "VLAN 999 is not defined" in result.output


def test_provision_rejects_static_ip_outside_vlan(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)

    result = invoke_provision(
        create_spec(
            tmp_path,
            ip_mode="static",
            ip_address="10.20.30.10/24",
            gateway="10.20.30.1",
        )
    )

    assert result.exit_code == 1
    assert "Static IP address must belong to VLAN 40" in result.output


def test_provision_cancellation_does_not_create_provisioner(
    monkeypatch,
    tmp_path,
) -> None:
    set_credentials(monkeypatch)
    spec_path = create_spec(tmp_path)

    def unexpected_provisioner(**kwargs):
        raise AssertionError("Provisioner must not be created after cancellation.")

    monkeypatch.setattr(main, "ProxmoxProvisioner", unexpected_provisioner)
    monkeypatch.setattr(main.typer, "confirm", lambda *args, **kwargs: False)

    result = invoke_provision(spec_path)

    assert result.exit_code == 0
    assert "Provisioning cancelled" in result.output


def test_provision_success(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)
    spec_path = create_spec(tmp_path)

    class FakeProvisioner:
        def __init__(self, **kwargs) -> None:
            assert kwargs["token_id"] == "test@pve!automation"
            assert kwargs["token_secret"] == "test-secret"

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

    class FakeWorkflow:
        def run(self):
            return ExecutionReport(
                results={
                    "preflight": StepResult(status=StepStatus.SUCCEEDED),
                    "clone": StepResult(status=StepStatus.SUCCEEDED),
                    "verify": StepResult(status=StepStatus.SUCCEEDED),
                }
            )

    monkeypatch.setattr(main, "ProxmoxProvisioner", FakeProvisioner)
    monkeypatch.setattr(
        main,
        "build_vm_provisioning_workflow",
        lambda **kwargs: FakeWorkflow(),
    )
    monkeypatch.setattr(main.typer, "confirm", lambda *args, **kwargs: True)

    result = invoke_provision(spec_path)

    assert result.exit_code == 0
    assert "provisioned and verified" in result.output
    assert "still stopped" in result.output
    assert "test-secret" not in result.output


def test_provision_reports_workflow_failure(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)
    spec_path = create_spec(tmp_path)

    class FakeProvisioner:
        def __init__(self, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

    class FakeWorkflow:
        def run(self):
            return ExecutionReport(
                results={
                    "preflight": StepResult(
                        status=StepStatus.FAILED,
                        error="ProxmoxAPIError: VMID already exists",
                    ),
                    "clone": StepResult(
                        status=StepStatus.SKIPPED,
                        error="Skipped after failure in step 'preflight'.",
                    ),
                }
            )

    monkeypatch.setattr(main, "ProxmoxProvisioner", FakeProvisioner)
    monkeypatch.setattr(
        main,
        "build_vm_provisioning_workflow",
        lambda **kwargs: FakeWorkflow(),
    )
    monkeypatch.setattr(main.typer, "confirm", lambda *args, **kwargs: True)

    result = invoke_provision(spec_path)

    assert result.exit_code == 1
    assert "FAILED" in result.output
    assert "SKIPPED" in result.output
    assert "VMID already exists" in result.output
    assert "provisioned and verified" not in result.output


def invoke_preflight(spec_path: Path):
    return runner.invoke(
        main.app,
        [
            "vm",
            "preflight",
            "--spec",
            str(spec_path),
            "--config",
            str(CONFIG),
        ],
    )


def test_preflight_requires_credentials(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("TITAN_PROXMOX_TOKEN_ID", raising=False)
    monkeypatch.delenv("TITAN_PROXMOX_TOKEN_SECRET", raising=False)

    result = invoke_preflight(create_spec(tmp_path))

    assert result.exit_code == 1
    assert "credentials are missing" in result.output


def test_preflight_rejects_invalid_spec(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)

    spec_path = tmp_path / "invalid.yaml"
    spec_path.write_text("vmid: [invalid", encoding="utf-8")

    result = invoke_preflight(spec_path)

    assert result.exit_code == 1
    assert "VM preflight configuration failed" in result.output


def test_preflight_rejects_unknown_vlan(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)

    result = invoke_preflight(create_spec(tmp_path, vlan_id=999))

    assert result.exit_code == 1
    assert "VLAN 999 is not defined" in result.output


def test_preflight_rejects_static_ip_outside_vlan(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)

    result = invoke_preflight(
        create_spec(
            tmp_path,
            ip_mode="static",
            ip_address="10.20.30.10/24",
            gateway="10.20.30.1",
        )
    )

    assert result.exit_code == 1
    assert "Static IP address must belong to VLAN 40" in result.output


def test_preflight_success_without_modifications(monkeypatch, tmp_path) -> None:
    from types import SimpleNamespace

    set_credentials(monkeypatch)
    spec_path = create_spec(tmp_path)

    calls = []

    class FakeProvisioner:
        def __init__(self, **kwargs) -> None:
            assert kwargs["token_id"] == "test@pve!automation"
            assert kwargs["token_secret"] == "test-secret"

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def preflight(self, spec):
            calls.append(("preflight", spec.vmid))
            return SimpleNamespace(
                node="pve",
                template_vmid=9000,
                target_vmid=200,
                template_name="debian-13-cloudinit-template",
                storage="local-lvm",
                bridge="vmbr1",
                vlan_id=40,
            )

    monkeypatch.setattr(main, "ProxmoxProvisioner", FakeProvisioner)

    result = invoke_preflight(spec_path)

    assert result.exit_code == 0
    assert "Preflight successful" in result.output
    assert "No changes were made to Proxmox" in result.output
    assert "SUCCESS" in result.output
    assert calls == [("preflight", 200)]
    assert "test-secret" not in result.output


def test_preflight_reports_proxmox_failure(monkeypatch, tmp_path) -> None:
    set_credentials(monkeypatch)

    class FakeProvisioner:
        def __init__(self, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def preflight(self, spec):
            raise RuntimeError("Target VMID 200 already exists")

    monkeypatch.setattr(main, "ProxmoxProvisioner", FakeProvisioner)

    result = invoke_preflight(create_spec(tmp_path))

    assert result.exit_code == 1
    assert "VM preflight failed" in result.output
    assert "Target VMID 200 already exists" in result.output
    assert "Preflight successful" not in result.output
