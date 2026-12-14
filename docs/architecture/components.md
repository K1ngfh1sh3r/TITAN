# TITAN — Component Architecture

## 1. Introduction

TITAN is organized into modular components designed to separate command-line interaction, configuration management, infrastructure providers and functional infrastructure operations.

This document describes the current software structure and distinguishes implemented capabilities from planned components.

## 2. Component overview

The application is organized around the following components:

| Component | Location | Responsibility | Status |
|---|---|---|---|
| CLI | `titan/cli/` | Command-line interface and command dispatch | Implemented |
| Core | `titan/core/` | Configuration loading, models and validation | Implemented |
| Proxmox provider | `titan/providers/proxmox/` | Proxmox API communication | Implemented |
| OPNsense provider | `titan/providers/opnsense/` | OPNsense API communication and operations | Partial |
| Orchestrator | `titan/orchestrator/` | Cross-module workflow coordination | Scaffolded |
| Network module | `titan/modules/network/` | Network discovery, planning and VLAN operations | Partial |
| Virtualization module | `titan/modules/virtualization/` | VM preflight and provisioning | Partial |
| Identity module | `titan/modules/identity/` | Identity and directory services | Planned |
| VPN module | `titan/modules/vpn/` | VPN deployment and management | Planned |
| Monitoring module | `titan/modules/monitoring/` | Monitoring and centralized logging | Planned |
| Backup module | `titan/modules/backup/` | Backup and recovery workflows | Planned |
| Security | `titan/security/` | Shared security capabilities | Scaffolded |
| Validation | `titan/validation/` | Additional validation capabilities | Scaffolded |

The status describes the current implementation, not the intended final architecture.

## 3. Command-line interface

The CLI is implemented with Typer and provides the main interface for operating TITAN.

### 3.1 General commands

| Command | Description |
|---|---|
| `titan version` | Display the application version. |
| `titan init` | Initialize a local configuration file. |
| `titan validate` | Validate the TITAN configuration. |

### 3.2 Proxmox commands

| Command | Description |
|---|---|
| `titan proxmox status` | Check Proxmox API connectivity and cluster information. |
| `titan proxmox inventory` | Retrieve Proxmox infrastructure inventory. |

The Proxmox status and inventory operations are diagnostic/read-oriented operations.

### 3.3 Virtualization commands

| Command | Description |
|---|---|
| `titan vm preflight --spec PATH` | Check prerequisites for a VM provisioning specification. |
| `titan vm provision --spec PATH` | Provision a VM from a Proxmox template. |

VM operations accept a specification file describing the requested virtual machine.

### 3.4 OPNsense commands

Network operations:

| Command | Description |
|---|---|
| `titan opnsense config` | Inspect OPNsense configuration information. |
| `titan opnsense get` | Retrieve information through the OPNsense API. |
| `titan opnsense network discover` | Discover network-related OPNsense state. |
| `titan opnsense network plan` | Compare desired network configuration with live state. |
| `titan opnsense network plan-vlans` | Plan missing VLANs without applying changes. |
| `titan opnsense network create-vlans` | Plan or create missing VLANs. |

Firewall operations:

| Command | Description |
|---|---|
| `titan opnsense firewall discover` | Discover firewall rules. |
| `titan opnsense firewall create --spec PATH` | Plan or create a TITAN-managed firewall rule. |
| `titan opnsense firewall update UUID --spec PATH` | Plan or update a TITAN-managed firewall rule. |
| `titan opnsense firewall delete UUID` | Plan or delete a TITAN-managed firewall rule. |
| `titan opnsense firewall apply` | Explicitly apply pending firewall changes. |

Configuration-dependent commands accept `--config` or `-c`.

Firewall write operations use dry-run by default. The `--apply` option explicitly authorizes execution and requires CLI confirmation.

VLAN creation also requires `--apply` and explicit confirmation. The `plan-vlans` and `plan` commands are read-only.

## 4. Core component

Location: `titan/core/`

The core component provides shared application configuration and validation.

Current responsibilities include:

- Loading YAML configuration files.
- Validating configuration through Pydantic models.
- Validating network-related parameters.
- Checking VLAN identifiers, names and subnet constraints.
- Resolving configured certificate paths.
- Checking configured certificate file availability.

The core configuration models include the project, Proxmox, network and VLAN configuration structures.

The example configuration is provided in `config/titan.example.yaml`.

## 5. Infrastructure providers

Providers isolate communication with external infrastructure platforms from the functional modules.

### 5.1 Proxmox provider

Location: `titan/providers/proxmox/`

The Proxmox provider implements the API client used to communicate with Proxmox VE.

Implemented capabilities include:

- Authenticated API communication.
- TLS certificate verification.
- Custom CA certificate support.
- API version retrieval.
- Cluster node retrieval.
- Connection timeout handling.
- API error handling.

The provider supplies the API access used by the virtualization module.

VM provisioning workflows belong to the virtualization module and should not be confused with the responsibilities of the API client.

