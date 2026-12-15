"""Planning Agent.

LangGraph orchestrates four pure nodes: analyse -> detect missing info ->
generate a JSON plan -> validate it (with one optional LLM repair). The model
never receives tool bindings and never executes anything. When no LLM key is
configured, a deterministic planner produces the same strict JSON contract.

Business requirements are intentionally handled by rules when no model is
configured, so tests and demos are reproducible and never depend on a network
LLM.
"""

from __future__ import annotations

import logging
import re
from typing import Any, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from app.agents.plan_validator import PlanValidator, catalog_from_rows
from app.agents.prompts import SYSTEM_PROMPT, build_user_prompt
from app.core.config import get_settings
from app.models.enums import PlanStatus, RoleName
from app.schemas.plan import (
    LLMPlanResponse,
    MissingInfoQuestion,
    PlanningResult,
    WorkflowPlan,
)
from app.tools.registry import TOOL_SPECS

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_KNOWN_DEPARTMENTS = [
    "Customer Success",
    "People Operations",
    "Engineering",
    "Product",
    "Sales",
    "Marketing",
    "Finance",
    "Operations",
    "Design",
    "Legal",
    "Security",
    "Human Resources",
    "HR",
    "IT",
]
_NAME_STOPWORDS = {
    "the",
    "new",
    "employee",
    "hire",
    "a",
    "an",
    "please",
    "and",
    "for",
    "it",
    "hr",
}


class PlanningState(TypedDict, total=False):
    request: str
    permissions: list[str]
    catalog: list[dict[str, Any]]
    hints: dict[str, Any]
    intent: str
    entities: dict[str, Any]
    missing_info: list[dict[str, Any]]
    plan: dict[str, Any] | None
    errors: list[str]
    warnings: list[str]
    planner_source: str
    repair_count: int
    used_llm: bool
    result: dict[str, Any]


def _clean_name(value: str) -> str | None:
    value = re.sub(r"\([^)]*\)", "", value)
    value = value.strip(" \t\n,.;:-")
    value = re.sub(r"\b(?:email|department|start|role|title|in|as|starting)\b.*$", "", value, flags=re.I)
    value = re.sub(
        r"^(?:the\s+)?(?:new\s+)?(?:employee|hire)\s+", "", value, flags=re.I
    )
    value = value.strip(" \t\n,.;:-")
    words = value.split()
    if not words or len(words) > 4:
        return None
    if any(word.lower() in _NAME_STOPWORDS for word in words):
        return None
    if not re.fullmatch(r"[A-Za-z][A-Za-z.'\-]*(?:\s+[A-Za-z][A-Za-z.'\-]*){0,3}", value):
        return None
    return " ".join(word.capitalize() for word in words)


def _extract_name(text: str) -> str | None:
    patterns = [
        r"(?:full[_ ]name|employee[_ ]name|name)\s*[:=]\s*"
        r"([A-Za-z][A-Za-z .'\-]{1,60}?)"
        r"(?=\s*(?:,|;|\.|\n|$|email|department|start|role|title|in\b|as\b|starting\b))",
        r"(?:onboard(?:ing)?|new hire|new employee|hire|for)\s+"
        r"([A-Za-z][A-Za-z.'\-]*(?:\s+[A-Za-z][A-Za-z.'\-]*){0,3})"
        r"(?=\s*(?:\(|,|;|\.|$|\n|\bin\b|\bas\b|\bstarting\b|\bwith\b|\bemail\b|\bdepartment\b))",
        r"(?:named|called)\s+([A-Za-z][A-Za-z.'\-]*(?:\s+[A-Za-z][A-Za-z.'\-]*){0,3})",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.I):
            name = _clean_name(match.group(1))
            if name:
                return name
    return None


