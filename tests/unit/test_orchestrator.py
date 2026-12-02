"""Unit tests for the TITAN orchestration engine."""

import pytest

from titan.orchestrator import (
    ExecutionContext,
    OrchestrationEngine,
    PlanValidationError,
    Step,
    StepStatus,
)


def test_single_step_executes_successfully() -> None:
    engine = OrchestrationEngine(
        [Step("prepare", lambda context: "ready")]
    )

    report = engine.run()

    assert report.succeeded
    assert report.results["prepare"].status == StepStatus.SUCCEEDED
    assert report.results["prepare"].output == "ready"


def test_dependencies_are_executed_in_correct_order() -> None:
    execution_order: list[str] = []

    engine = OrchestrationEngine(
        [
            Step(
                "deploy",
                lambda context: execution_order.append("deploy"),
                depends_on=("prepare",),
            ),
            Step(
                "prepare",
                lambda context: execution_order.append("prepare"),
            ),
        ]
    )

    report = engine.run()

    assert report.succeeded
    assert execution_order == ["prepare", "deploy"]


def test_step_outputs_are_available_to_dependent_steps() -> None:
    def deploy(context: ExecutionContext) -> str:
        return f"Deployed on {context.outputs['prepare']}"

    engine = OrchestrationEngine(
        [
            Step("prepare", lambda context: "node-pve"),
            Step("deploy", deploy, depends_on=("prepare",)),
        ]
    )

    report = engine.run()

    assert report.succeeded
    assert report.results["deploy"].output == "Deployed on node-pve"


def test_execution_stops_after_first_failure() -> None:
    execution_order: list[str] = []

    def fail(context: ExecutionContext) -> None:
        execution_order.append("fail")
        raise RuntimeError("Deployment failed")

    engine = OrchestrationEngine(
        [
            Step("first", fail),
            Step(
                "second",
                lambda context: execution_order.append("second"),
                depends_on=("first",),
            ),
            Step(
                "third",
                lambda context: execution_order.append("third"),
            ),
        ]
    )

    report = engine.run()

    assert report.failed
    assert not report.succeeded
    assert execution_order == ["fail"]
    assert report.results["first"].status == StepStatus.FAILED
    assert report.results["second"].status == StepStatus.SKIPPED
    assert report.results["third"].status == StepStatus.SKIPPED
    assert report.results["first"].error == "RuntimeError: Deployment failed"


def test_unknown_dependency_is_rejected() -> None:
    with pytest.raises(PlanValidationError, match="unknown step"):
        OrchestrationEngine(
            [Step("deploy", lambda context: None, depends_on=("missing",))]
        )


def test_circular_dependencies_are_rejected() -> None:
    with pytest.raises(PlanValidationError, match="Circular dependency"):
        OrchestrationEngine(
            [
                Step("first", lambda context: None, depends_on=("second",)),
                Step("second", lambda context: None, depends_on=("first",)),
            ]
        )


def test_duplicate_step_names_are_rejected() -> None:
    with pytest.raises(PlanValidationError, match="Duplicate step name"):
        OrchestrationEngine(
            [
                Step("prepare", lambda context: None),
                Step("prepare", lambda context: None),
            ]
        )



def test_empty_workflow_is_rejected() -> None:
    with pytest.raises(PlanValidationError, match="at least one step"):
        OrchestrationEngine([])


def test_execution_context_outputs_are_reset_between_runs() -> None:
    context = ExecutionContext(
        data={"target": "node-pve"},
        outputs={"stale_step": "old-result"},
    )
    engine = OrchestrationEngine(
        [Step("prepare", lambda ctx: ctx.data["target"])]
    )

    report = engine.run(context)

    assert report.succeeded
    assert context.data == {"target": "node-pve"}
    assert context.outputs == {"prepare": "node-pve"}
    assert "stale_step" not in context.outputs
