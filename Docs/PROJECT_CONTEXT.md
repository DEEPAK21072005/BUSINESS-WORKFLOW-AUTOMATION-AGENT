# Project Context & Engineering Decisions — Team A

> Canonical reference for coding inside `Team a` (`origin`: `DEEPAK21072005/BUSINESS-WORKFLOW-AUTOMATION-AGENT`, branch: `deepak/workflow` → `dev` → `main`).

## 1. Project Goal
Build the **Autonomous Business Workflow Automation Assistant**: accepts natural-language business requests (HR Employee Onboarding, IT Issues), extracts entities (`WAITING_INPUT` if details missing), generates structured JSON plans via LLM + LangGraph, validates and resolves dependencies via a custom Python DAG engine, executes registered tools safely, pauses for Human-in-the-Loop (HITL) manager approval, persists state in PostgreSQL, and supports retries, idempotency, and crash recovery.

## 2. Team & Ownership (4 Members | 40 User Stories | 114 SP | 130 Hours)
| Member | Daily Capacity | Total Hours | Stories | Primary Ownership |
|---|---:|---:|---:|---|
| **Deepak** | 8h / day | 40h | 11 | PostgreSQL Database (raw SQL), AI Planning (LangGraph), Workflow Orchestrator (`US-03, 04, 10, 11, 17, 18, 21, 28, 29, 34, 35`) |
| **Ravi** | 8h / day | 40h | 13 | FastAPI Backend, Execution Agent & Business Tools (`US-01, 02, 09, 12, 13, 19, 20, 25, 26, 27, 33, 36, 37`) |
| **Garima** | 8h / day | 40h | 11 | Approval Agent (HITL), DAG Engine, State Machine & Retry (`US-05, 06, 07, 14, 15, 22, 23, 30, 31, 38, 39`) |
| **Himanshu** | 2h / day | 10h | 5 | Testing & End-to-End Validation (`US-08, 16, 24, 32, 40`) |

## 3. Agreed Technical Decisions
- **Database Hosting:** **Neon** (serverless PostgreSQL, `?sslmode=require`, `psycopg` + `psycopg_pool` with `prepare_threshold=None` for pooler compatibility).
- **No ORM / No SQLAlchemy:** All database queries use raw parameterized SQL in `backend/app/database/`.
- **Initial `users` Table & Simple RBAC:**
  - Garima creates the initial `users` table in Neon (`role` defaults to `'user'`).
  - Allowed roles: `'user'`, `'manager'`, `'hr'`, `'admin'`.
  - Everyone registers as `'user'`. Only `'admin'` updates roles directly in `users`.
- **4 Core Starter Route Groups:**
  1. `/auth/*` — Login, Registration (always `'user'`), `/auth/me`
  2. `/home` — Normal logged-in user page
  3. `/dashboard` — Restricted to `'manager'`, `'hr'`, `'admin'`
  4. `/admin/*` — Admin panel (`GET /admin/users`, `PATCH /admin/users/{user_id}/role`)
- **Observability / Logs:** Custom tracing & logs will integrate with **Arize Phoenix** later (`app/core/telemetry.py` hook).
- **LLM Boundary:** LangGraph only generates structured JSON workflow plans; tools run only through `ToolRegistry`.

## 4. Reference Files in This Repo
- `Docs/problem_statement.txt` — Problem statement & 3 required demo scenarios
- `Docs/architecture.md` — Full HLD/LLD, API design, workflow lifecycle, directory layout
- `Docs/DataBase Schema.png` — Core 7-table workflow ERD (`users`, `agents`, `workflows`, `workflow_steps`, `approval_request`, `business_record`, `logs`)
- `Docs/User_Auth_Database_Schema.png` — Extended User Authentication & RBAC ERD
- `Docs/WorkFlow Architecture Flow.png` — End-to-end execution, approval, and retry flowchart
- `Docs/story-points.md` — All 40 User Stories (`US-01`–`US-40`)
- `Git Docs/github-issues/` — Individual GitHub issue files (`US-01.md`–`US-40.md`) & `push_to_github.py`