def _extract_department(text: str) -> str | None:
    explicit_patterns = [
        r"(?:department|dept)\s*[:=]\s*([A-Za-z][A-Za-z &/\-]{1,60}?)"
        r"(?=\s*(?:,|;|\.|$|starting|start|role|title|as\b|\bin\b|\band\b|\bwith\b))",
        r"\bin\s+(?:the\s+)?([A-Za-z][A-Za-z &/\-]{1,50}?)\s+(?:department|team)\b",
        r"\b(?:join|joining)\s+(?:the\s+)?([A-Za-z][A-Za-z &/\-]{1,50}?)\s+(?:department|team)\b",
        r"\bfor\s+the\s+([A-Za-z][A-Za-z &/\-]{1,50}?)\s+(?:department|team)\b",
        r"\bin\s+([A-Z][A-Za-z &/\-]{1,50}?)(?=\s*(?:,|;|\.|$|starting|start|as\b|\band\b|\bwith\b|\bto\b))",
    ]
    for pattern in explicit_patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            value = match.group(1).strip(" ,.;-/")
            value = re.split(
                r"\s+(?:and|with|starting|start|as|for|to|who)\s+",
                value,
                maxsplit=1,
                flags=re.I,
            )[0]
            value = re.sub(r"\s+(?:department|team)$", "", value, flags=re.I)
            if value:
                return value.title() if value.islower() else value
    for department in sorted(_KNOWN_DEPARTMENTS, key=len, reverse=True):
        match = re.search(
            rf"\b{re.escape(department)}\b(?!\s+(?:account|access|support|ticket))",
            text,
            flags=re.I,
        )
        if match:
            return department
    return None


