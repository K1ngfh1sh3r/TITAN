"""Data models for the TITAN orchestration engine."""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class ExecutionContext:
    """Shared data and outputs available during an execution."""

    data: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Step:
    """A single operation in an orchestration workflow."""

    name: str
    action: Callable[[ExecutionContext], Any]
    depends_on: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Step name cannot be empty.")

        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError(f"Step '{self.name}' contains duplicate dependencies.")

        if self.name in self.depends_on:
            raise ValueError(f"Step '{self.name}' cannot depend on itself.")


@dataclass
class StepResult:
    """Execution result for one workflow step."""

    status: StepStatus = StepStatus.PENDING
    output: Any = None
    error: str | None = None


@dataclass
class ExecutionReport:
    """Complete report returned by an orchestration run."""

    results: dict[str, StepResult]

    @property
    def succeeded(self) -> bool:
        return all(
            result.status == StepStatus.SUCCEEDED
            for result in self.results.values()
        )

    @property
    def failed(self) -> bool:
        return any(
            result.status == StepStatus.FAILED
            for result in self.results.values()
        )