### 5.2 OPNsense provider

Location: `titan/providers/opnsense/`

The OPNsense provider implements API communication and firewall/network operations.

Implemented capabilities include:

- API authentication.
- HTTPS communication.
- TLS certificate verification.
- Custom CA certificate support.
- Interface discovery.
- Interface assignment discovery.
- VLAN discovery.
- Firewall rule discovery.
- Creation of TITAN-managed firewall rules.
- Modification of TITAN-managed firewall rules.
- Deletion of TITAN-managed firewall rules.
- Explicit application of pending firewall changes.
- Read-only network comparison.
- VLAN planning.
- Creation of missing VLANs.

#### Firewall ownership and safety

TITAN-managed firewall rules are identified by the `[TITAN]` description prefix.

Before modifying or deleting a rule, the provider checks that the rule is managed by TITAN.

Rules not identified as TITAN-managed are protected from modification and deletion. An unclassified rule is not automatically considered managed.

Firewall operations require a complete inventory and verification of the target rule before a write operation is performed.

The CLI uses dry-run by default for firewall write operations. Actual execution requires `--apply` and explicit confirmation.

Applying pending firewall changes is a separate operation. Firewall CRUD operations do not automatically apply or reload the firewall configuration.

Complete firewall policy reconciliation and end-to-end network segmentation enforcement are not implemented.

## 6. Functional modules

### 6.1 Network module

Location: `titan/modules/network/`

The network module contains network-related operations.

Current capabilities include:

- Comparing desired network configuration with discovered OPNsense state.
- Planning missing VLANs.
- Creating missing VLANs through the OPNsense provider.

The module does not currently implement complete network policy reconciliation or end-to-end segmentation enforcement.

**Status: partial.**

### 6.2 Virtualization module

Location: `titan/modules/virtualization/`

The virtualization module provides VM preflight and template-based provisioning workflows.

Implemented provisioning capabilities include:

- VM specification handling.
- Prerequisite checks.
- Proxmox template cloning.
- CPU and memory configuration.
- Network bridge and VLAN configuration.
- Cloud-Init user and SSH key configuration.
- IP configuration.
- Disk expansion.
- Asynchronous task handling.
- Post-provisioning verification.

The implemented workflow provisions a VM from an existing template. It does not represent complete lifecycle management or automatic preparation of every possible Proxmox environment.

**Status: partial.**

### 6.3 Identity module

Location: `titan/modules/identity/`

Intended responsibilities:

- Directory services deployment.
- Identity management.
- Centralized authentication integration.

**Status: planned.**

### 6.4 VPN module

Location: `titan/modules/vpn/`

Intended responsibilities:

- VPN deployment.
- Remote access configuration.
- WireGuard integration.

**Status: planned.**

### 6.5 Monitoring module

Location: `titan/modules/monitoring/`

Intended responsibilities:

- Infrastructure monitoring.
- Service health monitoring.
- Centralized logging.

**Status: planned.**

### 6.6 Backup module

Location: `titan/modules/backup/`

Intended responsibilities:

- Backup configuration.
- Backup execution.
- Recovery workflows.
- Backup validation.

**Status: planned.**

## 7. Orchestration

Location: `titan/orchestrator/`

The orchestrator is intended to coordinate operations across infrastructure providers and functional modules.

The target architecture includes:

- Workflow planning.
- Dependency management.
- Ordered execution of infrastructure operations.
- Error handling.
- Coordination between modules.
- Final deployment validation.

**Status: scaffolded.**

A global orchestration engine and complete cross-module deployment workflow are not implemented. Existing VM and OPNsense operations are exposed through their respective CLI and module workflows.

## 8. Security and validation foundations

### 8.1 Security

Location: `titan/security/`

The package is reserved for shared security-related functionality.

Security controls currently implemented in other components include:

- TLS verification for supported API clients.
- Custom CA certificate support.
- Environment-based API credentials.
- Explicit authorization for sensitive write operations.
- Ownership checks for TITAN-managed firewall rules.

The security package itself remains scaffolded. Its presence does not imply that a complete centralized security framework has been implemented.

### 8.2 Validation

Location: `titan/validation/`

The package is intended to contain additional validation capabilities.

Current configuration validation is implemented in `titan/core/`, using Pydantic models.

The validation package remains scaffolded.

## 9. Testing strategy

The project uses automated tests to validate implemented functionality.

The test strategy includes:

- Unit tests for configuration and validation.
- Unit tests for provider behavior.
- Tests for API response handling and error conditions.
- Tests for network planning and firewall operations.
- Tests for virtualization workflows.
- CLI behavior and command validation.

Automated tests do not replace integration testing against real Proxmox and OPNsense infrastructure.

## 10. Related documentation

- [Architecture Overview](overview.md)
- [Deployment Workflow](deployment-workflow.md)
- [IP Addressing Plan](../network/ip-addressing-plan.md)
