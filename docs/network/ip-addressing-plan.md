# TITAN — IP Addressing Plan

## 1. Purpose

This document defines the target IPv4 addressing convention for the
TITAN infrastructure.

It establishes a consistent allocation policy across all eight VLANs. The LAN management and WireGuard networks are separate routed networks, not VLANs.

This document describes the target architecture. Gateway addresses,
DHCP scopes and static assignments must be validated during network
deployment before being considered operational.

## 2. General addressing convention

All current VLANs use a /24 IPv4 subnet.

The following allocation convention applies:

| Range | Purpose |
|---|---|
| .1 | Default gateway |
| .2 - .9 | Network equipment and infrastructure |
| .10 - .49 | Critical infrastructure and services |
| .50 - .199 | Clients or additional servers, depending on VLAN |
| .200 - .254 | Future reservations and expansion |

The network address (.0) and broadcast address (.255) are not
assignable to hosts.

## 3. VLAN addressing plan

| VLAN ID | Name | Subnet | Gateway target | Addressing policy |
|---|---|---|---|---|
| 10 | MANAGEMENT | 10.20.10.0/24 | 10.20.10.1 | Reserved/static or DHCP reservations |
| 20 | DEVELOPMENT | 10.20.20.0/24 | 10.20.20.1 | DHCP clients |
| 30 | BUSINESS | 10.20.30.0/24 | 10.20.30.1 | DHCP clients |
| 40 | SERVERS | 10.20.40.0/24 | 10.20.40.1 | Static addressing |
| 50 | DMZ | 10.20.51.0/24 | 10.20.51.1 | Static addressing |
| 60 | MONITORING | 10.20.60.0/24 | 10.20.60.1 | Static addressing |
| 70 | BACKUP | 10.20.70.0/24 | 10.20.70.1 | Static addressing |
| 80 | GUEST | 10.20.80.0/24 | 10.20.80.1 | DHCP clients |


## 4. Client VLANs

### DEVELOPMENT — VLAN 20

- Subnet: 10.20.20.0/24
- Gateway target: 10.20.20.1
- DHCP allocation target: 10.20.20.50 - 10.20.20.199
- Infrastructure reservations: 10.20.20.2 - 10.20.20.49
- Future reservations: 10.20.20.200 - 10.20.20.254

### BUSINESS — VLAN 30

- Subnet: 10.20.30.0/24
- Gateway target: 10.20.30.1
- DHCP allocation target: 10.20.30.50 - 10.20.30.199
- Infrastructure reservations: 10.20.30.2 - 10.20.30.49
- Future reservations: 10.20.30.200 - 10.20.30.254

### GUEST — VLAN 80

- Subnet: 10.20.80.0/24
- Gateway target: 10.20.80.1
- DHCP allocation target: 10.20.80.50 - 10.20.80.199
- Infrastructure reservations: 10.20.80.2 - 10.20.80.49
- Future reservations: 10.20.80.200 - 10.20.80.254

Client devices obtain their addresses automatically through DHCP.
Infrastructure addresses must remain outside the dynamic DHCP pool.

## 5. Server and service VLANs

The following VLANs use static IP addressing for infrastructure,
servers and services:

- SERVERS (40)
- DMZ (50)
- MONITORING (60)
- BACKUP (70)

Recommended allocation:

| Range | Purpose |
|---|---|
| .1 | Gateway |
| .2 - .9 | Network infrastructure |
| .10 - .49 | Critical services |
| .50 - .199 | Additional servers and services |
| .200 - .254 | Future reservations |

Example for VLAN 40:

| Address | Intended role |
|---|---|
| 10.20.40.1 | Default gateway |
| 10.20.40.2 - 10.20.40.9 | Network infrastructure |
| 10.20.40.10 - 10.20.40.49 | Critical internal services |
| 10.20.40.50 - 10.20.40.199 | Additional servers |
| 10.20.40.200 - 10.20.40.254 | Future reservations |

Every static assignment must be documented and unique.

## 6. Management VLAN

VLAN 10 is reserved for infrastructure administration.

- Subnet: 10.20.10.0/24
- Gateway target: 10.20.10.1
- Infrastructure allocation: 10.20.10.2 - 10.20.10.49
- Additional reserved addresses: 10.20.10.50 - 10.20.10.254

Infrastructure devices should use static addresses or DHCP reservations.
Uncontrolled dynamic allocation is discouraged.

## 7. Routed LAN and WireGuard networks

The OPNsense LAN management network is separate from the VLAN
architecture:

- Subnet: 10.20.99.0/24
- OPNsense gateway: 10.20.99.1

WireGuard remote access uses its own routed network, not VLAN 99. The DMZ VLAN uses 10.20.51.0/24 specifically to avoid overlapping with the WireGuard network at 10.20.50.0/24:

- Subnet: 10.20.50.0/24
- Current WireGuard interface address: 10.20.50.1
- Peer allocation and routing are managed by WireGuard.

Neither network may overlap with a VLAN subnet or another routed
network. These values describe the intended addressing architecture;
they do not imply that all peer or firewall settings are deployed.

## 8. TITAN provisioning rules

The following rules define the target addressing policy for TITAN VM provisioning. They describe the intended deployment conventions and do not imply automatic classification of every VM by its VLAN:

1. Client VMs use DHCP by default.
2. Server and service VMs use static addressing.
3. Static configurations require an IP address with CIDR prefix and a gateway.
4. The gateway must belong to the configured subnet.
5. DNS servers may be specified explicitly.
6. Static addresses must not overlap with DHCP pools or existing assignments.
7. Every VM must be connected to the correct Proxmox bridge and VLAN tag.
8. SSH access should use public-key authentication.
9. Address assignments must be documented and reproducible.

## 9. Deployment validation

Before activating this addressing plan, deployment must verify:

- VLAN interfaces and routing on OPNsense.
- Gateway availability for each VLAN.
- DHCP scopes and exclusions.
- DNS server reachability.
- Proxmox VLAN-aware bridge configuration.
- Physical switch trunk configuration where applicable.
- Absence of duplicate IP addresses.
- Firewall policies between VLANs.

The values in this document are target conventions and do not prove
that these network services are already configured.

## 10. Change management

Any modification to:

- VLAN identifiers;
- subnet definitions;
- gateway addresses;
- DHCP allocation ranges;
- static IP assignments;

must be reflected in this document and in the corresponding TITAN
configuration files.

Changes must be validated before deployment.
