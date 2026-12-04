# Story Points & 40-User-Story Sprint Plan — Autonomous Business Workflow Automation Assistant

> **40 standalone User Stories (`US-01` to `US-40`)** distributed across **4 Team Members** based on daily capacity (**Deepak 8h, Ravi 8h, Garima 8h, Himanshu 2h = 26h/day, 130h total**).  
> Ravi leads **FastAPI Backend & Business Tools**; Deepak leads **PostgreSQL Database, AI Planning & Orchestration**.  
> Grounded in `problem_statement.txt`, `Docs/architecture.md`, `Docs/DataBase Schema.png`, `Docs/WorkFlow Architecture Flow.png`, and `TEAM-A-STORIES-ASSIGNED-PLAN.xlsx`.

---

## 1. Story Point Scale & Priorities

| Story Points | Complexity | Typical Effort | Priority Levels Used |
|---:|---|---|---|
| **1 SP** | Low | ~1–2 hrs (straightforward/docs/policy) | **High** / **Medium** / **Low** |
| **2 SP** | Medium | ~2–4 hrs (focused API, test suite, repo) | **High** / **Medium** / **Low** |
| **3 SP** | High | ~3–4 hrs (core engine, tools, approvals, E2E) | **High** / **Medium** / **Low** |
| **5 SP** | Very High | ~4–5 hrs (ERD schema, LangGraph planner, DAG sort, Retry engine) | **High** |

**Sprint Totals:** **5 Working Days** | **4 Members** | **40 User Stories** | **114 Story Points** | **130 Hours**

---

## 2. Equal Story & Hour Distribution by Team Member

| Member | Primary Area | Daily Capacity | Total Stories | Story Points | Total Hours |
|---|---|---:|---:|---:|---:|
| **Deepak** | Database (PostgreSQL), AI Planning & Orchestrator | 8h / day | **11** | **37 SP** | **40h** |
| **Ravi** | FastAPI Backend, Execution Agent & Business Tools | 8h / day | **13** | **34 SP** | **40h** |
| **Garima** | Approval Agent (HITL), DAG Engine, State & Retry | 8h / day | **11** | **33 SP** | **40h** |
| **Himanshu** | Testing & End-to-End Validation | 2h / day | **5** | **10 SP** | **10h** |
| **Team Total** | | **26h / day** | **40** | **114 SP** | **130h** |

---

## 3. All 40 User Stories — Day-by-Day Schedule (`US-01` to `US-40`)

### Day 1 — Foundation, Schemas & Core Contracts (8 Stories | 24 SP | 26 Hours)

| Story ID | Owner | Helper | Module | User Story Title | Folder / Schema | Priority | SP | Hrs |
|---|---|---|---|---|---|---|---:|---:|
| **US-01** | Ravi | Deepak | FastAPI & Config | FastAPI Project & Config Setup | `app/main.py`, `app/core/` | High | 3 | 4h |
| **US-02** | Ravi | Himanshu | FastAPI & Request | NL Request & Workflow JSON Contracts | `app/schemas/workflow_schema.py` | High | 3 | 4h |
| **US-03** | Deepak | Garima | Database & Logs | PostgreSQL 7-Table ERD Schema | `app/database/schema.sql` | High | 5 | 5h |
| **US-04** | Deepak | Ravi | Database & Config | Raw SQL Connection Pool & Seed Data | `app/database/connection.py` | High | 3 | 3h |
| **US-05** | Garima | Deepak | DAG Engine | DAG Data Model & Dependency Graph | `app/engine/task_scheduler.py` | High | 3 | 4h |
| **US-06** | Garima | Ravi | Execution Engine | Workflow & Step State Machine | `app/models/` | High | 3 | 3h |
| **US-07** | Garima | Deepak | Approvals (HITL) | Manager Approval & Expiry Policy | `app/approvals/approval_manager.py` | Medium | 2 | 1h |
| **US-08** | Himanshu | Ravi | Testing & QA | Input Validation & Schema Unit Tests | `tests/test_workflow.py` | Medium | 2 | 2h |

### Day 2 — AI Planning, Repositories, Tools & DAG Logic (8 Stories | 25 SP | 26 Hours)

