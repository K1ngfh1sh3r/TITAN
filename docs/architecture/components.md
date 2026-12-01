# TITAN — Component Architecture

## 1. Purpose

This document describes the internal software architecture of TITAN
(Total Infrastructure Transformation and Automation Network).

It defines the responsibilities, boundaries, dependencies and current
implementation status of each major software component.

The architecture distinguishes between implemented components,
scaffolded packages and planned capabilities.

## 2. Component Overview

TITAN follows a modular architecture composed of five main layers:

- CLI Layer: user interaction and command execution.
- Core Layer: configuration loading and validation.
- Provider Layer: communication with infrastructure platforms.
- Orchestration Layer: coordination of infrastructure operations.
- Functional Modules: infrastructure capabilities such as networking,
  virtualization, identity, VPN, monitoring and backup.

Security and validation packages provide additional foundations for
future capabilities.

### 2.1 Current Component Structure

| Component | Package | Status |
|---|---|---|
| Command-line interface | titan.cli | Implemented |
| Configuration management | titan.core | Implemented |
| Proxmox provider | titan.providers.proxmox | Implemented, read-only |
| OPNsense provider | titan.providers.opnsense | Scaffolded |
| Orchestrator | titan.orchestrator | Scaffolded |
| Network module | titan.modules.network | Scaffolded |
| Virtualization module | titan.modules.virtualization | Scaffolded |
| Identity module | titan.modules.identity | Scaffolded |
| VPN module | titan.modules.vpn | Scaffolded |
| Monitoring module | titan.modules.monitoring | Scaffolded |
| Backup module | titan.modules.backup | Scaffolded |
| Security package | titan.security | Scaffolded |
| Validation package | titan.validation | Scaffolded |

## 3. CLI Layer

**Package:** `titan.cli`

**Main file:** `titan/cli/main.py`

The CLI is the main user-facing interface of TITAN.
It is built with Typer and uses Rich for terminal output.

### 3.1 Implemented Commands

| Command | Responsibility |
|---|---|
| `titan version` | Display the application version |
| `titan init` | Create a local configuration from the example file |
| `titan validate` | Load and validate the TITAN configuration |
| `titan proxmox status` | Check Proxmox API connectivity and cluster information |

### 3.2 Responsibilities

The CLI is responsible for:

- Parsing command-line arguments and options.
- Loading configuration when required.
- Retrieving credentials from environment variables.
- Calling the relevant core and provider components.
- Displaying results and errors.
- Returning non-zero exit codes when operations fail.

The CLI does not directly implement infrastructure provisioning.

### 3.3 Proxmox Status Workflow

The `titan proxmox status` command:

1. Reads the Proxmox API token ID and secret from environment variables.
2. Loads and validates the TITAN configuration.
3. Creates a Proxmox client.
4. Retrieves Proxmox version information.
5. Retrieves the cluster node list.
6. Verifies that the configured node exists.
7. Displays the connection status and node information.

This command performs read-only operations.

## 4. Core Layer

**Package:** `titan.core`

**Main file:** `titan/core/config.py`

The Core Layer centralizes configuration models and configuration loading.

It uses Pydantic for data validation and PyYAML for YAML parsing.

### 4.1 Configuration Models

| Model | Responsibility |
|---|---|
| `ProjectConfig` | Project name and environment |
| `ProxmoxConfig` | Proxmox endpoint, node, storage, bridges and TLS settings |
| `VLANConfig` | VLAN identifier, name, subnet and purpose |
| `NetworkConfig` | Network policy and VLAN definitions |
| `TITANConfig` | Root configuration model |

### 4.2 Validation Rules

The current configuration layer enforces:

- Rejection of unknown configuration fields.
- HTTPS-only Proxmox endpoints.
- VLAN identifiers between 1 and 4094.
- Unique VLAN identifiers.
- Unique VLAN names.
- Non-overlapping VLAN subnets.
- Resolution of relative custom CA certificate paths.
- Existence of configured custom CA certificate files.

### 4.3 Configuration Loading

The `load_config()` function:

1. Expands the configuration path.
2. Resolves it to an absolute path.
3. Checks that the file exists.
4. Parses the YAML document.
5. Checks that the root object is a mapping.
6. Resolves and verifies the custom CA certificate path when configured.
7. Validates the resulting data with `TITANConfig`.

The function returns a validated `TITANConfig` instance.

## 5. Provider Layer

**Package:** `titan.providers`

Providers encapsulate communication with external infrastructure platforms.

They isolate platform-specific API interactions from the CLI and future orchestration logic.

### 5.1 Proxmox Provider

**Package:** `titan.providers.proxmox`

**Main file:** `titan/providers/proxmox/client.py`

**Status:** Implemented, read-only.

The Proxmox provider currently exposes the `ProxmoxClient` class.

#### Responsibilities

- Establish HTTPS communication with the Proxmox VE REST API.
- Authenticate using Proxmox API tokens.
- Configure TLS certificate verification.
- Support a custom CA certificate.
- Apply request timeouts.
- Retrieve Proxmox version information.
- Retrieve cluster node information.
- Normalize communication and API errors.

#### Authentication

The client uses the Proxmox API token authentication header.

Credentials are supplied by the CLI through these environment variables:

- `TITAN_PROXMOX_TOKEN_ID`
- `TITAN_PROXMOX_TOKEN_SECRET`

The client rejects empty credentials and credentials containing
surrounding whitespace.

#### TLS Security

TLS verification is enabled by default through the configuration.

A custom CA certificate can be supplied.
A custom CA certificate cannot be used when TLS verification is disabled.

#### Current API Operations

| Method | API endpoint | Operation |
|---|---|---|
| `get_version()` | `/version` | Retrieve Proxmox VE version |
| `get_nodes()` | `/nodes` | Retrieve cluster nodes |

