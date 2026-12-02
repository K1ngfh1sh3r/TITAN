"""Exceptions raised by the TITAN orchestration engine."""


class OrchestrationError(Exception):
    """Base exception for orchestration errors."""


class PlanValidationError(OrchestrationError):
    """Raised when a workflow plan is invalid."""