def _extract_start_date(text: str) -> str | None:
    patterns = [
        r"(?:start[_ ]date|starts?)\s*[:=]\s*([A-Za-z0-9][A-Za-z0-9, /-]{2,40}?)"
        r"(?=\s*(?:,|;|\.|$|as\b|in\b))",
        r"\bstarting\s+(?:on\s+)?([A-Za-z0-9][A-Za-z0-9, /-]{2,40}?)"
        r"(?=\s*(?:,|;|\.|$|as\b|in\b))",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            return match.group(1).strip(" ,.;")
    return None


def _extract_title(text: str) -> str | None:
    patterns = [
        r"(?:title|role|position)\s*[:=]\s*([A-Za-z][A-Za-z /-]{1,60}?)"
        r"(?=\s*(?:,|;|\.|$|starting|start|in\b))",
        r"\bas\s+(?:a|an)\s+([A-Za-z][A-Za-z /-]{1,60}?)"
        r"(?=\s*(?:,|;|\.|$|starting|in\b|on\b))",
        r"\bas\s+([A-Za-z][A-Za-z /-]{1,60}?)"
        r"(?=\s*(?:,|;|\.|$|starting|in\b|on\b))",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            value = match.group(1).strip(" ,.;")
            value = re.sub(r"^(?:a|an)\s+", "", value, flags=re.I)
            return value
    return None


def _extract_failure_config(text: str) -> tuple[bool, int | None]:
    simulate = bool(
        re.search(
            r"simulate[_ ]failure\s*[:=]\s*(?:true|yes|1)|"
            r"simulate\s+(?:\d+\s+)?(?:email\s+)?failures?|"
            r"fail(?:_attempts)?\s*[:=]\s*\d+",
            text,
            flags=re.I,
        )
    )
    fail_attempts: int | None = None
    match = re.search(
        r"(?:fail[_ ]attempts|fail\s+attempts)\s*[:=]\s*(\d+)|"
        r"simulate\s+(\d+)\s+(?:email\s+)?failures?|"
        r"(\d+)\s+(?:simulated\s+)?(?:email\s+)?failures?",
        text,
        flags=re.I,
    )
    if match:
        value = next((group for group in match.groups() if group is not None), None)
        if value is not None:
            fail_attempts = int(value)
    return simulate, fail_attempts


def analyze_request(text: str, hints: dict[str, Any] | None = None) -> dict[str, Any]:
    hints = hints or {}
    lower = text.lower()
    emails = _EMAIL_RE.findall(text)
    email = hints.get("email") or (emails[0].lower() if emails else None)
    employee_id_match = re.search(
        r"\b(EMP-[A-Z0-9]{4,})\b|employee[_ ]id\s*[:=]\s*([A-Za-z0-9\-_]+)",
        text,
        flags=re.I,
    )
    employee_id = hints.get("employee_id")
    if not employee_id and employee_id_match:
        employee_id = employee_id_match.group(1) or employee_id_match.group(2)

    intent = str(hints.get("intent") or "").lower()
    wants_admin = bool(
        re.search(r"\b(?:admin|administrator)\s+access\b|\bgrant\s+admin\b", lower)
    )
    if re.search(r"without\s+admin|no\s+admin|not\s+admin", lower):
        wants_admin = False
    if not intent:
        if re.search(r"onboard|new hire|new employee|\bhire\b", lower):
            intent = "onboarding"
        elif wants_admin:
            intent = "admin_access"
        elif re.search(
            r"\bit\b.*\b(?:account|provision|access|setup)|\bprovision\b|\blaptop\b|"
            r"workspace account|corporate account",
            lower,
        ):
            intent = "it_provisioning"
        elif re.search(r"send\b.*\bemail\b|\bnotify\b|notification|email to", lower):
            intent = "notification"
        else:
            intent = "generic"

    needs_it = bool(
        re.search(
            r"\bit\b.*\b(?:account|provision|access|setup)|\bprovision\b|\blaptop\b|"
            r"workspace account|corporate account",
            lower,
        )
    )
    if re.search(r"without\s+(?:an?\s+)?it|no\s+it\s+account|skip\s+it|do not.*\bit\b", lower):
        needs_it = False

    simulate_failure, fail_attempts = _extract_failure_config(text)
    if "simulate_failure" in hints:
        simulate_failure = bool(hints["simulate_failure"])
    if "fail_attempts" in hints:
        fail_attempts = int(hints["fail_attempts"])

    entities: dict[str, Any] = {
        "full_name": hints.get("full_name") or _extract_name(text),
        "email": email,
        "department": hints.get("department") or _extract_department(text),
        "start_date": hints.get("start_date") or _extract_start_date(text),
        "title": hints.get("title") or _extract_title(text),
        "employee_id": employee_id,
        "system": hints.get("system")
        or (
            "Microsoft 365"
            if re.search(r"microsoft|office 365|m365", lower)
            else "Okta"
            if "okta" in lower
            else "Google Workspace"
        ),
        "needs_it": bool(hints.get("needs_it", needs_it)),
        "wants_admin": bool(hints.get("wants_admin", wants_admin)),
        "simulate_failure": simulate_failure,
        "fail_attempts": fail_attempts,
        "max_retry": hints.get("max_retry"),
    }

    missing: list[MissingInfoQuestion] = []
    if intent == "onboarding":
        _require(missing, entities, "full_name", "What is the new employee's full name?", "Priya Sharma")
        _require(missing, entities, "email", "What is the employee's work email address?", "priya.sharma@company.com")
        _require(missing, entities, "department", "Which department is the employee joining?", "Engineering")
    elif intent == "it_provisioning":
        if not entities.get("employee_id"):
            _require(missing, entities, "full_name", "What is the employee's full name?", "Priya Sharma")
            _require(missing, entities, "department", "Which department is the employee in?", "Engineering")
        _require(missing, entities, "email", "What work email should the IT account use?", "priya.sharma@company.com")
    elif intent == "admin_access":
        _require(
            missing,
            entities,
            "employee_id",
            "What is the employee ID that should receive admin access?",
            "EMP-1234",
        )
    elif intent == "notification":
        _require(missing, entities, "email", "Who should receive the notification? Provide an email address.", "rahul@company.com")
    else:
        missing.append(
            MissingInfoQuestion(
                field="intent",
                question=(
                    "What business workflow should be created? For example: HR onboarding, "
                    "IT account provisioning, or an email notification."
                ),
                example="Onboard Priya Sharma in Engineering",
            )
        )

    return {
        "intent": intent,
        "entities": entities,
        "missing_info": [question.model_dump(mode="json") for question in missing],
    }


def _require(
    missing: list[MissingInfoQuestion],
    entities: dict[str, Any],
    field: str,
    question: str,
    example: str,
) -> None:
    if not entities.get(field):
        missing.append(
            MissingInfoQuestion(field=field, question=question, example=example)
        )


class PlanningAgent:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.graph = self._build_graph()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def plan(
        self,
        *,
        request: str,
        permissions: set[str],
        catalog: list[dict[str, Any]],
        hints: dict[str, Any] | None = None,
    ) -> PlanningResult:
        initial: PlanningState = {
            "request": request,
            "permissions": sorted(permissions),
            "catalog": catalog,
            "hints": hints or {},
            "repair_count": 0,
            "warnings": [],
            "errors": [],
        }
        final = self.graph.invoke(initial)
        return PlanningResult.model_validate(final["result"])

    # ------------------------------------------------------------------
    # LangGraph
    # ------------------------------------------------------------------
    def _build_graph(self):
        graph = StateGraph(PlanningState)
        graph.add_node("analyze", self._node_analyze)
        graph.add_node("detect_missing", self._node_detect_missing)
        graph.add_node("generate", self._node_generate)
        graph.add_node("validate", self._node_validate)
        graph.add_node("repair", self._node_repair)
        graph.add_node("finalize", self._node_finalize)

        graph.add_edge(START, "analyze")
        graph.add_edge("analyze", "detect_missing")
        graph.add_conditional_edges(
            "detect_missing",
            self._route_after_missing,
            {"generate": "generate", "finalize": "finalize"},
        )
        graph.add_edge("generate", "validate")
        graph.add_conditional_edges(
            "validate",
            self._route_after_validate,
            {"repair": "repair", "finalize": "finalize"},
        )
        graph.add_edge("repair", "validate")
        graph.add_edge("finalize", END)
        return graph.compile()

    def _node_analyze(self, state: PlanningState) -> dict[str, Any]:
        analysis = analyze_request(state["request"], state.get("hints"))
        return {
            "intent": analysis["intent"],
            "entities": analysis["entities"],
            "missing_info": analysis["missing_info"],
        }

    def _node_detect_missing(self, state: PlanningState) -> dict[str, Any]:
        return {}

    def _route_after_missing(self, state: PlanningState) -> str:
        return "finalize" if state.get("missing_info") else "generate"

    def _node_generate(self, state: PlanningState) -> dict[str, Any]:
        warnings = list(state.get("warnings") or [])
        if self.settings.use_llm:
            permissions = set(state["permissions"])
            permitted_catalog = [
                tool
                for tool in state["catalog"]
                if tool["required_permission"] in permissions
            ]
            llm_result = self._llm_plan(
                request=state["request"],
                permissions=permissions,
                catalog=permitted_catalog,
                hints=state.get("hints") or {},
            )
            if llm_result.get("error"):
                warnings.append(
                    "LLM planner unavailable; fell back to deterministic rules: "
                    + str(llm_result["error"])
                )
            else:
                if llm_result.get("status") == "needs_info":
                    # The deterministic analysis already resolved every required
                    # field for this request, so extra LLM questions (for example
                    # asking for an email before grant_admin_access) would block a
                    # plan that can be built safely. In auto mode prefer rules.
                    if self.settings.planner_mode == "llm":
                        return {
                            "missing_info": llm_result.get("missing_info") or [],
                            "planner_source": f"llm:{self.settings.llm_model}",
                            "warnings": warnings,
                        }
                    warnings.append(
                        "LLM requested extra details; used the deterministic plan "
                        "because every required field was already resolved"
                    )
                else:
                    return {
                        "plan": llm_result["plan"],
                        "planner_source": f"llm:{self.settings.llm_model}",
                        "warnings": warnings,
                        "used_llm": True,
                    }
        plan = self._rules_plan(
            request=state["request"],
            intent=state.get("intent", "generic"),
            entities=state.get("entities") or {},
            catalog=state["catalog"],
        )
        return {
            "plan": plan,
            "planner_source": "rules",
            "warnings": warnings,
        }

    def _node_validate(self, state: PlanningState) -> dict[str, Any]:
        if not state.get("plan"):
            return {"errors": state.get("errors") or []}
        catalog = catalog_from_rows(state["catalog"])
        validator = PlanValidator(
            catalog=catalog,
            permissions=set(state["permissions"]),
            max_steps=self.settings.max_workflow_steps,
            roles={role.value for role in RoleName},
        )
        validation = validator.validate(state["plan"])
        plan = validation.plan.model_dump(mode="json") if validation.plan else None
        return {
            "plan": plan,
            "errors": validation.errors,
            "warnings": list(state.get("warnings") or []) + validation.warnings,
        }

    def _route_after_validate(self, state: PlanningState) -> str:
        if (
            state.get("errors")
            and state.get("used_llm")
            and int(state.get("repair_count") or 0) < 1
        ):
            return "repair"
        return "finalize"

    def _node_repair(self, state: PlanningState) -> dict[str, Any]:
        repaired = self._llm_plan(
            request=state["request"],
            permissions=set(state["permissions"]),
            catalog=state["catalog"],
            hints=state.get("hints") or {},
            repair_errors=state.get("errors") or [],
        )
        count = int(state.get("repair_count") or 0) + 1
        if repaired.get("error") or repaired.get("status") != "planned":
            return {
                "repair_count": count,
                "warnings": list(state.get("warnings") or [])
                + ["LLM repair attempt did not produce a valid plan"],
            }
        return {
            "plan": repaired["plan"],
            "repair_count": count,
            "warnings": list(state.get("warnings") or [])
            + ["Plan was repaired once after validation errors"],
        }

    def _node_finalize(self, state: PlanningState) -> dict[str, Any]:
        missing = state.get("missing_info") or []
        if missing:
            result = PlanningResult(
                status=PlanStatus.NEEDS_INFO,
                missing_info=[MissingInfoQuestion.model_validate(q) for q in missing],
                warnings=state.get("warnings") or [],
                planner_source=state.get("planner_source", "rules"),
            )
        elif state.get("errors") or not state.get("plan"):
            result = PlanningResult(
                status=PlanStatus.INVALID,
                errors=state.get("errors") or ["The planner produced no plan"],
                warnings=state.get("warnings") or [],
                planner_source=state.get("planner_source", "rules"),
            )
        else:
            result = PlanningResult(
                status=PlanStatus.PLANNED,
                plan=WorkflowPlan.model_validate(state["plan"]),
                warnings=state.get("warnings") or [],
                planner_source=state.get("planner_source", "rules"),
            )
        return {"result": result.model_dump(mode="json")}

    # ------------------------------------------------------------------
    # Deterministic planner
    # ------------------------------------------------------------------
    def _rules_plan(
        self,
        *,
        request: str,
        intent: str,
        entities: dict[str, Any],
        catalog: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        catalog_by_name = {tool["tool_name"]: tool for tool in catalog}
        name = entities.get("full_name") or "the new employee"
        department = entities.get("department")
        email = entities.get("email")
        system = entities.get("system") or "Google Workspace"
        max_retry = int(entities.get("max_retry") or self.settings.default_max_retry)
        failure_input = {
            "simulate_failure": True,
            "fail_attempts": int(entities.get("fail_attempts") or 0),
        }
        failure_enabled = bool(entities.get("simulate_failure"))

        def tool_requires_approval(tool_name: str) -> bool:
            item = catalog_by_name.get(tool_name)
            if item is not None:
                return bool(item.get("requires_approval"))
            spec = TOOL_SPECS.get(tool_name)
            return bool(spec and spec.requires_approval)

        def approval_role(tool_name: str) -> str | None:
            spec = TOOL_SPECS.get(tool_name)
            return spec.approval_role if spec else "manager"

        def step(
            key: str,
            step_name: str,
            tool_name: str,
            input_data: dict[str, Any],
            depends_on: list[str] | None = None,
            approval_description: str | None = None,
        ) -> dict[str, Any]:
            needs_approval = tool_requires_approval(tool_name)
            return {
                "step_key": key,
                "step_name": step_name,
                "tool_name": tool_name,
                "input_data": input_data,
                "depends_on": depends_on or [],
                "requires_approval": needs_approval,
                "approval_role": approval_role(tool_name) if needs_approval else None,
                "approval_description": approval_description if needs_approval else None,
                "max_retry": max_retry,
            }

        steps: list[dict[str, Any]] = []
        if intent == "onboarding":
            steps.append(
                step(
                    "step_1",
                    "Create employee record",
                    "create_employee",
                    {
                        "full_name": name,
                        "email": email,
                        "department": department,
                        "title": entities.get("title"),
                        "start_date": entities.get("start_date"),
                    },
                )
            )
            steps.append(
                step(
                    "step_2",
                    "Assign department",
                    "assign_department",
                    {
                        "employee_id": {"$ref": "step_1.response.employee_id"},
                        "department": department,
                    },
                    ["step_1"],
                )
            )
            steps.append(
                step(
                    "step_3",
                    "Generate onboarding documents",
                    "generate_onboarding_docs",
                    {
                        "employee_id": {"$ref": "step_1.response.employee_id"},
                        "full_name": name,
                    },
                    ["step_1"],
                )
            )
            email_dep = "step_1"
            if entities.get("needs_it"):
                steps.append(
                    step(
                        "step_4",
                        "Provision IT account",
                        "create_it_account",
                        {
                            "employee_id": {"$ref": "step_1.response.employee_id"},
                            "email": email,
                            "full_name": name,
                            "system": system,
                        },
                        ["step_1"],
                        approval_description=(
                            f"Manager approval required to provision an IT account for {name}"
                        ),
                    )
                )
                email_dep = "step_4"
                next_index = 5
            else:
                next_index = 4
            email_input: dict[str, Any] = {
                "to": {"$ref": "step_1.response.email"},
                "full_name": {"$ref": "step_1.response.full_name"},
                "department": department,
            }
            if failure_enabled:
                email_input.update(failure_input)
            steps.append(
                step(
                    f"step_{next_index}",
                    "Send welcome email",
                    "send_welcome_email",
                    email_input,
                    [email_dep],
                )
            )
            if entities.get("wants_admin") and entities.get("needs_it"):
                steps.append(
                    step(
                        f"step_{next_index + 1}",
                        "Grant admin access",
                        "grant_admin_access",
                        {
                            "employee_id": {"$ref": "step_1.response.employee_id"},
                            "it_account_id": {
                                "$ref": f"step_{next_index - 1}.response.it_account_id"
                            },
                            "system": system,
                            "justification": f"Admin access requested for {name}",
                        },
                        [f"step_{next_index - 1}"],
                        approval_description=(
                            f"Administrator approval required to grant admin access to {name}"
                        ),
                    )
                )
            title = f"HR onboarding - {name}"
            description = (
                f"HR onboarding workflow for {name} in {department}."
                + (" Includes IT provisioning." if entities.get("needs_it") else "")
            )
            return {
                "title": title,
                "description": description,
                "intent": "onboarding",
                "steps": steps,
            }

        if intent == "it_provisioning":
            if entities.get("employee_id"):
                steps.append(
                    step(
                        "step_1",
                        "Provision IT account",
                        "create_it_account",
                        {
                            "employee_id": entities["employee_id"],
                            "email": email,
                            "full_name": entities.get("full_name"),
                            "system": system,
                        },
                        approval_description=(
                            f"Manager approval required to provision an IT account for {name}"
                        ),
                    )
                )
                account_key = "step_1"
                next_index = 2
            else:
                steps.append(
                    step(
                        "step_1",
                        "Create employee record",
                        "create_employee",
                        {
                            "full_name": name,
                            "email": email,
                            "department": department,
                            "title": entities.get("title"),
                            "start_date": entities.get("start_date"),
                        },
                    )
                )
                steps.append(
                    step(
                        "step_2",
                        "Assign department",
                        "assign_department",
                        {
                            "employee_id": {"$ref": "step_1.response.employee_id"},
                            "department": department,
                        },
                        ["step_1"],
                    )
                )
                steps.append(
                    step(
                        "step_3",
                        "Provision IT account",
                        "create_it_account",
                        {
                            "employee_id": {"$ref": "step_1.response.employee_id"},
                            "email": email,
                            "full_name": name,
                            "system": system,
                        },
                        ["step_1"],
                        approval_description=(
                            f"Manager approval required to provision an IT account for {name}"
                        ),
                    )
                )
                account_key = "step_3"
                next_index = 4
            if entities.get("wants_admin"):
                steps.append(
                    step(
                        f"step_{next_index}",
                        "Grant admin access",
                        "grant_admin_access",
                        {
                            "employee_id": (
                                entities.get("employee_id")
                                if account_key == "step_1"
                                else {"$ref": "step_1.response.employee_id"}
                            ),
                            "it_account_id": {
                                "$ref": f"{account_key}.response.it_account_id"
                            },
                            "system": system,
                            "justification": f"Admin access requested for {name}",
                        },
                        [account_key],
                        approval_description=(
                            f"Administrator approval required to grant admin access to {name}"
                        ),
                    )
                )
            return {
                "title": f"IT provisioning - {name}",
                "description": f"IT account provisioning for {name} on {system}.",
                "intent": "it_provisioning",
                "steps": steps,
            }

        if intent == "admin_access":
            employee_id = entities.get("employee_id") or name
            steps.append(
                step(
                    "step_1",
                    "Grant admin access",
                    "grant_admin_access",
                    {
                        "employee_id": employee_id,
                        "system": system,
                        "justification": (
                            f"Admin access requested for "
                            f"{entities.get('full_name') or employee_id}"
                        ),
                    },
                    approval_description=(
                        "Administrator approval required to grant admin access to "
                        f"{entities.get('full_name') or employee_id}"
                    ),
                )
            )
            return {
                "title": f"Admin access - {entities.get('full_name') or employee_id}",
                "description": f"Grant administrator access in {system}.",
                "intent": "admin_access",
                "steps": steps,
            }

        if intent == "notification":
            email_input = {
                "to": email,
                "subject": "Workflow notification",
                "body": f"Notification requested via workflow: {request.strip()[:500]}",
                "topic": "workflow-notification",
            }
            if failure_enabled:
                email_input.update(failure_input)
            steps.append(
                step(
                    "step_1",
                    "Send notification email",
                    "send_notification_email",
                    email_input,
                )
            )
            return {
                "title": "Email notification",
                "description": f"Send a notification email to {email}.",
                "intent": "notification",
                "steps": steps,
            }

        return None

    # ------------------------------------------------------------------
    # Optional LLM JSON planner (never receives tool bindings)
    # ------------------------------------------------------------------
    def _llm_plan(
        self,
        *,
        request: str,
        permissions: set[str],
        catalog: list[dict[str, Any]],
        hints: dict[str, Any],
        repair_errors: list[str] | None = None,
    ) -> dict[str, Any]:
        if not self.settings.llm_api_key:
            return {"error": "no GROQ_KEY, GEMINI_API_KEY or OPENAI_API_KEY configured"}
        user_prompt = build_user_prompt(
            request=request,
            tools=_catalogue_with_input_fields(catalog),
            permissions=sorted(permissions),
            hints=hints,
        )
        if repair_errors:
            user_prompt += (
                "\n\nYour previous JSON plan failed validation with these errors. "
                "Return a corrected JSON object only:\n- "
                + "\n- ".join(repair_errors)
            )
        try:
            llm = ChatOpenAI(
                model=self.settings.llm_model,
                api_key=self.settings.llm_api_key,
                base_url=self.settings.llm_base_url,
                temperature=0,
                timeout=self.settings.openai_timeout_seconds,
                max_retries=0,
            )
            structured = llm.with_structured_output(LLMPlanResponse, method="json_mode")
            envelope = structured.invoke(
                [
                    SystemMessage(content=SYSTEM_PROMPT),
                    HumanMessage(content=user_prompt),
                ]
            )
            if isinstance(envelope, dict):
                envelope = LLMPlanResponse.model_validate(envelope)
            if envelope.status == "needs_info":
                return {
                    "status": "needs_info",
                    "missing_info": [
                        question.model_dump(mode="json")
                        for question in envelope.missing_info
                    ],
                }
            if envelope.plan is None:
                return {"error": "LLM returned planned status without a plan"}
            return {
                "status": "planned",
                "plan": envelope.plan.model_dump(mode="json"),
            }
        except Exception as exc:  # noqa: BLE001 - never trust/log provider payloads
            logger.warning("LLM planning call failed: %s", type(exc).__name__)
            return {"error": f"{type(exc).__name__}: provider call or JSON validation failed"}


def _catalogue_with_input_fields(
    catalog: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attach each tool's input contract so the model fills correct fields."""
    enriched: list[dict[str, Any]] = []
    for tool in catalog:
        item = dict(tool)
        spec = TOOL_SPECS.get(str(tool.get("tool_name")))
        if spec is not None:
            fields = spec.input_model.model_fields
            item["input_fields"] = sorted(fields)
            item["required_fields"] = sorted(
                name for name, field in fields.items() if field.is_required()
            )
            item["approval_role"] = spec.approval_role
        enriched.append(item)
    return enriched