| Story ID | Owner | Helper | Module | User Story Title | Folder / Schema | Priority | SP | Hrs |
|---|---|---|---|---|---|---|---:|---:|
| **US-09** | Ravi | Garima | FastAPI & Request | NL Entity Extraction & Clarification Pause | `app/agents/request_analyzer.py` | High | 3 | 3h |
| **US-10** | Deepak | Ravi | AI Planning | LangGraph Planner & HR/IT Prompts | `app/agents/planning_agent.py`, `prompts/` | High | 5 | 4h |
| **US-11** | Deepak | Garima | Database & State | Workflow & Step Raw SQL Repositories | `app/database/repositories/` | High | 3 | 4h |
| **US-12** | Ravi | Himanshu | Business Tools | Tool Registry & Simulated HR Tools | `app/tools/tool_registry.py`, `hr_tools.py` | High | 3 | 3h |
| **US-13** | Ravi | Deepak | AI Planning | LLM Workflow JSON & Tool Validator | `app/agents/workflow_generator.py` | High | 2 | 2h |
| **US-14** | Garima | Deepak | DAG Engine | Topological Sort, Cycle Check & Ready Resolver | `app/engine/task_scheduler.py` | High | 5 | 5h |
| **US-15** | Garima | Deepak | Approvals (HITL) | Approval Request Raw SQL Repository | `app/database/repositories/approval_repository.py` | Medium | 2 | 3h |
| **US-16** | Himanshu | Garima | Testing & QA | DAG Sorting & SQL Repository Unit Tests | `tests/test_dag.py` | Medium | 2 | 2h |

### Day 3 — Orchestration, Execution, Tools & Approvals (8 Stories | 23 SP | 26 Hours)

| Story ID | Owner | Helper | Module | User Story Title | Folder / Schema | Priority | SP | Hrs |
|---|---|---|---|---|---|---|---:|---:|
| **US-17** | Deepak | Garima | Execution Engine | Orchestrator Agent & Queue Controller | `app/engine/orchestrator.py`, `app/services/` | High | 3 | 3h |
| **US-18** | Deepak | Ravi | Execution Engine | Parallel/Sequential Dispatcher & Status Sync | `app/engine/task_executor.py`, `state_manager.py` | High | 3 | 2h |
| **US-19** | Ravi | Garima | FastAPI & Request | FastAPI Workflow Lifecycle & Clarification Routes | `app/api/routes/workflow_routes.py` | High | 3 | 4h |
| **US-20** | Ravi | Deepak | Business Tools | Simulated Email, IT Tools & Fault Switch | `app/tools/email_tools.py`, `it_tools.py` | High | 3 | 4h |
| **US-21** | Deepak | Ravi | Database & Execution | Execution Worker & Business Record DB Writer | `app/engine/task_executor.py`, `business_record` | High | 3 | 3h |
| **US-22** | Garima | Deepak | Approvals (HITL) | Approval Agent & Manager Notification | `app/approvals/approval_manager.py` | High | 3 | 4h |
| **US-23** | Garima | Ravi | Approvals & FastAPI | Approve, Reject & Pending Approvals API | `app/api/routes/approval_routes.py` | High | 3 | 4h |
| **US-24** | Himanshu | Ravi | Testing & QA | Business Tools & Worker Integration Tests | `tests/test_tools.py`, `test_execution.py` | Medium | 2 | 2h |

### Day 4 — Logs, Retry, Recovery, Idempotency & Integration (8 Stories | 23 SP | 26 Hours)

| Story ID | Owner | Helper | Module | User Story Title | Folder / Schema | Priority | SP | Hrs |
|---|---|---|---|---|---|---|---:|---:|
| **US-25** | Ravi | Garima | FastAPI & Approvals | FastAPI Approval Pause, Resume & Reject Flow | `app/approvals/approval_service.py`, `app/api/` | High | 3 | 3h |
| **US-26** | Ravi | Deepak | FastAPI & Monitoring | FastAPI Workflow Status, Logs & Audit Routes | `app/api/routes/execution_routes.py` | High | 3 | 3h |
| **US-27** | Ravi | Deepak | FastAPI & Recovery | FastAPI Startup Hook & Manual Retry Routes | `app/api/routes/task_routes.py`, `app/main.py` | High | 2 | 2h |
| **US-28** | Deepak | Ravi | Database & Logs | Step Attempt & JSONB Execution Audit Logs | `app/database/repositories/execution_repository.py` | High | 3 | 4h |
| **US-29** | Deepak | Garima | Database & State | DB Idempotency Key & Crash State Rehydrator | `app/engine/recovery_manager.py`, `workflow_steps` | High | 3 | 4h |
| **US-30** | Garima | Deepak | Reliability & Logs | Automatic Step Retry & Failure Alert Engine | `app/engine/retry_manager.py` | High | 5 | 5h |
| **US-31** | Garima | Himanshu | Approvals & Logs | Approval Audit Log & Message Clarity Review | `app/approvals/`, `app/api/routes/` | Low | 2 | 3h |
| **US-32** | Himanshu | Garima | Testing & QA | Approval Lifecycle & Idempotency Tests | `tests/test_approvals.py` | High | 2 | 2h |

### Day 5 — End-to-End Scenarios, Log Audit, Docs & Demo (8 Stories | 19 SP | 26 Hours)