The current provider does not create, modify or delete infrastructure resources.

### 5.2 Proxmox Error Handling

The provider defines a dedicated exception hierarchy:

| Exception | Responsibility |
|---|---|
| `ProxmoxError` | Base provider exception |
| `ProxmoxConnectionError` | Connection failures |
| `ProxmoxTLSError` | TLS verification or negotiation failures |
| `ProxmoxTimeoutError` | Request timeout failures |
| `ProxmoxAPIError` | HTTP errors and invalid API responses |

This separation allows higher layers to handle provider failures consistently.

### 5.3 OPNsense Provider

**Package:** `titan.providers.opnsense`

**Status:** Scaffolded.

The package exists but currently contains no implemented API client.

Planned responsibilities include:

- OPNsense API authentication.
- Firewall configuration.
- VLAN management.
- Interface management.
- Firewall rule management.
- Network service configuration.

These capabilities are not currently implemented.

## 6. Orchestration Layer

**Package:** `titan.orchestrator`

**Status:** Scaffolded.

The orchestration layer is intended to coordinate infrastructure operations
across multiple providers and functional modules.

Its future responsibilities include:

- Reading validated infrastructure configuration.
- Defining deployment order and dependencies.
- Coordinating provider operations.
- Managing execution results.
- Handling blocking failures.
- Supporting idempotent infrastructure operations.

No orchestration engine is currently implemented.

## 7. Functional Modules

**Package:** `titan.modules`

Functional modules are intended to group infrastructure capabilities
by responsibility.

Each module currently contains only its package initialization file.

| Module | Package | Planned responsibility |
|---|---|---|
| Network | `titan.modules.network` | VLANs, addressing and firewall policies |
| Virtualization | `titan.modules.virtualization` | VM provisioning and lifecycle |
| Identity | `titan.modules.identity` | Directory services and identity management |
| VPN | `titan.modules.vpn` | WireGuard deployment and configuration |
| Monitoring | `titan.modules.monitoring` | Monitoring, metrics and centralized logging |
| Backup | `titan.modules.backup` | Backup, retention and restoration |

These modules are architectural placeholders.
Their infrastructure operations are not yet implemented.

## 8. Security and Validation Packages

### 8.1 Security

**Package:** `titan.security`

**Status:** Scaffolded.

This package is reserved for shared security-related functionality.

Potential responsibilities include:

- Secret-handling utilities.
- Security policy enforcement.
- Secure defaults.
- Credential protection.

No dedicated security implementation currently exists in this package.

### 8.2 Validation

**Package:** `titan.validation`

**Status:** Scaffolded.

This package is reserved for validation logic that may be shared
across infrastructure modules.

Current configuration validation is implemented in `titan.core.config`.

## 9. Component Communication

The current implementation has direct interactions between the CLI,
the Core Layer and the Proxmox provider.

The future architecture will introduce orchestration between providers
and functional modules.

### 9.1 Current Communication Flow

```mermaid
flowchart TD
    USER[Administrator] --> CLI[TITAN CLI]
    CLI --> CORE[Core Configuration]
    CLI --> PROX[Proxmox Provider]
    CORE --> CONFIG[YAML Configuration]
    PROX --> API[Proxmox VE REST API]
```

### 9.2 Target Communication Flow

The target architecture introduces an orchestration layer between the CLI,
infrastructure providers and functional modules.

```mermaid
flowchart TD
    USER[Administrator] --> CLI[TITAN CLI]
    CLI --> CORE[Core Configuration]
    CLI --> ORCH[Orchestration Layer]
    ORCH --> PROX[Proxmox Provider]
    ORCH --> OPS[OPNsense Provider]
    ORCH --> NET[Network Module]
    ORCH --> VM[Virtualization Module]
    ORCH --> ID[Identity Module]
    ORCH --> VPN[VPN Module]
    ORCH --> MON[Monitoring Module]
    ORCH --> BACKUP[Backup Module]
    PROX --> PVE[Proxmox VE]
    OPS --> FW[OPNsense Firewall]
    NET --> FW
    VM --> PVE
```

This diagram represents the intended architecture.
It does not describe the current implementation.

## 10. Testing Strategy

TITAN uses pytest for automated testing.

The current test suite covers:

- Configuration loading and validation.
- VLAN configuration constraints.
- Custom CA certificate handling.
- Proxmox CLI behavior.
- Proxmox API client operations.
- Authentication and error handling.
- TLS verification and timeout handling.

The current test suite contains 24 collected tests.

Tests are organized under the `tests/unit/` directory.

## 11. Implementation Roadmap

The architecture will evolve incrementally.

| Component | Current status | Next objective |
|---|---|---|
| CLI | Implemented | Extend command coverage |
| Core configuration | Implemented | Extend infrastructure models |
| Proxmox provider | Read-only implementation | Add resource management |
| OPNsense provider | Scaffolded | Implement API client |
| Orchestrator | Scaffolded | Implement execution engine |
| Network module | Scaffolded | Automate VLANs and firewall policies |
| Virtualization module | Scaffolded | Automate VM lifecycle |
| Identity module | Scaffolded | Deploy directory services |
| VPN module | Scaffolded | Automate WireGuard |
| Monitoring module | Scaffolded | Deploy monitoring and logging |
| Backup module | Scaffolded | Implement backup and restoration |
| Security package | Scaffolded | Centralize security utilities |
| Validation package | Scaffolded | Add shared validation logic |

Implementation priorities may change according to project constraints
and integration dependencies.

## 12. Related Documentation

- [Architecture Overview](overview.md)
- [Deployment Workflow](deployment-workflow.md)
