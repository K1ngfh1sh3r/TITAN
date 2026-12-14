# TITAN — Deployment Workflow

## 1. Introduction

TITAN is designed to progressively automate the deployment and management of an enterprise-like infrastructure based on Proxmox VE and OPNsense.

This document describes the intended deployment workflow and identifies which operations are currently implemented.

The complete end-to-end deployment process is a target architecture. The current implementation provides selected configuration, discovery, network and virtualization operations through the command-line interface.

## 2. Deployment principles

The target deployment workflow follows these principles:

- **Configuration-driven:** infrastructure parameters are defined through YAML configuration and resource specifications.
- **Validation-first:** configuration and operation prerequisites should be checked before execution.
- **Incremental execution:** infrastructure operations are performed in identifiable stages.
- **Safety:** potentially disruptive operations require explicit authorization.
- **Traceability:** command output and errors should make operation results understandable.
- **Recovery awareness:** failed operations must be identified before dependent operations continue.

These principles describe the intended workflow. They do not imply that a global orchestration engine or automatic rollback mechanism is currently implemented.

## 3. Deployment workflow overview

The target deployment process is divided into the following phases:

1. Initialize the local TITAN configuration.
2. Validate configuration and resource specifications.
3. Check Proxmox connectivity and inventory.
4. Prepare the hypervisor environment.
5. Discover and configure network resources through OPNsense.
6. Provision virtual machines.
7. Deploy identity services.
8. Configure remote access and VPN services.
9. Deploy monitoring and centralized logging.
10. Configure backup and recovery.
11. Perform final infrastructure validation.

Only selected phases are currently implemented.

## 4. Phase 1 — Initialization

**Status: implemented.**

Initialize a local configuration file:

```bash
titan init
```

The command initializes the local TITAN configuration.

The repository provides an example configuration at:

```text
config/titan.example.yaml
```

The example can be used as the basis for an environment-specific configuration.

## 5. Phase 2 — Configuration validation

**Status: implemented.**

Validate the configuration:

```bash
titan validate --config config/titan.yaml
```

The configuration layer uses Pydantic models to validate application settings.

Validation includes:

- Required configuration fields.
- Supported configuration values.
- VLAN identifiers and names.
- Network subnet constraints.
- Subnet overlap checks.
- Configured certificate paths.

VM resource specifications are also checked through the VM preflight workflow.

## 6. Phase 3 — Proxmox connectivity and inventory

**Status: implemented.**

Check Proxmox connectivity:

```bash
titan proxmox status --config config/titan.yaml
```

Retrieve infrastructure inventory:

```bash
titan proxmox inventory --config config/titan.yaml
```

The Proxmox API client provides authenticated API communication, TLS verification, custom CA support and API error handling.

These operations are intended for diagnostics and inventory retrieval. They do not automatically prepare or reconfigure the hypervisor.

## 7. Phase 4 — Hypervisor preparation

**Status: planned.**

The target workflow may include:

- Hypervisor configuration inspection.
- Network bridge preparation.
- Storage readiness checks.
- Template availability checks.
- Resource capacity checks.
- Environment-specific prerequisite validation.

TITAN does not currently implement complete automatic preparation of a fresh Proxmox installation.

The initial Proxmox installation and any required manual host-level preparation remain outside the implemented automated workflow.

## 8. Phase 5 — Network discovery and configuration

**Status: partial.**

TITAN provides OPNsense API access and selected network operations.

### 8.1 Network discovery

Discover network-related OPNsense state:

```bash
titan opnsense network discover --config config/titan.yaml
```

### 8.2 Network comparison

Compare the desired TITAN network configuration with live OPNsense state:

```bash
titan opnsense network plan --config config/titan.yaml
```

This operation is read-only.

### 8.3 VLAN planning

Display missing VLANs without creating them:

```bash
titan opnsense network plan-vlans --config config/titan.yaml
```

### 8.4 VLAN creation

Plan or create missing VLANs:

```bash
titan opnsense network create-vlans --config config/titan.yaml
```

The command plans by default. Actual VLAN creation requires explicit authorization:

```bash
titan opnsense network create-vlans \
  --config config/titan.yaml \
  --apply
```

The CLI requests confirmation before performing the operation.

### 8.5 Firewall management

TITAN supports firewall rule discovery and CRUD operations for TITAN-managed rules.

Example discovery:

```bash
titan opnsense firewall discover --config config/titan.yaml
```

Firewall write operations use dry-run by default.

Creation example:

```bash
titan opnsense firewall create \
  --spec config/firewall/example.yaml \
  --config config/titan.yaml
```

Execution requires explicit authorization:

```bash
titan opnsense firewall create \
  --spec config/firewall/example.yaml \
  --config config/titan.yaml \
  --apply
```

Updates and deletions follow the same explicit-authorization principle.

Firewall rules managed by TITAN are identified by the `[TITAN]` description prefix. Ownership checks prevent TITAN from modifying or deleting rules that it does not manage.

Applying pending firewall changes is a separate operation:

```bash
titan opnsense firewall apply \
  --config config/titan.yaml \
  --apply
```

