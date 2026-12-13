# TITAN Deployment Workflow

## 1. Purpose

This document describes the deployment lifecycle managed by TITAN. It defines the expected execution order, component responsibilities, validation checkpoints, security requirements and failure handling.

The workflow distinguishes currently implemented capabilities from planned deployment features.

## 2. Deployment Principles

TITAN follows these principles:

- Configuration-driven deployment.
- Secure handling of credentials and secrets.
- Validation before infrastructure changes.
- Idempotent operations whenever possible.
- Explicit dependency management between components.
- Immediate stop when a blocking error occurs.
- Logging and reporting of deployment operations.
- No silent failure or uncontrolled partial deployment.

## 3. Deployment Lifecycle

The target deployment lifecycle consists of the following phases:

1. Initialization.
2. Configuration loading and validation.
3. Proxmox connectivity and pre-deployment checks.
4. Hypervisor preparation.
5. Network and firewall deployment.
6. Virtual machine provisioning.
7. Identity and infrastructure services.
8. VPN deployment.
9. Monitoring and logging deployment.
10. Backup configuration.
11. Final validation and deployment report.

## 4. Phase 1 - Initialization

### 4.1 Objectives

Prepare the TITAN execution environment and initialize the project configuration.

### 4.2 Operations

- Execute the TITAN CLI.
- Initialize the configuration file when required.
- Load the project configuration.
- Check that the configuration file is accessible.
- Verify that required environment variables are available.

### 4.3 Current Implementation

The following commands are implemented:

- `titan version`
- `titan init`
- `titan validate`

## 5. Phase 2 - Configuration Validation

### 5.1 Objectives

Validate all configuration parameters before connecting to or modifying the infrastructure.

### 5.2 Validation Checks

- Project configuration structure.
- Proxmox endpoint and node configuration.
- HTTPS-only Proxmox endpoint.
- VLAN identifiers and names.
- VLAN subnet uniqueness and overlap.
- CA certificate path and availability.
- Unknown configuration fields.
- Required deployment parameters.

### 5.3 Failure Conditions

Deployment must not proceed if configuration validation fails.

### 5.4 Current Implementation

Pydantic models and YAML configuration loading are implemented. The `titan validate` command performs configuration validation.

## 6. Phase 3 - Proxmox Connectivity

### 6.1 Objectives

Establish a secure connection to the Proxmox VE API and verify that the target hypervisor is reachable.

### 6.2 Operations

- Load Proxmox connection settings.
- Retrieve API credentials from environment variables.
- Initialize the Proxmox API client.
- Verify TLS certificate validation.
- Retrieve the Proxmox version.
- Retrieve available cluster nodes.
- Verify that the configured node exists.

### 6.3 Failure Conditions

Stop execution if:

- Credentials are missing or invalid.
- The API endpoint is unreachable.
- TLS verification fails.
- The API returns an error.
- The configured node cannot be found.

### 6.4 Current Implementation

The ProxmoxClient currently exposes read-only API operations for version and node retrieval. VM provisioning write operations are implemented separately through the virtualization module:

- Retrieve Proxmox version.
- Retrieve cluster nodes.
- Validate the configured node.

The `titan proxmox status` command exposes these checks.

## 7. Phase 4 - Hypervisor Preparation

### 7.1 Objectives

Prepare Proxmox VE for automated infrastructure deployment.

### 7.2 Planned Operations

- Verify storage availability.
- Verify network bridges.
- Check virtualization resources.
- Validate ISO and template availability.
- Verify required permissions.
- Prepare deployment resources.

### 7.3 Safety Requirements

- Never overwrite existing resources without an explicit policy.
- Check resource availability before provisioning.
- Report incompatible or missing resources.
- Stop if the hypervisor is not ready.

### 7.4 Implementation Status

Planned. Automated hypervisor preparation is not yet implemented.

## 8. Phase 5 - Network and Firewall Deployment

### 8.1 Objectives

Create the network architecture and enforce segmentation policies.

### 8.2 Planned Network Segments

