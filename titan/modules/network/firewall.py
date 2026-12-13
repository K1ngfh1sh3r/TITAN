
"""Validated firewall rule specifications."""

import ipaddress
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OPNsenseFirewallRuleSpec(BaseModel):
    """Validated specification for an OPNsense firewall rule."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    description: str = Field(min_length=1, max_length=248)
    interface: str = Field(min_length=1, max_length=64)
    action: Literal["pass", "block", "reject"] = "pass"
    direction: Literal["in", "out", "any"] = "in"
    ipprotocol: Literal["inet", "inet6", "inet46"] = "inet"
    protocol: str = "any"
    source_net: str = "any"
    source_port: str = ""
    destination_net: str = "any"
    destination_port: str = ""
    enabled: bool = True
    quick: bool = True
    sequence: int = Field(default=1, ge=1, le=999999)

    @field_validator("source_net", "destination_net")
    @classmethod
    def validate_network(cls, value: str) -> str:
        """Accept IP networks, individual IP addresses, or safe aliases."""
        if value.lower() == "any":
            return "any"

        try:
            ipaddress.ip_network(value, strict=False)
            return value
        except ValueError:
            pass

        if not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
            raise ValueError("Invalid network address or alias")

        return value

    @field_validator("protocol")
    @classmethod
    def validate_protocol(cls, value: str) -> str:
        """Restrict protocol values to supported OPNsense conventions."""
        allowed = {
            "any", "TCP", "UDP", "TCP/UDP", "ICMP",
            "ICMPv6", "GRE", "ESP", "AH", "IPv6",
        }
        if value not in allowed:
            raise ValueError("Unsupported firewall protocol")
        return value

    @field_validator("source_port", "destination_port")
    @classmethod
    def validate_port(cls, value: str) -> str:
        """Validate a port or port range."""
        if not value:
            return value

        parts = value.split(":")
        if len(parts) > 2:
            raise ValueError("Invalid port range")

        for part in parts:
            if not part.isdigit() or not 1 <= int(part) <= 65535:
                raise ValueError("Invalid port")

        if len(parts) == 2 and int(parts[0]) > int(parts[1]):
            raise ValueError("Invalid port range")

        return value