Complete firewall policy reconciliation, automatic segmentation enforcement and end-to-end connectivity validation remain planned.

## 9. Phase 6 — Virtual machine provisioning

**Status: implemented for template-based provisioning.**

TITAN supports VM preflight checks and provisioning from an existing Proxmox template.

Example VM specification:

```yaml
vmid: 200
name: debian-server
template_vmid: 9000
cores: 2
memory_mb: 2048
disk_gb: 20
storage: local-lvm
bridge: vmbr1
ciuser: titanadmin
ssh_public_key: REPLACE_WITH_YOUR_SSH_PUBLIC_KEY
vlan_id: 40
ip_mode: dhcp
```

The example file is located at:

```text
config/vms/debian-server.example.yaml
```

### 9.1 Preflight checks

Validate provisioning prerequisites:

```bash
titan vm preflight \
  --spec config/vms/debian-server.example.yaml \
  --config config/titan.yaml
```

### 9.2 Provisioning

Provision the VM:

```bash
titan vm provision \
  --spec config/vms/debian-server.example.yaml \
  --config config/titan.yaml
```

The provisioning workflow includes:

- VM specification validation.
- Proxmox template cloning.
- CPU and memory configuration.
- Network bridge and VLAN configuration.
- Cloud-Init user and SSH key configuration.
- IP configuration.
- Disk expansion.
- Asynchronous Proxmox task handling.
- Post-provisioning verification.

The provisioning workflow uses an existing template. It does not automatically install Proxmox, build every required template or deploy the complete infrastructure.

The implemented workflow leaves the provisioned VM stopped.

Full VM lifecycle management and automatic environment preparation remain planned.

## 10. Phase 7 — Identity services

**Status: planned.**

The target architecture includes identity and directory services.

Potential future capabilities include:

- Directory service deployment.
- Domain configuration.
- User and group management.
- Centralized authentication.
- Integration with infrastructure services.

No complete identity deployment workflow is currently implemented.

## 11. Phase 8 — VPN and remote access

**Status: planned.**

The target architecture includes remote access through VPN services, with WireGuard as a planned integration.

Potential future capabilities include:

- VPN service deployment.
- Peer configuration.
- Network routing integration.
- Access control.
- Connectivity validation.

No complete automated VPN deployment workflow is currently implemented.

## 12. Phase 9 — Monitoring and logging

**Status: planned.**

The target architecture includes infrastructure monitoring and centralized logging.

Potential future capabilities include:

- Host and VM monitoring.
- Service availability checks.
- Resource monitoring.
- Centralized log collection.
- Alerting and operational visibility.

No complete monitoring deployment workflow is currently implemented.

## 13. Phase 10 — Backup and recovery

**Status: planned.**

The target architecture includes backup and recovery capabilities.

Potential future capabilities include:

- Backup policy configuration.
- Scheduled backups.
- Backup integrity checks.
- Recovery workflows.
- Restoration validation.

No complete automated backup and recovery workflow is currently implemented.

## 14. Phase 11 — Final validation

**Status: planned.**

The target final validation phase should verify:

- Infrastructure availability.
- Network configuration consistency.
- Firewall policy correctness.
- VM provisioning state.
- Service availability.
- Remote access.
- Backup readiness.

A complete end-to-end infrastructure validation workflow is not currently implemented.

## 15. Error handling and operational safety

TITAN uses explicit checks and controlled operations to reduce the risk of unintended infrastructure changes.

Current safeguards include:

- Configuration validation before dependent operations.
- API connection and response error handling.
- TLS certificate verification.
- Custom CA support.
- VM provisioning preflight checks.
- Dry-run defaults for firewall write operations.
- Explicit authorization and confirmation for firewall changes.
- Ownership checks for TITAN-managed firewall rules.
- Separate application of pending firewall changes.

These safeguards apply to the implemented operations. They do not constitute a complete transaction, rollback or recovery framework.

## 16. Current implementation summary

| Capability | Status |
|---|---|
| Local configuration initialization | Implemented |
| YAML configuration validation | Implemented |
| Proxmox API connectivity checks | Implemented |
| Proxmox inventory retrieval | Implemented |
| OPNsense API communication | Implemented |
| OPNsense network discovery | Implemented |
| Network comparison and VLAN planning | Implemented |
| VLAN creation through OPNsense API | Implemented |
| Firewall rule discovery | Implemented |
| TITAN-managed firewall CRUD | Implemented |
| Explicit firewall apply operation | Implemented |
| VM provisioning preflight | Implemented |
| VM provisioning from templates | Implemented |
| Fresh hypervisor preparation | Planned |
| Global infrastructure orchestration | Planned |
| Complete firewall policy reconciliation | Planned |
| Identity services deployment | Planned |
| VPN deployment | Planned |
| Monitoring deployment | Planned |
| Backup and recovery automation | Planned |
| End-to-end infrastructure validation | Planned |

## 17. Related documentation

- [Architecture Overview](overview.md)
- [Component Architecture](components.md)
- [IP Addressing Plan](../network/ip-addressing-plan.md)
