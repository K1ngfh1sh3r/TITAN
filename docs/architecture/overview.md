# TITAN — Architecture Overview

## 1. Introduction

TITAN (Total Infrastructure Transformation and Automation Network) is an
Infrastructure Automation & Orchestration Platform designed to deploy,
configure and manage an enterprise-like infrastructure.

The project aims to automate infrastructure operations from a Proxmox VE
hypervisor, using a centralized configuration and a Python command-line
interface.

TITAN is designed with a modular architecture to separate infrastructure
providers, orchestration logic and functional modules.

## 2. Architecture principles

The target architecture follows these principles:

- **Modularity:** each infrastructure domain has its own dedicated module.
- **Automation:** infrastructure operations are progressively automated.
- **Idempotency:** operations should be safe to execute repeatedly.
- **Security:** credentials and sensitive configuration must be handled securely.
- **Validation:** configuration and infrastructure parameters must be checked
  before execution.
- **Traceability:** operations should provide clear and structured feedback.
- **Resilience:** backup and recovery capabilities are part of the target design.

These principles describe the intended architecture. They are not all
implemented yet.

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
            OPN["OPNsense Provider<br/>Planned"]
        end

        subgraph MODULES["Functional Modules — Planned"]
            NET["Network"]
            VIRT["Virtualization"]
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

The CLI is implemented with Typer.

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

The orchestrator is intended to coordinate infrastructure deployment
and configuration workflows.

It will progressively connect providers and functional modules.

**Status:** architecture placeholder; orchestration workflows are not
implemented yet.

### 4.4 Infrastructure providers

Location: `titan/providers/`

Providers abstract communication with external infrastructure platforms.

#### Proxmox

Location: `titan/providers/proxmox/`

The Proxmox provider currently includes an HTTP API client.

Implemented capabilities include:

- API communication.
- TLS verification.
- Custom CA certificate support.
- API version retrieval.
- Cluster node retrieval.
- Error handling and connection timeouts.

#### OPNsense

Location: `titan/providers/opnsense/`

The OPNsense provider is reserved for future API integration.

**Status:** placeholder; API operations are not implemented yet.

### 4.5 Functional modules

Location: `titan/modules/`

Each module represents an infrastructure domain.

| Module | Intended responsibility | Status |
|---|---|---|
| `network/` | VLANs, addressing and firewall rules | Planned |
| `virtualization/` | Virtual machine lifecycle | Planned |
| `identity/` | Directory services and identity management | Planned |
| `vpn/` | Remote access and WireGuard | Planned |
| `monitoring/` | Monitoring and centralized logging | Planned |
| `backup/` | Backup and restoration workflows | Planned |

These directories currently provide the project structure only.

## 5. Configuration-driven architecture

TITAN uses a YAML configuration file as the intended central source
of infrastructure parameters.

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
| Infrastructure orchestration | Planned |
| OPNsense API integration | Planned |
| Automated VLAN and firewall configuration | Planned |
| Virtual machine provisioning | Planned |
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
| 50 | DMZ | 10.20.50.0/24 |
| 60 | MONITORING | 10.20.60.0/24 |
| 70 | BACKUP | 10.20.70.0/24 |
| 80 | GUEST | 10.20.80.0/24 |
| 99 | VPN | 10.20.99.0/24 |

This network design is defined in the example configuration.
Its automated deployment is part of the project roadmap.

## 8. Related documentation

- [Component Architecture](components.md)
- [Deployment Workflow](deployment-workflow.md)
