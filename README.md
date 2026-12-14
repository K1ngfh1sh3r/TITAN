# TITAN

**Infrastructure Automation & Orchestration Platform**

TITAN is a Python-based infrastructure automation project designed to progressively automate the deployment, configuration and management of small and medium-sized IT infrastructures.

The project focuses on infrastructure discovery, configuration validation, virtualization provisioning and network security automation through API-driven integrations with Proxmox VE and OPNsense.

TITAN is designed around a modular architecture, explicit configuration, provider separation and safety mechanisms intended to make infrastructure operations predictable and auditable.

> **Project status:** Active development. Core configuration, Proxmox integration, VM provisioning and selected OPNsense network and firewall operations are implemented. Full infrastructure orchestration remains under development.

---

## Table of Contents

- [Objectives](#objectives)
- [Current Capabilities](#current-capabilities)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Command Line Interface](#command-line-interface)
- [Virtual Machine Provisioning](#virtual-machine-provisioning)
- [OPNsense Integration](#opnsense-integration)
- [Firewall Safety Model](#firewall-safety-model)
- [Network Architecture](#network-architecture)
- [Testing and Code Quality](#testing-and-code-quality)
- [Security Considerations](#security-considerations)
- [Project Structure](#project-structure)
- [Roadmap](#roadmap)
- [Limitations](#limitations)

---

## Objectives

TITAN aims to provide a configurable automation platform capable of managing infrastructure components through a consistent interface.

Its long-term objectives include:

- Discovering existing infrastructure resources.
- Validating infrastructure configuration before execution.
- Provisioning virtual machines from reusable templates.
- Managing network configuration through provider APIs.
- Automating selected firewall operations.
- Applying infrastructure changes through explicit and controlled workflows.
- Progressively reconciling desired infrastructure state with observed state.
- Supporting different infrastructure environments without relying on fixed resource assumptions.

The project is intended to evolve from individual automation modules into a more comprehensive infrastructure orchestration platform.

---

## Current Capabilities

The following capabilities are implemented in the current codebase.

| Component | Current capabilities | Status |
|---|---|---|
| CLI | Command groups, configuration initialization and validation | Implemented |
| Configuration | YAML loading, Pydantic models and configuration validation | Implemented |
| Proxmox provider | API connectivity, TLS configuration and cluster information | Implemented |
| Proxmox inventory | Cluster resource discovery | Implemented |
| Virtualization module | Template-based VM provisioning and verification | Implemented |
| OPNsense provider | Authenticated API communication and network discovery | Implemented |
| Network module | Desired-state comparison and VLAN planning/provisioning | Partial |
| Firewall provider | Firewall rule discovery and TITAN-managed CRUD operations | Implemented |
| Firewall safety | Ownership checks, dry-run planning and explicit apply workflow | Implemented |
| Orchestrator | Architectural foundation | Not yet implemented |
| Identity, VPN, monitoring and backup | Future integration areas | Planned |

Implementation status refers to the current project code, not to a guarantee that every operation has been validated against every possible production environment.

---

## Architecture

TITAN follows a modular architecture intended to separate configuration, infrastructure logic and provider-specific API communication.

### Main components

| Component | Responsibility |
|---|---|
| CLI | Exposes infrastructure operations through command-line commands |
| Core | Configuration loading, models and validation |
| Providers | Communication with external infrastructure platforms |
| Modules | Infrastructure-specific operations and desired-state logic |
| Orchestrator | Intended coordination layer for multi-component workflows |
| Security | Intended location for shared security mechanisms |
| Validation | Intended location for infrastructure validation workflows |

### Provider separation

Provider-specific communication is isolated from infrastructure modules.

For example:

- The Proxmox provider handles communication with the Proxmox VE API.
- The virtualization module implements VM provisioning workflows.
- The OPNsense provider handles firewall and network API communication.
- The network module handles network planning and related operations.

This separation is intended to make the platform easier to maintain and extend.

### Current architecture versus target architecture

The current implementation provides working individual modules and provider integrations.

The complete orchestration engine, automated infrastructure-wide reconciliation and end-to-end deployment workflow remain future development objectives.

See the architecture documentation:

- `docs/architecture/overview.md`
- `docs/architecture/components.md`
- `docs/architecture/deployment-workflow.md`

---

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.13+ | Main development language |
| Typer | Command-line interface |
| Rich | Terminal output |
| Pydantic | Configuration models and validation |
| PyYAML | YAML configuration loading |
| HTTPX | HTTP and API communication |
| Proxmox VE | Virtualization platform |
| OPNsense | Firewall and network platform |
| pytest | Automated testing |
| Ruff | Linting and formatting checks |
| mypy | Static type checking |

Additional technologies such as Cloud-Init, WireGuard, Samba AD, Prometheus, Grafana, Loki and Restic are considered for future infrastructure integrations. They should not be interpreted as fully automated TITAN components in the current release.

---

## Requirements

- Linux environment.
- Python 3.13 or newer.
- Git.
- Access to a Proxmox VE API for virtualization operations.
- Access to an OPNsense API for OPNsense operations.
- Appropriate API credentials and permissions.

Some operations require an existing Proxmox VM template and compatible storage and network configuration.

---

## Installation

Clone the repository:

```bash
git clone https://github.com/K1ngfh1sh3r/TITAN.git
cd TITAN
```

Create a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install TITAN and its development dependencies:

```bash
pip install --upgrade pip
pip install -e ".[dev]"
```

Verify the installation:

```bash
titan --help
titan version
```

If the virtual environment is not activated, use the executable directly:

```bash
.venv/bin/titan --help
```

---

## Configuration

TITAN uses YAML configuration files.

Initialize a local configuration:

```bash
titan init
```

By default, the command creates:

```text
config/titan.yaml
```

A custom destination can be specified:

```bash
titan init --config config/custom.yaml
```

Validate the configuration:

```bash
titan validate
```

Or specify a configuration file:

```bash
titan validate --config config/custom.yaml
```

### Example configuration

The repository provides an example configuration at:

```text
config/titan.example.yaml
```

A simplified example:

```yaml
project:
  name: TITAN
  environment: lab

proxmox:
  endpoint: "https://PROXMOX_HOST:8006"
  node: pve
  storage: local-lvm
  wan_bridge: vmbr0
  vlan_bridge: vmbr1
  verify_ssl: true
  ca_cert: null

opnsense:
  endpoint: "https://OPNSENSE_HOST"
  verify_ssl: true
  ca_cert: null

network:
  default_deny: true
  lan_subnet: 10.20.99.0/24
  wireguard_subnet: 10.20.50.0/24

  vlans:
    - id: 10
      name: MANAGEMENT
      subnet: 10.20.10.0/24
      purpose: Infrastructure administration

    - id: 20
      name: DEVELOPMENT
      subnet: 10.20.20.0/24
      purpose: Development workstations

    - id: 30
      name: BUSINESS
      subnet: 10.20.30.0/24
      purpose: Business workstations

    - id: 40
      name: SERVERS
      subnet: 10.20.40.0/24
      purpose: Internal servers

    - id: 50
      name: DMZ
      subnet: 10.20.51.0/24
      purpose: Exposed services

    - id: 60
      name: MONITORING
      subnet: 10.20.60.0/24
      purpose: Monitoring and centralized logs

    - id: 70
      name: BACKUP
      subnet: 10.20.70.0/24
      purpose: Backup infrastructure

    - id: 80
      name: GUEST
      subnet: 10.20.80.0/24
      purpose: Guest network
```

The example contains placeholder values. Adapt the endpoint, node, storage, bridges and certificate settings to the target environment.

### TLS and API credentials

TITAN supports TLS verification and optional custom CA certificate paths for its provider connections.

OPNsense API credentials are supplied through environment variables:

```bash
export TITAN_OPNSENSE_API_KEY="your-api-key"
export TITAN_OPNSENSE_API_SECRET="your-api-secret"
```

Do not commit real credentials, private keys or sensitive configuration files to version control.

---

## Command Line Interface

TITAN exposes infrastructure operations through the `titan` command.

### General commands

```bash
titan --help
titan version
titan init
titan validate
```

### Proxmox

Check API connectivity and cluster information:

```bash
titan proxmox status
```

Display the cluster resource inventory:

```bash
titan proxmox inventory
```

### Virtual machines

Validate provisioning prerequisites without making changes:

```bash
titan vm preflight --spec config/vms/debian-server.example.yaml
```

Provision a virtual machine:

```bash
titan vm provision --spec config/vms/debian-server.example.yaml
```

Execute without interactive confirmation:

```bash
titan vm provision --spec config/vms/debian-server.example.yaml --yes
```

### OPNsense

Inspect API configuration readiness:

```bash
titan opnsense config
```

Discover network interfaces, assignments and VLANs:

```bash
titan opnsense network discover
```

Compare the desired network configuration with the live OPNsense state:

```bash
titan opnsense network plan
```

Plan missing VLANs:

```bash
titan opnsense network plan-vlans
```

Plan or create missing VLANs:

```bash
titan opnsense network create-vlans
```

Discover firewall rules:

```bash
titan opnsense firewall discover
```

Create, update or delete TITAN-managed firewall rules using the dedicated commands:

```bash
titan opnsense firewall create --spec config/firewall/example.yaml
titan opnsense firewall update RULE_UUID --spec config/firewall/example.yaml
titan opnsense firewall delete RULE_UUID
```

The firewall write commands use a planning-first workflow. The `--apply` option explicitly requests the corresponding operation after confirmation.

Apply pending firewall changes:

```bash
titan opnsense firewall apply --apply
```

For the exact options of each command:

```bash
titan opnsense --help
titan opnsense network --help
titan opnsense firewall --help
```

---

## Virtual Machine Provisioning

TITAN includes a template-based VM provisioning workflow for Proxmox VE.

The provisioning module is designed to:

1. Validate the VM specification.
2. Check provisioning prerequisites.
3. Verify the availability of the required Proxmox resources.
4. Clone a virtual machine from an existing template.
5. Configure CPU and memory resources.
6. Configure storage and disk capacity.
7. Configure the network bridge and VLAN.
8. Apply Cloud-Init settings.
9. Configure the requested user and SSH public key.
10. Handle asynchronous Proxmox tasks.
11. Verify the resulting VM configuration.

The VM specification is provided as a YAML file.

Example:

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

An example specification is available at:

```text
config/vms/debian-server.example.yaml
```

Run the preflight validation before provisioning:

```bash
titan vm preflight --spec config/vms/debian-server.example.yaml
```

Then start provisioning:

```bash
titan vm provision --spec config/vms/debian-server.example.yaml
```

The provisioning workflow does not represent a complete VM lifecycle manager. Automated guest operating system configuration and application deployment are outside the current scope.

---

## OPNsense Integration

TITAN integrates with OPNsense through its API.

Current network-related capabilities include:

- Interface discovery.
- Interface assignment discovery.
- VLAN discovery.
- Desired-state network comparison.
- VLAN planning.
- Creation of missing VLANs.

Current firewall-related capabilities include:

- Firewall rule discovery.
- Creation of TITAN-managed rules.
- Updating TITAN-managed rules.
- Deletion of TITAN-managed rules.
- Explicit application of pending firewall changes.

The network and firewall modules are separate from the Proxmox provider.

The integration does not currently implement complete firewall policy reconciliation or end-to-end network segmentation enforcement.

---

## Firewall Safety Model

Firewall modifications can affect network availability and infrastructure security.

TITAN therefore uses a controlled workflow for its managed firewall operations.

### Planning before applying

Firewall create, update and delete operations support a planning-first workflow.

Changes are not automatically applied by default.

The `--apply` option explicitly requests the operation after confirmation.

Applying pending firewall changes is a separate operation.

### Ownership checks

TITAN-managed firewall rules use an ownership marker:

```text
[TITAN]
```

The provider checks ownership before modifying or deleting existing rules.

Rules that are not identified as TITAN-managed are protected from these managed update and deletion operations.

### Inventory safety

The provider requires a complete firewall inventory before performing ownership-sensitive operations.

This helps prevent unsafe modifications when the available rule inventory is incomplete.

### Scope

These safeguards apply to the implemented TITAN-managed firewall operations.

They do not constitute a complete firewall policy engine, automatic security policy enforcement system or full desired-state reconciliation mechanism.

---

## Network Architecture

The example network configuration separates VLAN-based networks from other routed networks.

### VLAN design

| VLAN ID | Name | Subnet | Purpose |
|---:|---|---|---|
| 10 | MANAGEMENT | 10.20.10.0/24 | Infrastructure administration |
| 20 | DEVELOPMENT | 10.20.20.0/24 | Development workstations |
| 30 | BUSINESS | 10.20.30.0/24 | Business workstations |
| 40 | SERVERS | 10.20.40.0/24 | Internal servers |
| 50 | DMZ | 10.20.51.0/24 | Exposed services |
| 60 | MONITORING | 10.20.60.0/24 | Monitoring and centralized logs |
| 70 | BACKUP | 10.20.70.0/24 | Backup infrastructure |
| 80 | GUEST | 10.20.80.0/24 | Guest network |

### Separate routed networks

The example configuration also defines:

| Network | Subnet | Purpose |
|---|---|---|
| Management LAN | 10.20.99.0/24 | Firewall and infrastructure management |
| WireGuard | 10.20.50.0/24 | VPN addressing |

These networks are not part of the eight-VLAN table.

### Address allocation convention

The documented addressing convention is:

| Address range | Intended use |
|---|---|
| `.1` | Default gateway |
| `.2 - .9` | Network infrastructure |
| `.10 - .49` | Critical infrastructure |
| `.50 - .199` | Servers or clients, depending on VLAN |
| `.200 - .254` | Future allocation |

The network plan is a target configuration and must be validated against the actual environment before deployment.

See:

- `docs/network/ip-addressing-plan.md`

---

## Testing and Code Quality

TITAN uses automated tests and static analysis to support code reliability.

### Run the test suite

```bash
pytest -q
```

### Run tests with coverage

```bash
pytest --cov=titan
```

### Run Ruff

```bash
ruff check .
```

### Run mypy

```bash
mypy titan
```

### Check Git whitespace errors

```bash
git diff --check
```

The project uses automated unit tests for its modules and providers.

Passing unit tests does not by itself establish successful integration with every Proxmox or OPNsense deployment. Live infrastructure testing remains necessary for environment-specific validation.

---

## Security Considerations

TITAN is designed with infrastructure safety and security in mind.

Current measures include:

- HTTPS-based provider communication.
- TLS certificate verification support.
- Optional custom CA certificates.
- API authentication through dedicated credentials.
- Structured configuration validation.
- Explicit firewall change application.
- Ownership checks for managed firewall rules.
- Separation between provider communication and infrastructure logic.

Operational recommendations:

- Use dedicated API accounts with restricted permissions.
- Avoid privileged credentials where possible.
- Keep secrets outside the repository.
- Protect private keys and certificate material.
- Review planned changes before applying them.
- Validate configuration against the target infrastructure.
- Test potentially disruptive operations in a lab environment first.

---

## Project Structure

The main project structure is organized around the following packages:

```text
TITAN/
├── config/
│   ├── firewall/
│   ├── vms/
│   └── titan.example.yaml
├── docs/
│   ├── architecture/
│   └── network/
├── titan/
│   ├── cli/
│   ├── core/
│   ├── modules/
│   ├── orchestrator/
│   ├── providers/
│   ├── security/
│   └── validation/
├── tests/
│   └── unit/
├── pyproject.toml
└── README.md
```

Some packages provide architectural foundations for future capabilities and do not yet contain complete implementations.

---

## Roadmap

The following areas represent future development objectives.

### Infrastructure orchestration

- Implement the orchestration engine.
- Coordinate multiple infrastructure modules.
- Introduce infrastructure-wide desired-state reconciliation.
- Improve recovery and idempotency across deployment workflows.

### Proxmox

- Extend hypervisor preparation and configuration.
- Expand VM lifecycle management.
- Improve support for different existing Proxmox environments.

### Network and security

- Extend network configuration management.
- Implement complete firewall policy reconciliation.
- Improve end-to-end network segmentation validation.
- Expand VPN automation.

### Infrastructure services

- Identity and directory services integration.
- Centralized monitoring and logging.
- Backup and recovery automation.
- Post-provisioning service configuration.

These objectives are not represented as completed features in the current implementation.

---

## Limitations

TITAN is an actively developed project and is not yet a complete production-ready infrastructure automation platform.

Current limitations include:

- No complete end-to-end orchestration engine.
- No universal automatic adaptation to arbitrary Proxmox environments.
- No complete infrastructure-wide desired-state reconciliation.
- No complete firewall policy enforcement engine.
- No fully automated identity, VPN, monitoring or backup deployment.
- No guarantee of compatibility with every Proxmox or OPNsense configuration.

The current implementation should be evaluated according to its implemented modules and validated operating conditions.

---

## License

No open-source license is currently specified.

All rights reserved unless otherwise stated by the repository owner.
