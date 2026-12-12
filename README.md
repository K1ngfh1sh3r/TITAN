# TITAN

**Total Infrastructure Transformation and Automation Network**

Infrastructure Automation & Orchestration Platform.

TITAN is a Python-based infrastructure automation and orchestration platform designed to deploy, configure, secure and operate an enterprise-like infrastructure running on Proxmox VE.

The project aims to automate the complete infrastructure lifecycle, from initial hypervisor configuration to network segmentation, identity management, service deployment, monitoring, VPN access and backup operations.

The long-term objective is to require only an initial Proxmox VE installation and a validated configuration before TITAN takes control of the deployment process.

> **Project status:** Active development — foundational components implemented. Full infrastructure orchestration is planned.

---

## Table of Contents

- [Project objectives](#project-objectives)
- [Current implementation](#current-implementation)
- [Planned capabilities](#planned-capabilities)
- [Network architecture](#network-architecture)
- [Technology stack](#technology-stack)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Command-line interface](#command-line-interface)
- [Development and testing](#development-and-testing)
- [Security](#security)
- [Repository structure](#repository-structure)
- [Roadmap](#roadmap)
- [License](#license)

## Project objectives

TITAN is designed around the following objectives:

- Automate infrastructure deployment and configuration.
- Enforce network segmentation and security policies.
- Centralize identity and access management.
- Deploy services consistently and reproducibly.
- Automate monitoring, logging and backup operations.
- Provide a professional command-line interface.
- Detect failures and stop safely when an operation cannot proceed.
- Minimize manual intervention throughout the infrastructure lifecycle.

## Current implementation

The initial development phase focuses on the Python foundation and secure Proxmox integration.

| Component | Status |
|---|---|
| Python project structure and CLI | Implemented |
| YAML configuration management | Implemented |
| Pydantic configuration validation | Implemented |
| VLAN configuration validation | Implemented |
| Proxmox API HTTP client | Implemented |
| Proxmox TLS certificate verification | Implemented |
| Proxmox API connectivity diagnostics | Implemented |
| Unit tests | Implemented |
| Proxmox VM provisioning from templates | Implemented |
| OPNsense API client and network discovery | Implemented |
| OPNsense VLAN planning and provisioning | Implemented |
| OPNsense firewall rule discovery | Partial (read-only) |
| Firewall policy enforcement and reconciliation | Planned |
| Full virtual machine lifecycle orchestration | Planned |
| Identity and directory services | Planned |
| WireGuard deployment | Planned |
| Monitoring and centralized logging | Planned |
| Automated backup and restoration | Planned |

## Planned capabilities

The target infrastructure will include:

1. Automated Proxmox VE preparation and resource provisioning.
2. OPNsense configuration through its API.
3. VLAN deployment and firewall policy enforcement.
4. Samba Active Directory deployment and configuration.
5. Automated virtual machine and service provisioning.
6. WireGuard VPN deployment.
7. Centralized monitoring and logging.
8. Automated backup and restoration procedures.
9. Infrastructure validation and operational diagnostics.

These capabilities represent the project target and are not all implemented yet.

## Network architecture

TITAN uses a segmented network architecture based on dedicated VLANs.

| VLAN | Name | Network | Purpose |
|---:|---|---|---|
| 10 | MANAGEMENT | `10.20.10.0/24` | Infrastructure administration |
| 20 | DEVELOPMENT | `10.20.20.0/24` | Development workstations |
| 30 | BUSINESS | `10.20.30.0/24` | Business workstations |
| 40 | SERVERS | `10.20.40.0/24` | Internal servers |
| 50 | DMZ | `10.20.51.0/24` | Exposed services |
| 60 | MONITORING | `10.20.60.0/24` | Monitoring and centralized logs |
| 70 | BACKUP | `10.20.70.0/24` | Backup infrastructure |
| 80 | GUEST | `10.20.80.0/24` | Guest network |


OPNsense is intended to provide routing, firewall enforcement and inter-VLAN segmentation.

The network configuration follows a default-deny security principle: communication between network segments should be explicitly authorized.

## Technology stack

| Technology | Intended role |
|---|---|
| Python | Automation engine and CLI |
| Typer | Command-line interface |
| Pydantic | Configuration validation |
| HTTPX | API communication |
| PyYAML | YAML configuration parsing |
| Proxmox VE | Virtualization platform |
| Terraform | Infrastructure provisioning |
| Ansible | Operating system and service configuration |
| Cloud-init | Virtual machine initialization |
| OPNsense | Routing and firewall |
| Samba Active Directory | Identity management and DNS |
| WireGuard | Secure remote access |
| Prometheus | Metrics collection |
| Grafana | Monitoring dashboards |
| Loki | Log aggregation |
| Restic | Backup and restoration |

## Architecture

TITAN is designed as a modular orchestration platform.

Its main components are:

- **CLI:** User interface for configuration, diagnostics and orchestration.
- **Core:** Configuration loading, validation and shared application logic.
- **Providers:** Interfaces to external infrastructure platforms such as Proxmox VE and OPNsense.
- **Modules:** Functional components for networking, virtualization, identity, monitoring, VPN and backup.
- **Orchestrator:** Intended to coordinate deployment operations and dependencies.
- **Security:** Intended to centralize security-related controls and validation.

The architecture is designed to separate infrastructure providers from the automation logic, making individual components easier to test and maintain.

## Design principles

- Automation by default.
- Idempotent operations.
- Secure handling of secrets.
- Explicit validation and error handling.
- Structured logging and traceability.
- Modular and maintainable architecture.
- Reproducible deployments.
- Tested backup and restoration procedures.

## Prerequisites

The current development environment requires:

- Linux environment.
- Python 3.13 or newer.
- Git.
- Access to a Proxmox VE server for live API integration tests.
- A Proxmox API token for authenticated API operations.

## Installation

Clone the repository:

```bash
git clone https://github.com/K1ngfh1sh3r/TITAN.git
cd TITAN
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install TITAN and its development dependencies:

```bash
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Check the CLI:

```bash
titan --help
titan version
```

## Configuration

Create a local configuration file:

```bash
titan init
```

By default, TITAN creates:

```text
config/titan.yaml
```

The example configuration is stored in:

```text
config/titan.example.yaml
```

Edit the local configuration and provide the environment-specific values:

- Proxmox API endpoint.
- Proxmox node name.
- Proxmox storage.
- Network bridge names.
- VLAN configuration.
- TLS certificate configuration, if required.

Validate the configuration:

```bash
titan validate
```

A successful validation confirms that the configuration can be loaded and satisfies the current validation rules.

Configuration validation does not establish a connection to Proxmox.

## Command-line interface

TITAN currently provides the following commands:

| Command | Description |
|---|---|
| `titan --help` | Display available commands |
| `titan version` | Display TITAN version |
| `titan init` | Create a local configuration |
| `titan validate` | Validate the configuration |
| `titan proxmox --help` | Display Proxmox commands |
| `titan proxmox status` | Check Proxmox API connectivity and cluster information |

### Proxmox API diagnostics

The Proxmox provider uses API token authentication.

Set the token ID:

```bash
export TITAN_PROXMOX_TOKEN_ID='titan@pve!automation'
```

Enter the token secret without displaying it or placing it directly in shell history:

```bash
read -rsp "Proxmox token secret: " TITAN_PROXMOX_TOKEN_SECRET
echo
export TITAN_PROXMOX_TOKEN_SECRET
```

Check the API connection:

```bash
titan proxmox status
```

The command retrieves the Proxmox version and node information and checks that the configured node exists in the cluster.

After the diagnostic, remove the credentials from the current shell:

```bash
unset TITAN_PROXMOX_TOKEN_ID
unset TITAN_PROXMOX_TOKEN_SECRET
```

Use a dedicated API token with only the permissions required for the operation.

## Development and testing

Activate the development environment:

```bash
source .venv/bin/activate
```

Run the unit tests:

```bash
pytest -v
```

Run tests with coverage:

```bash
pytest --cov=titan --cov-report=term-missing
```

Check code quality with Ruff:

```bash
ruff check .
```

The project uses:

- Pytest for automated testing.
- Ruff for linting.
- Mypy for static type checking.

## Security

Security is a core design principle of TITAN.

The project follows these practices:

- HTTPS for Proxmox API communication.
- TLS certificate verification.
- Support for a custom Proxmox CA certificate.
- API token authentication.
- Validation of configuration input.
- Explicit error handling.
- Separation of local configuration from tracked example files.

Never commit the following to the repository:

- Passwords.
- API token secrets.
- Private keys.
- Environment-specific credentials.
- Sensitive Terraform state files.

The local configuration file and environment-specific certificates must remain excluded from version control.

## Repository structure

```text
TITAN/
├── ansible/
│   ├── inventory/
│   ├── playbooks/
│   └── roles/
├── certificates/
├── cloud-init/
├── config/
│   └── titan.example.yaml
├── docs/
│   ├── architecture/
│   ├── network/
│   └── operations/
├── terraform/
├── tests/
│   ├── integration/
│   └── unit/
├── titan/
│   ├── cli/
│   ├── core/
│   ├── modules/
│   ├── orchestrator/
│   ├── providers/
│   ├── security/
│   └── validation/
├── pyproject.toml
└── README.md
```

## Roadmap

The project is being developed incrementally.

- [x] Initial Python project scaffold.
- [x] Command-line interface foundation.
- [x] YAML configuration management.
- [x] Configuration validation.
- [x] Proxmox API client for version and node diagnostics.
- [x] TLS certificate verification.
- [x] Proxmox API diagnostics.
- [x] Initial unit test suite.
- [ ] Automated Proxmox hypervisor preparation and resource discovery.
- [x] Proxmox VM provisioning from templates.
- [x] VM preflight and post-provisioning verification.
- [x] OPNsense API client and authentication.
- [x] OPNsense interface, assignment and VLAN discovery.
- [x] OPNsense network comparison and VLAN planning.
- [x] OPNsense VLAN provisioning.
- [x] OPNsense firewall rule discovery (read-only).
- [ ] Firewall rule creation, modification and deletion.
- [ ] Firewall policy enforcement and reconciliation.
- [x] Cloud-Init configuration (user, SSH key and networking).
- [ ] Full virtual machine lifecycle orchestration.
- [ ] Identity and directory services.
- [ ] WireGuard deployment.
- [ ] Monitoring and centralized logging.
- [ ] Backup and restoration automation.
- [ ] End-to-end infrastructure deployment.

## License

No license has been assigned yet. The project is currently maintained as a private development repository.
