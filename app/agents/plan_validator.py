"""Validation of LLM/rule generated plans before anything is persisted."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from app.engine import dag_scheduler
from app.models.enums import RoleName
from app.schemas.plan import PlanStep, PlanValidationResult, WorkflowPlan
from app.tools.registry import TOOL_SPECS
from app.tools.base import ToolSpec


class PlanValidator:
    def __init__(
        self,
        *,
        catalog: dict[str, dict[str, Any]],
        permissions: set[str],
        max_steps: int = 20,
        roles: set[str] | None = None,
        tool_specs: dict[str, ToolSpec] | None = None,
    ) -> None:
        self.catalog = catalog
        self.permissions = permissions
        self.max_steps = max_steps
        self.roles = roles or {role.value for role in RoleName}
        self.tool_specs = tool_specs if tool_specs is not None else TOOL_SPECS

    def validate(self, raw_plan: WorkflowPlan | dict[str, Any]) -> PlanValidationResult:
        try:
            plan = (
                raw_plan
                if isinstance(raw_plan, WorkflowPlan)
                else WorkflowPlan.model_validate(raw_plan)
            )
        except ValidationError as exc:
            return PlanValidationResult(
                valid=False,
                errors=[
                    f"{'.'.join(str(p) for p in error['loc'])}: {error['msg']}"
                    for error in exc.errors()
                ],
            )

        errors: list[str] = []
        warnings: list[str] = []

        if len(plan.steps) > self.max_steps:
            errors.append(
                f"Plan has {len(plan.steps)} steps; maximum is {self.max_steps}"
            )

        keys = [step.step_key for step in plan.steps]
        if len(set(keys)) != len(keys):
            errors.append("step_key values must be unique")
        if keys and keys[0] != "step_1" and not any(
            step.step_key == "step_1" for step in plan.steps
        ):
            warnings.append("Step keys do not start at step_1")

        deps: dict[str, set[str]] = {}
        normalized_steps: list[PlanStep] = []
        for step in plan.steps:
            step_errors: list[str] = []
            catalog_item = self.catalog.get(step.tool_name)
            if not catalog_item:
                step_errors.append(
                    f"Tool {step.tool_name!r} is not present in tool_catalog"
                )
            elif not catalog_item.get("is_active", True):
                step_errors.append(f"Tool {step.tool_name!r} is inactive")
            else:
                required_permission = catalog_item["required_permission"]
                if required_permission not in self.permissions:
                    step_errors.append(
                        f"Role lacks permission {required_permission!r} required by "
                        f"tool {step.tool_name!r}"
                    )

            catalog_requires_approval = bool(
                catalog_item and catalog_item.get("requires_approval")
            )
            spec = self.tool_specs.get(step.tool_name)
            if spec:
                step_errors.extend(
                    f"{step.step_key}: {message}"
                    for message in spec.validate_plan_input(step.input_data)
                )

            requires_approval = step.requires_approval or catalog_requires_approval
            approval_role = step.approval_role
            approval_description = step.approval_description
            if requires_approval:
                preferred_role = spec.approval_role if spec else None
                if preferred_role:
                    if approval_role and approval_role != preferred_role:
                        warnings.append(
                            f"{step.step_key}: approval_role {approval_role!r} replaced "
                            f"by tool-required role {preferred_role!r}"
                        )
                    approval_role = preferred_role
                approval_role = approval_role or "manager"
                if approval_role not in self.roles:
                    step_errors.append(
                        f"{step.step_key}: unknown approval role {approval_role!r}"
                    )
                approval_description = approval_description or (
                    f"Approval required before running {step.tool_name}"
                )

            for parent in step.depends_on:
                if parent == step.step_key:
                    step_errors.append(f"{step.step_key}: step cannot depend on itself")
                elif parent not in keys:
                    step_errors.append(
                        f"{step.step_key}: depends on unknown step {parent!r}"
                    )

            deps[step.step_key] = set(step.depends_on)
            if step_errors:
                errors.extend(step_errors)

            normalized_steps.append(
                step.model_copy(
                    update={
                        "requires_approval": requires_approval,
                        "approval_role": approval_role if requires_approval else None,
                        "approval_description": (
                            approval_description if requires_approval else None
                        ),
                    }
                )
            )

        cycle = dag_scheduler.find_cycle(deps)
        if cycle:
            errors.append("Dependency cycle detected: " + " -> ".join(cycle))

        # Every upstream reference must point at an ancestor step, not merely any
        # step that happens to appear in the plan.
        if not cycle:
            for step in plan.steps:
                refs = dag_scheduler.refs_in(step.input_data)
                allowed = deps.get(step.step_key, set()) | dag_scheduler.ancestors(
                    step.step_key, deps
                )
                for ref in refs:
                    target = dag_scheduler.ref_step_key(ref)
                    if target not in keys:
                        errors.append(
                            f"{step.step_key}: reference {ref!r} targets unknown step "
                            f"{target!r}"
                        )
                    elif target not in allowed:
                        errors.append(
                            f"{step.step_key}: reference {ref!r} must depend on "
                            f"{target!r} (directly or transitively)"
                        )

        normalized_plan = plan.model_copy(update={"steps": normalized_steps})
        return PlanValidationResult(
            valid=not errors,
            errors=errors,
            warnings=warnings,
            plan=normalized_plan if not errors else None,
        )


def catalog_from_rows(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["tool_name"]: row for row in rows}
