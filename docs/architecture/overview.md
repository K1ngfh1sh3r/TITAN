# TITAN — Architecture Overview

## 1. Introduction

TITAN (Total Infrastructure Transformation and Automation Network) is an Infrastructure Automation & Orchestration Platform designed to deploy, configure and manage an enterprise-like infrastructure.

The project aims to automate infrastructure operations from a Proxmox VE hypervisor, using a centralized configuration and a Python command-line interface.

TITAN is designed with a modular architecture to separate infrastructure providers, orchestration logic and functional modules.

## 2. Architecture principles

The target architecture follows these principles:

- **Modularity:** each infrastructure domain has its own dedicated module.
- **Automation:** infrastructure operations are progressively automated.
- **Idempotency:** operations should be safe to execute repeatedly.
- **Security:** credentials and sensitive configuration must be handled securely.
- **Validation:** configuration and infrastructure parameters must be checked before execution.
- **Traceability:** operations should provide clear and structured feedback.
- **Resilience:** backup and recovery capabilities are part of the target design.

These principles describe the intended architecture. They are not all implemented yet.

## 3. High-level architecture

The architecture is organized into several layers:

1. **CLI:** user interface and command entry point.
2. **Core:** configuration loading and application-wide settings.
3. **Orchestrator:** coordination of infrastructure operations.
4. **Providers:** communication with external infrastructure platforms.
5. **Modules:** functional infrastructure domains.
6. **Infrastructure:** the systems managed by TITAN.

### Architecture diagram

```mermaid
flowchart TB
    ADMIN["Administrator"]

    subgraph APP["TITAN Application"]
        CLI["CLI<br/>Typer"]
        CORE["Core<br/>Configuration and settings"]
        ORCH["Orchestrator<br/>Workflow coordination"]

        subgraph PROVIDERS["Infrastructure Providers"]
            PROX["Proxmox Provider<br/>API client"]
            OPN["OPNsense Provider<br/>Partial"]
        end

        subgraph MODULES["Functional Modules"]
            NET["Network<br/>Partial"]
            VIRT["Virtualization<br/>Partial"]
            ID["Identity"]
            VPN["VPN"]
            MON["Monitoring"]
            BACK["Backup"]
        end
    end

    subgraph INFRA["Managed Infrastructure — Target"]
        HYP["Proxmox VE"]
        FW["OPNsense"]
        VMS["Virtual Machines"]
        SERVICES["Infrastructure Services"]
    end

    ADMIN --> CLI
    CLI --> CORE
    CLI --> PROX
    CLI -.-> ORCH
    CORE -.-> ORCH
    ORCH -.-> PROVIDERS
    ORCH -.-> MODULES
    PROX --> HYP
    OPN -.-> FW
    NET -.-> FW
    VIRT -.-> VMS
    ID -.-> SERVICES
    VPN -.-> FW
    MON -.-> SERVICES
    BACK -.-> VMS
```

## 4. Application layers

### 4.1 Command-line interface

Location: `titan/cli/`

The CLI is the main entry point for administrators.

Current commands include:

- `titan version`: display the application version.
- `titan init`: initialize the local configuration.
- `titan validate`: validate the configuration file.
- `titan proxmox status`: check Proxmox API connectivity and cluster information.
- `titan proxmox inventory`: retrieve Proxmox infrastructure inventory.
- `titan vm preflight`: validate VM provisioning prerequisites.
- `titan vm provision`: provision a VM from a template.
- `titan opnsense config`: inspect OPNsense configuration.
- `titan opnsense get`: retrieve OPNsense API resources.
- `titan opnsense network discover`: discover network interfaces and VLANs.
- `titan opnsense network plan`: compare configured and discovered network state.
- `titan opnsense network plan-vlans`: plan VLAN creation.
- `titan opnsense network create-vlans`: create missing VLANs.
- `titan opnsense firewall discover`: discover OPNsense firewall rules.
- `titan opnsense firewall create`: plan or create a TITAN-managed firewall rule.
- `titan opnsense firewall update`: plan or update a TITAN-managed firewall rule.
- `titan opnsense firewall delete`: plan or delete a TITAN-managed firewall rule.
- `titan opnsense firewall apply`: apply pending firewall changes on OPNsense.

The CLI is implemented with Typer.

Firewall write operations use dry-run by default. The `--apply` option explicitly authorizes execution and the CLI requests confirmation before performing the operation.

### 4.2 Core configuration

Location: `titan/core/`

The core layer manages application-wide configuration.

Current responsibilities:

- Load YAML configuration files.
- Validate configuration using Pydantic models.
- Check network configuration constraints.
- Resolve and validate configured certificate paths.

### 4.3 Orchestrator

Location: `titan/orchestrator/`

The orchestrator package is intended to coordinate infrastructure deployment and configuration workflows across providers and modules.

**Status:** scaffolded. The VM provisioning workflow is implemented within the virtualization module, but the global orchestration engine and cross-module workflows remain planned.

### 4.4 Infrastructure providers

Location: `titan/providers/`

