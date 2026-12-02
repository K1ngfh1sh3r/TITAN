"""Sequential workflow execution engine."""

from collections.abc import Sequence

from titan.orchestrator.exceptions import PlanValidationError
from titan.orchestrator.models import (
    ExecutionContext,
    ExecutionReport,
    Step,
    StepResult,
    StepStatus,
)


class OrchestrationEngine:
    """Validate and execute a dependency-based workflow."""

    def __init__(self, steps: Sequence[Step]) -> None:
        self.steps = tuple(steps)
        if not self.steps:
            raise PlanValidationError("Workflow must contain at least one step.")

        self._steps_by_name: dict[str, Step] = {}

        for step in self.steps:
            if step.name in self._steps_by_name:
                raise PlanValidationError(
                    f"Duplicate step name: '{step.name}'."
                )
            self._steps_by_name[step.name] = step

        self._validate_dependencies()
        self._execution_order = self._build_execution_order()

    def _validate_dependencies(self) -> None:
        for step in self.steps:
            for dependency in step.depends_on:
                if dependency not in self._steps_by_name:
                    raise PlanValidationError(
                        f"Step '{step.name}' depends on unknown step "
                        f"'{dependency}'."
                    )

    def _build_execution_order(self) -> tuple[Step, ...]:
        visited: set[str] = set()
        visiting: set[str] = set()
        ordered: list[Step] = []

        def visit(name: str) -> None:
            if name in visiting:
                raise PlanValidationError(
                    f"Circular dependency detected at step '{name}'."
                )

            if name in visited:
                return

            visiting.add(name)
            step = self._steps_by_name[name]

            for dependency in step.depends_on:
                visit(dependency)

            visiting.remove(name)
            visited.add(name)
            ordered.append(step)

        for step in self.steps:
            visit(step.name)

        return tuple(ordered)

    def run(
        self,
        context: ExecutionContext | None = None,
    ) -> ExecutionReport:
        """Execute all steps sequentially and stop on the first failure."""

        execution_context = (
            context if context is not None else ExecutionContext()
        )
        execution_context.outputs.clear()

        results = {
            step.name: StepResult()
            for step in self.steps
        }

        failed_step: str | None = None

        for step in self._execution_order:
            result = results[step.name]

            if failed_step is not None:
                result.status = StepStatus.SKIPPED
                result.error = f"Skipped after failure in step '{failed_step}'."
                continue

            result.status = StepStatus.RUNNING

            try:
                output = step.action(execution_context)
                result.output = output
                result.status = StepStatus.SUCCEEDED
                execution_context.outputs[step.name] = output
            except Exception as exc:
                result.status = StepStatus.FAILED
                result.error = f"{type(exc).__name__}: {exc}"
                failed_step = step.name

        return ExecutionReport(results=results)