| VLAN | Name | Subnet |
|---|---|---|
| 10 | MANAGEMENT | 10.20.10.0/24 |
| 20 | DEVELOPMENT | 10.20.20.0/24 |
| 30 | BUSINESS | 10.20.30.0/24 |
| 40 | SERVERS | 10.20.40.0/24 |
| 50 | DMZ | 10.20.51.0/24 |
| 60 | MONITORING | 10.20.60.0/24 |
| 70 | BACKUP | 10.20.70.0/24 |
| 80 | GUEST | 10.20.80.0/24 |

### 8.3 Operations

**Implemented:**

- Connect to the OPNsense API with authenticated HTTPS requests.
- Discover interfaces, interface assignments and existing VLANs.
- Compare the live network inventory with the desired TITAN configuration.
- Plan missing VLANs before applying changes.
- Create missing VLANs through the OPNsense API.
- Discover existing firewall rules.
- Create TITAN-managed firewall rules.
- Update TITAN-managed firewall rules.
- Delete TITAN-managed firewall rules.
- Apply pending firewall changes through an explicit CLI operation.

**Still planned:**

- Configure Proxmox network bridges and VLAN connectivity automatically.
- Automate interface assignment changes.
- Enforce and reconcile complete default-deny firewall policies.
- Validate segmentation through end-to-end network tests.

### 8.4 Safety Requirements

- Preserve management access during network changes.
- Validate firewall rules before applying them.
- Avoid exposing management interfaces to untrusted networks.
- Stop if network configuration cannot be validated.
- Require explicit authorization before firewall write operations.
- Protect firewall rules not managed by TITAN.
- Refuse ownership-sensitive operations when the firewall inventory is incomplete.
- Keep firewall rule modifications separate from applying pending changes.

### 8.5 Implementation Status

Partially implemented. OPNsense API access, network discovery, VLAN planning, VLAN provisioning and firewall rule CRUD for TITAN-managed rules are available.

Firewall write operations use dry-run by default through the CLI and require explicit confirmation through `--apply`.

Rules created by TITAN are marked with the `[TITAN]` description prefix. Provider-side ownership checks protect rules that are not managed by TITAN.

Applying pending firewall changes is a separate operation and is not performed automatically after CRUD operations.

Automated firewall policy enforcement, full network reconciliation and end-to-end segmentation validation remain planned.

## 9. Phase 6 - Virtual Machine Provisioning

### 9.1 Objectives

Provision the virtual machines required by the target infrastructure.

### 9.2 Implemented and Planned Operations

**Implemented:**

- Validate VM specifications and Proxmox prerequisites without changes.
- Clone a full VM from an existing Proxmox template.
- Configure VM name, CPU, memory and network bridge/VLAN.
- Configure Cloud-Init user, SSH key, IP mode and optional DNS servers.
- Grow the primary disk when the requested size exceeds its current size.
- Wait for asynchronous Proxmox tasks and verify the resulting configuration.
- Keep the provisioned VM stopped for an explicit, separate start decision.

**Still planned:**

- Automatically prepare the Proxmox hypervisor and create required templates.
- Manage the complete VM lifecycle, including start, stop, update and deletion.
- Verify guest operating system readiness and end-to-end network connectivity.

### 9.3 Safety Requirements

- Check VM identifier availability.
- Check storage and resource capacity.
- Avoid duplicate resource creation.
- Verify the result of each provisioning operation.

### 9.4 Implementation Status

Partially implemented. TITAN supports VM preflight, template cloning, resource and network configuration, Cloud-Init, disk expansion and post-provisioning verification. The VM remains stopped after provisioning. Automated hypervisor preparation and full VM lifecycle management remain planned.

## 10. Phase 7 - Identity and Infrastructure Services

### 10.1 Objectives

Deploy the services required by the enterprise environment.

### 10.2 Planned Services

- Directory services using Samba Active Directory.
- DNS.
- DHCP where required.
- Internal infrastructure services.
- Application and server workloads.

### 10.3 Planned Operations

- Provision the required virtual machines.
- Install and configure services.
- Configure network dependencies.
- Verify service availability.
- Validate service-to-service communication.

### 10.4 Implementation Status

Planned. Service deployment and identity orchestration are not yet implemented.

## 11. Phase 8 - VPN Deployment

### 11.1 Objectives

Provide secure remote access to authorized users and administrators.