Providers abstract communication with external infrastructure platforms.

#### Proxmox

Location: `titan/providers/proxmox/`

The Proxmox provider exposes an authenticated HTTP API client used by TITAN to communicate with Proxmox VE.

Implemented provider capabilities include:

- API communication and TLS verification.
- Custom CA certificate support.
- API version and cluster node retrieval.
- Error handling and connection timeouts.
- Read-only infrastructure status and inventory operations.

VM template cloning, Cloud-Init configuration, disk expansion and post-provisioning verification are implemented in the virtualization module, which uses the Proxmox provider.

#### OPNsense

Location: `titan/providers/opnsense/`

The OPNsense provider communicates with the firewall through its API.

Implemented capabilities include:

- API authentication and HTTP communication.
- TLS certificate verification and custom CA support.
- Interface, assignment and VLAN discovery.
- Firewall rule discovery through the search endpoint.
- Firewall rule creation for TITAN-managed rules.
- Firewall rule modification for TITAN-managed rules.
- Firewall rule deletion for TITAN-managed rules.
- Explicit application of pending firewall changes.
- Read-only network comparison and VLAN planning.
- Creation of missing VLANs through the API.

Firewall rules created by TITAN are identified by the `[TITAN]` description prefix.

The provider performs ownership checks before modifying or deleting rules.

Before modifying or deleting a rule, TITAN requires a complete firewall inventory and verifies that the target rule exists and is managed by TITAN.

Rule creation uses ownership and inventory checks to prevent unintended changes.

Rules not managed by TITAN are protected from modification and deletion. Unclassified rules are not automatically considered managed.

Firewall write operations use dry-run by default through the CLI. The `--apply` option explicitly authorizes execution and requires CLI confirmation.

Applying pending changes is a separate operation. Firewall CRUD operations do not automatically reload the firewall configuration.

Automated firewall policy enforcement, complete policy reconciliation and end-to-end segmentation validation remain planned.

### 4.5 Functional modules

Location: `titan/modules/`

Each module represents an infrastructure domain.

| Module | Intended responsibility | Status |
|---|---|---|
| `network/` | Network discovery, VLAN planning and provisioning; complete firewall policy automation remains planned | Partial |
| `virtualization/` | Template-based VM provisioning; full lifecycle planned | Partial |
| `identity/` | Directory services and identity management | Planned |
| `vpn/` | Remote access and WireGuard | Planned |
| `monitoring/` | Monitoring and centralized logging | Planned |
| `backup/` | Backup and restoration workflows | Planned |

The network module includes discovery, planning and provisioning capabilities. The virtualization module provides VM preflight checks and template-based provisioning. Identity, VPN, monitoring and backup currently provide the project structure for future implementation.

## 5. Configuration-driven architecture

TITAN uses a YAML configuration file as the central source of application and infrastructure parameters. The configuration is loaded and validated before supported operations are executed.

Example configuration:

```yaml
project:
  name: TITAN
  environment: lab

proxmox:
  endpoint: "https://proxmox.example:8006"
  node: pve
  storage: local-lvm
  verify_ssl: true
```

## 6. Current implementation status

| Capability | Status |
|---|---|
| Python CLI | Implemented |
| YAML configuration loading | Implemented |
| Pydantic configuration validation | Implemented |
| VLAN configuration validation | Implemented |
| Proxmox API client | Implemented |
| TLS certificate verification | Implemented |
| Proxmox connectivity diagnostics | Implemented |
| Proxmox infrastructure inventory | Implemented |
| Infrastructure orchestration | Planned |
| OPNsense API client and network discovery | Implemented |
| OPNsense VLAN planning and provisioning | Implemented |
| OPNsense firewall rule discovery | Implemented |
| TITAN-managed firewall rule CRUD | Implemented |
| Explicit OPNsense firewall apply operation | Implemented |
| Firewall policy enforcement and reconciliation | Planned |
| VM provisioning from templates | Implemented |
| Identity services deployment | Planned |
| VPN deployment | Planned |
| Monitoring and centralized logging | Planned |
| Backup and restoration automation | Planned |

## 7. Target infrastructure

The target lab infrastructure is based on Proxmox VE and OPNsense.

The planned network segmentation includes:

| VLAN | Name | Subnet |
|---:|---|---|
| 10 | MANAGEMENT | 10.20.10.0/24 |
| 20 | DEVELOPMENT | 10.20.20.0/24 |
| 30 | BUSINESS | 10.20.30.0/24 |
| 40 | SERVERS | 10.20.40.0/24 |
| 50 | DMZ | 10.20.51.0/24 |
| 60 | MONITORING | 10.20.60.0/24 |
| 70 | BACKUP | 10.20.70.0/24 |
| 80 | GUEST | 10.20.80.0/24 |

This network design is defined in the example configuration. Its automated deployment is part of the project roadmap.

## 8. Related documentation

- [Component Architecture](components.md)
- [Deployment Workflow](deployment-workflow.md)
- [IP Addressing Plan](../network/ip-addressing-plan.md)