| Story ID | Owner | Helper | Module | User Story Title | Folder / Schema | Priority | SP | Hrs |
|---|---|---|---|---|---|---|---:|---:|
| **US-33** | Ravi | Himanshu | FastAPI & E2E | E2E HR Onboarding Complete Flow via FastAPI | `tests/test_workflow.py` | High | 3 | 3h |
| **US-34** | Deepak | Garima | Docs & Demo | DB Setup Runbook & 3-Scenario Live Demo | `README.md`, `docs/` | High | 3 | 4h |
| **US-35** | Deepak | Garima | Database & Persistence | DB Persistence & Audit Log Restart Verification | `tests/test_recovery.py` | High | 3 | 4h |
| **US-36** | Ravi | Deepak | FastAPI & E2E | E2E IT Issue Workflow & Final API Bug Fixes | `tests/test_workflow.py` | Medium | 2 | 3h |
| **US-37** | Ravi | Garima | FastAPI & Hardening | FastAPI Error Hardening & API Troubleshooting Guide | `app/core/exceptions.py`, `docs/` | Low | 1 | 2h |
| **US-38** | Garima | Himanshu | E2E Validation | E2E Failure, Retry & Duplicate Protection Test | `tests/test_recovery.py` | High | 3 | 4h |
| **US-39** | Garima | Deepak | Docs & Demo | Manager Approval Demo Script & HITL Guide | `docs/` | Medium | 2 | 4h |
| **US-40** | Himanshu | Deepak | Testing & QA | Final System UAT & Audit Log Sign-Off | `tests/` | High | 2 | 2h |

---

## 4. Individual Database Schema Coverage (`Docs/DataBase Schema.png` & `Docs/architecture.md`)

| Database Table / Schema | Covered By Stories | Owner | Core Fields & Purpose |
|---|---|---|---|
| `users` | `US-03`, `US-04` | **Deepak** | `user_id` (PK), `name`, `email`, `password_hash`, `role`, `created_at` |
| `agents` | `US-03`, `US-04` | **Deepak** | `agent_id` (PK), `owner_user_id` (FK → `users`), `description` (Orchestrator, Execution, Approval) |
| `workflows` | `US-03`, `US-11`, `US-17` | **Deepak** | `workflow_id` (PK), `agent_id`/`user_id` (FK), `description`, `request`, `workflow_definition` JSON, `status`, `response` |
| `workflow_steps` / `task_dependencies` | `US-03`, `US-05`, `US-11`, `US-14`, `US-29` | **Deepak**, Garima | `workflow_step_id` (PK), `workflow_id` (FK), `depends_on`, `status`, `max_retry`, `idempotency_key`, `response` |
| `approval_request` (`approvals`) | `US-03`, `US-07`, `US-15`, `US-22`, `US-25` | **Deepak**, Garima | `approval_id` (PK), `workflow_id`, `user_id`, `approver_agent_id`, `approval_description`, `status`, `comment`, `requested_at`, `expires_at` |
| `business_record` | `US-03`, `US-12`, `US-21` | **Deepak**, Ravi | `record_id` (PK), `agent_id` (FK), `status`, `created_at` (HR employee records, docs, IT tickets) |
| `logs` (`execution_logs`) | `US-03`, `US-26`, `US-28`, `US-35` | **Deepak**, Ravi | `workflow_id` (FK), `workflow_step_id` (FK), `attempt_number`, `data` (JSONB), `created_at` |

---

## 5. Folder-by-Folder Story Mapping (`Docs/architecture.md` §14)

| Folder | Assigned Stories | Lead(s) |
|---|---|---|
| `app/main.py`, `app/core/` | `US-01`, `US-27`, `US-37` | **Ravi** (FastAPI) |
| `app/schemas/`, `app/models/` | `US-02`, `US-06` | **Ravi**, Garima |
| `app/database/` & `repositories/` | `US-03`, `US-04`, `US-11`, `US-15`, `US-21`, `US-28`, `US-29` | **Deepak** (Database), Garima |
| `app/agents/` & `prompts/` | `US-09`, `US-10`, `US-13` | Deepak, Ravi |
| `app/engine/` | `US-05`, `US-14`, `US-17`, `US-18`, `US-21`, `US-29`, `US-30` | Garima, Deepak |
| `app/tools/` | `US-12`, `US-20` | **Ravi** |
| `app/approvals/` | `US-07`, `US-22`, `US-25`, `US-31` | **Garima**, Ravi |
| `app/services/`, `app/api/routes/` | `US-17`, `US-19`, `US-23`, `US-25`, `US-26`, `US-27` | **Ravi** (FastAPI), Garima, Deepak |
| `tests/` | `US-08`, `US-16`, `US-24`, `US-32`, `US-33`, `US-35`, `US-36`, `US-38`, `US-40` | Himanshu, Ravi, Deepak, Garima |
| `README.md`, `docs/` | `US-34`, `US-37`, `US-39` | Deepak, Ravi, Garima |