### 11.2 Planned Operations

- Configure WireGuard.
- Define VPN network parameters.
- Configure peer identities.
- Apply firewall access policies.
- Verify tunnel establishment.
- Test access to authorized network segments.

### 11.3 Security Requirements

- Protect private keys.
- Restrict access according to least privilege.
- Never expose private keys in logs.
- Validate VPN routing and firewall policies.

### 11.4 Implementation Status

Planned. Automated VPN deployment is not yet implemented.

## 12. Phase 9 - Monitoring and Logging

### 12.1 Objectives

Provide visibility into infrastructure health and deployment operations.

### 12.2 Planned Operations

- Deploy monitoring components.
- Configure infrastructure health checks.
- Centralize relevant logs.
- Monitor critical services.
- Validate monitoring availability.

### 12.3 Implementation Status

Planned. Monitoring and logging orchestration are not yet implemented.

## 13. Phase 10 - Backup and Recovery

### 13.1 Objectives

Protect infrastructure configuration and data against failures.

### 13.2 Planned Operations

- Define backup policies.
- Configure backup storage.
- Schedule backup jobs.
- Verify backup completion.
- Document restoration procedures.
- Test recovery operations.

### 13.3 Safety Requirements

A backup must not be considered valid until its completion has been verified. Recovery procedures must be tested independently.

### 13.4 Implementation Status

Planned. Automated backup and recovery are not yet implemented.

## 14. Phase 11 - Final Validation

### 14.1 Objectives

Verify that the deployed infrastructure matches the requested configuration.

### 14.2 Planned Validation Checks

- Hypervisor availability.
- VM state.
- Network connectivity.
- VLAN segmentation.
- Firewall policy enforcement.
- Identity service availability.
- VPN connectivity.
- Monitoring availability.
- Backup status.

### 14.3 Deployment Report

The final report should include:

- Deployment status.
- Completed phases.
- Failed or skipped operations.
- Created resources.
- Validation results.
- Relevant logs and error details.

## 15. Error Handling and Recovery

TITAN must distinguish between recoverable and blocking errors.

### 15.1 Recoverable Errors

A recoverable error may be retried when the operation is safe to repeat and the retry policy explicitly allows it.

### 15.2 Blocking Errors

A blocking error must stop the deployment workflow.

Examples include:

- Invalid configuration.
- Missing credentials.
- Failed TLS verification.
- Unreachable infrastructure.
- Insufficient resources.
- Failed network validation.
- Unexpected API responses.

### 15.3 Partial Deployment

When a failure occurs after resources have been created:

- Stop subsequent deployment phases.
- Record completed operations.
- Report resources already created.
- Preserve diagnostic information.
- Avoid automatic destructive rollback unless explicitly designed and validated for the affected operation.

## 16. Security Requirements

All deployment phases must follow these requirements:

- Use secure authentication mechanisms.
- Keep secrets outside configuration files committed to Git.
- Enforce TLS verification.
- Apply least-privilege access.
- Validate inputs before executing operations.
- Avoid exposing credentials in logs or terminal output.
- Record relevant deployment events.
- Protect management access during network changes.

## 17. Current Implementation Status

| Capability | Status |
|---|---|
| CLI initialization | Implemented |
| YAML configuration loading | Implemented |
| Pydantic validation | Implemented |
| Proxmox API connection | Implemented |
| Proxmox version retrieval | Implemented |
| Proxmox node retrieval | Implemented |
| Hypervisor preparation | Planned |
| OPNsense API access and network discovery | Implemented |
| OPNsense VLAN planning and provisioning | Implemented |
| OPNsense firewall rule discovery | Implemented |
| TITAN-managed firewall rule CRUD | Implemented |
| Explicit OPNsense firewall apply operation | Implemented |
| Firewall policy enforcement and reconciliation | Planned |
| VM provisioning from templates | Implemented |
| Full VM lifecycle management | Planned |
| Identity services | Planned |
| VPN deployment | Planned |
| Monitoring and logging | Planned |
| Backup and recovery | Planned |
| End-to-end orchestration | Planned |

## 18. Related Documentation

- [Architecture Overview](overview.md)
- [Component Architecture](components.md)
