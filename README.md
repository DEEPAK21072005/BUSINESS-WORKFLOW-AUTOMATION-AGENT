# Autonomous Business Workflow Automation Assistant

A production-shaped backend that turns a natural-language business request into a
validated **workflow plan of tool calls**, then executes it safely with **RBAC**, **human
approval checkpoints**, **idempotency**, **bounded retries**, **crash recovery**,
and a complete **audit trail** — with a bundled **web console** for operators.

Built with **Python 3.11+**, **FastAPI**, **Pydantic v2**, **LangGraph**,
**LangChain**, and
**Neon PostgreSQL** using **raw `psycopg` 3 SQL only** — no SQLAlchemy, no ORM,
no hidden magic. The frontend is dependency-free HTML/CSS/JS served by FastAPI,
so there is no Node build step.

---

## Table of contents

- [What it demonstrates](#what-it-demonstrates)
- [Architecture](#architecture)
- [Project layout](#project-layout)
- [Data model](#data-model)
- [RBAC matrix](#rbac-matrix)
- [Workflow lifecycle](#workflow-lifecycle)
- [Planning contract and LLM safety](#planning-contract-and-llm-safety)
- [Execution semantics](#execution-semantics)
- [Documents, RAG and assistant email](#documents-rag-and-assistant-email)
- [API reference](#api-reference)
- [Web console](#web-console)
- [Setup](#setup)
- [Seeded users](#seeded-users)
- [Demo](#demo)
- [Tests](#tests)
- [Example session](#example-session)
- [Configuration](#configuration)
- [Design decisions](#design-decisions)
- [Troubleshooting](#troubleshooting)
- [Security notes](#security-notes)
- [Limitations and next steps](#limitations-and-next-steps)

---

## What it demonstrates

- **Natural language to workflow plan** — requests such as *"Onboard Priya in Engineering
  and provision an IT account"* become strict, validated JSON plans.
- **Four cooperating agents** — Planning, Orchestrator, Execution, Approval.
- **Agentic document system** — admins publish shared HR/onboarding documents,
  every user can upload personal files (for example a resume), and both can be
  queried with cited, ChromaDB-backed retrieval-augmented answers.
- **Structured extraction** — the Document Agent turns onboarding forms, resumes,
  policies and invoices into JSON fields, with a deterministic regex fallback.
- **Email on the user's behalf** — the assistant drafts an email from a request,
  the user reviews it, and the backend sends it through SMTP (or records a
  simulated delivery when SMTP is not configured).
- **Deterministic offline mode** — no LLM key required; the rules planner and
  test suite are fully reproducible.
- **Pluggable LLM planner** — Gemini or any OpenAI-compatible endpoint returns
  validated JSON only; invalid plans fall back to rules.
- **Human-in-the-loop** — gated tools pause in `WAITING_FOR_APPROVAL`; approval
  resumes execution automatically.
- **Least privilege** — every tool maps to a permission; every endpoint checks
  one. Requesters cannot approve their own workflows.
- **Exactly-once side effects** — deterministic idempotency keys plus
  per-step business-record reuse prevent duplicate records across retries,
  replays, and process restarts.
- **Bounded retries** — exponential-ish backoff, persisted retry budgets, and
  manual recovery without discarding already-completed work.
- **Crash safety** — PostgreSQL is the source of truth; a session advisory lock
  serialises execution; `RUNNING` steps are recovered on the next run.
- **Full audit trail** — every plan, attempt, retry, approval, completion,
  rejection, and cancellation is appended to `logs`.
- **Bundled web console** — zero-build HTML/CSS/JS served at `/ui/`: login,
  workflow list, live step-graph visualisation that updates while a workflow runs,
  execution controls, approval inbox and live audit timeline.

---

## Architecture

```text
                       ┌─────────────────────────────┐
  HTTP + JWT           │        FastAPI routes       │
  ────────────────────▶│ auth / workflows / approvals│
                       └──────────────┬──────────────┘
                                      │
                          ┌───────────▼────────────┐
                          │     WorkflowService    │
                          │ create / plan / clarify│
                          │ validate / execute ... │
                          └───────┬────────┬───────┘
                                  │        │
              ┌───────────────────▼──┐  ┌──▼──────────────────────┐
              │    Planning Agent    │  │      Orchestrator       │
              │ LangGraph:           │  │ advisory lock, loop,    │
              │ analyse → missing →  │  │ pause/resume, recovery  │
              │ generate → validate  │  └──┬───────────────┬──────┘
              │ → finalize           │     │               │
              └──────────┬───────────┘     │               │
                         │                 │               │
                  ┌──────▼──────┐   ┌──────▼──────┐  ┌─────▼─────────┐
                  │ PlanValidator│   │ Execution   │  │ Approval      │
                  │ tools, RBAC, │   │ Agent       │  │ Agent         │
                  │ steps, refs  │   │ refs/retry  │  │ pause/decide  │
                  └─────────────┘   │ idempotency │  └───────────────┘
                                    └──────┬──────┘
                                           │
                              ┌────────────▼─────────────┐
                              │ Repositories (raw SQL)   │
                              │ psycopg 3, explicit tx   │
                              └────────────┬─────────────┘
                                           │
                                    Neon PostgreSQL
```

### Agents

| Agent | Responsibility |
| --- | --- |
| **Planning Agent** | LangGraph graph: analyse the request, detect missing information, generate a JSON plan, validate/repair it once, finalise. LangChain (`ChatOpenAI.with_structured_output`) handles the model call; deterministic rules are the fallback. Never executes tools. |
| **Orchestrator** | Re-reads workflow state from PostgreSQL on every iteration, claims ready workflow steps, pauses for approvals, resumes after decisions, recovers crashed `RUNNING` steps, and drives the workflow to a terminal state. One advisory lock per workflow. |
| **Execution Agent** | Enforces the tool permission of the workflow creator, resolves `$ref` inputs from completed steps, applies the retry budget and backoff, and writes business records atomically with the step completion. |
| **Approval Agent** | Creates pending checkpoints, validates the approver's role, blocks self-approval when another eligible approver exists, records decisions, and either resumes or rejects/skips the workflow. |
| **Document Agent** | Extracts structured information from HR onboarding docs, resumes, policies and invoices. Uses `ChatOpenAI.with_structured_output` when a key is configured and falls back to deterministic regex/heading extraction. Returns JSON only. |
| **Assistant** | Retrieval-augmented Q&A over the caller's visible documents (ChromaDB) and email drafting/delivery on the user's behalf. Sends through SMTP when configured, otherwise records a simulated delivery. |

`PlanValidator` is a deterministic guard invoked by the Planning Agent before any
plan is persisted.

---

## Project layout

```text
.
├── app/
│   ├── main.py                         # FastAPI app, lifespan DB init, static frontend mount
│   ├── core/
│   │   ├── config.py                   # env settings, LLM/embedding & DB configuration
│   │   ├── security.py                 # bcrypt hashing, JWT tokens, utcnow()
│   │   └── exceptions.py               # AppError hierarchy (401, 403, 404, 409)
│   ├── models/
│   │   ├── enums.py                    # RoleName (admin, manager, employee, it_team), Permission, RequestStatus
│   │   └── principal.py                # authenticated Principal + RBAC permission helpers
│   ├── schemas/
│   │   ├── auth.py
│   │   ├── auth_schema.py              # login, employee signup, manager registration, admin RBAC
│   │   ├── approval_schema.py          # HITL checkpoint, decision & list schemas
│   │   ├── documents.py                # document metadata & extraction schemas
│   │   ├── rag_schema.py               # RAG upload, ingest, retrieve, health schemas
│   │   └── requests.py                 # HITL request schemas
│   ├── database/
│   │   ├── connection.py               # SQLite Database + NeonDatabase (psycopg)
│   │   ├── schemas.sql                 # SQLite schema & indexes
│   │   └── repositories/
│   │       ├── users.py                # user CRUD & Principal mapping
│   │       ├── documents.py            # document persistence
│   │       └── requests.py             # HITL requests & expiry persistence
│   ├── agents/
│   │   ├── document_agent.py           # structured document extraction
│   │   └── plan_validator.py           # plan validation checks
│   ├── rag/
│   │   ├── config.py                   # strict .env-driven RAGSettings
│   │   ├── exceptions.py               # RAGError hierarchy
│   │   ├── schemas.py                  # RawDocument, DocumentChunk, RetrievedChunk, RAGQuery
│   │   ├── pipeline.py                 # retrieval-first RAGPipeline facade
│   │   ├── ingestion/
│   │   │   ├── loaders.py              # LangChain loaders (.pdf, .docx, .txt, .md, .csv)
│   │   │   └── service.py              # discovery, normalization, SHA-256 & UUID5
│   │   ├── chunking/
│   │   │   ├── cleaner.py              # NFKC & whitespace normalization
│   │   │   └── splitter.py             # RecursiveCharacterTextSplitter + tiktoken counts
│   │   ├── embeddings/
│   │   │   ├── base.py                 # abstract BaseEmbeddingProvider
│   │   │   └── provider.py             # HuggingFace, ChromaDefault, OpenAI + batch/retry/cache
│   │   ├── vectorstore/
│   │   │   └── chroma_store.py         # persistent ChromaDB CRUD, dedup & cosine search
│   │   └── retrieval/
│   │       ├── pre_retrieval.py        # QueryOptimizer (normalization, acronyms, filters)
│   │       ├── retriever.py            # SemanticRetriever + format_context()
│   │       └── post_retrieval.py       # PostRetrievalProcessor (dedup, rerank, token budget)
│   ├── services/
│   │   └── assistant.py                # assistant service
│   ├── approvals/
│   │   ├── approval_manager.py         # HITL ApprovalAgent (pause, RBAC, expiry, resume hook)
│   │   └── approval_service.py         # ApprovalService facade
│   └── api/
│       ├── deps.py                     # FastAPI dependencies
│       └── routes/
│           ├── auth_routes.py          # /auth/signup, /auth/register-manager, /auth/login, /auth/me
│           ├── admin_routes.py         # /admin/users, role updates, user deactivation
│           ├── approval_routes.py      # /approvals/* HITL endpoints
│           └── rag_routes.py           # /rag/* ingestion, chunks, retrieve, health endpoints
├── frontend/                           # dependency-free web console (served at /)
│   ├── index.html                      # login, employee/manager signup, shell, dialogs
│   ├── styles.css                      # dark design system, responsive layout
│   └── app.js                          # API client, hash router, RBAC views
├── Docs/
│   ├── architecture.md
│   ├── problem_statement.txt
│   ├── PROJECT_CONTEXT.md
│   ├── story-points.md
│   └── User_Auth_Database_Schema.png
├── tests/
│   ├── approvals/                      # ApprovalAgent & approval route tests
│   ├── auth/                           # Auth, manager registration & admin RBAC tests
│   └── rag/                            # Phase 1–10 RAG unit & integration tests
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## Data model

Exactly **13 tables**, created by [`app/database/schema.sql`](app/database/schema.sql).
All access is parameterised raw SQL inside explicit transactions.

| Table | Purpose |
| --- | --- |
| `roles` | Role names: requester, manager, reader, auditor, admin. |
| `permissions` | Atomic permissions such as `workflow:execute`, `tool:it_admin`. |
| `role_permissions` | Many-to-many role → permission mapping. |
| `users` | Accounts with bcrypt password hashes and a single role. |
| `tool_catalog` | The seven allowed tools, their permission and approval gate. |
| `workflows` | Request, validated JSON plan, missing-info questions, status, response. |
| `workflow_steps` | One row per workflow step, with `step_key`, inputs, status, retry budget, idempotency key. |
| `step_dependencies` | Edges between steps; enforced by a unique constraint and no-self check. |
| `approval_request` | Human checkpoints: required role, approver, decision, expiry. |
| `business_record` | Side effects written by tools; one record per step/type is reused on replay. |
| `logs` | Append-only audit events with agent source and attempt number. |
| `documents` | Uploaded PDF/DOCX/text files, owner, `personal` or `shared` scope, extracted text and structured fields. |
| `assistant_email` | Email outbox: sender, recipient, subject, body, provider (`smtp`/`simulated`), status and error. |

The schema is idempotent (`CREATE TABLE IF NOT EXISTS`, `ON CONFLICT DO NOTHING` /
`DO UPDATE`), so `init_db.py` can be run repeatedly.

---

## RBAC matrix

The optional demo/test roles map to `requester` = Priya, `manager` = Rahul,
`admin` = Ravi and `reader` = Vikram; `auditor` is seeded but has no demo user.
These seed accounts are used by `scripts/run_demo.py` and the automated tests,
not by the client demo database.

| Permission | requester | manager | admin | reader | auditor |
| --- | :---: | :---: | :---: | :---: | :---: |
| `workflow:create` | ✓ | ✓ | ✓ | ✓ |  |
| `workflow:execute` | ✓ | ✓ | ✓ | ✓ |  |
| `workflow:view_own` | ✓ | ✓ | ✓ |  |  |
| `workflow:view_all` |  | ✓ | ✓ | ✓ | ✓ |
| `workflow:cancel` | ✓ | ✓ | ✓ |  |  |
| `approval:decide` |  | ✓ | ✓ |  |  |
| `workflow:review` |  | ✓ | ✓ |  |  |
| `user:manage` |  |  | ✓ |  |  |
| `task:retry` |  | ✓ | ✓ |  |  |
| `tool:hr_write` | ✓ | ✓ | ✓ |  |  |
| `tool:it_basic` | ✓ | ✓ | ✓ |  |  |
| `tool:it_admin` |  |  | ✓ |  |  |
| `tool:email_send` | ✓ | ✓ | ✓ | ✓ |  |
| `document:upload` | ✓ | ✓ | ✓ | ✓ |  |
| `document:upload_shared` |  |  | ✓ |  |  |
| `document:delete_any` |  |  | ✓ |  |  |
| `assistant:email` | ✓ | ✓ | ✓ | ✓ |  |

Additional rules enforced in code:

- A user can view their own workflows; `workflow:view_all` unlocks everyone's.
- Request review is separate from execution: managers and admins accept or reject
  a request (`workflow:review`), and non-admins cannot review their own requests.
- Only admins can change roles (`user:manage`); self-signup always creates a
  requester and cannot set admin or manager.
- An approval must be decided by the **exact required role**, or by an `admin`
  (break-glass).
- **Self-approval is forbidden when another eligible approver exists.** A
  single-approver deployment (such as the client demo with only the admin
  account) may approve its own request so the workflow cannot dead-end; the
  decision is logged with `self_approved: true` for audit clarity.
- `grant_admin_access` requires both `tool:it_admin` and an admin approval.
- The reader role can create and run email-only workflows; attempting an HR
  workflow fails plan validation with `422 plan_validation_error`.
- **Shared documents can only be uploaded by admins** (`document:upload_shared`);
  every other role may upload personal documents that only they can see.
- Document retrieval is filtered twice: the database row must be visible (shared
  or owned) and ChromaDB metadata must match the same rule.

---

## Workflow lifecycle

```text
DRAFT ──plan──▶ PLANNING ──needs info──▶ WAITING_FOR_INFO
                    │                          │
                    │ plan valid               │ clarify
                    ▼                          ▼
                  READY ◀──────────────── PLANNING
                    │
                 execute
                    ▼
                 RUNNING ◀──────────────┐
                    │                   │ approve
        ┌───────────┼───────────┐       │
        ▼           ▼           ▼       │
 WAITING_FOR_APPROVAL ────────────────▶─┘
        │
        ├─ reject ──▶ REJECTED (remaining steps SKIPPED)
        ├─ retry budget exhausted ──▶ FAILED
        ├─ all steps COMPLETED ──▶ COMPLETED
        └─ cancel ──▶ CANCELLED (remaining steps SKIPPED)
```

Step states: `PENDING → READY → RUNNING → COMPLETED | FAILED`, plus
`WAITING_FOR_APPROVAL` and `SKIPPED`.

---

## Planning contract and LLM safety

The planner returns **only JSON** validated by strict Pydantic models
(`extra="forbid"`). Example step:

```json
{
  "step_key": "step_2",
  "step_name": "Assign department",
  "tool_name": "assign_department",
  "input_data": {
    "employee_id": {"$ref": "step_1.response.employee_id"},
    "department": "Engineering"
  },
  "depends_on": ["step_1"],
  "requires_approval": false,
  "max_retry": 2
}
```

Safety properties:

- The model is given a **catalog and permission list**, never tool function
  bindings. It cannot call or execute anything.
- A plan is rejected if it contains an unknown tool, an unknown field, an
  inactive tool, a missing permission, an unknown approval role, a cycle, a
  duplicate key, a reference to a non-ancestor, or too many steps.
- The LLM gets **one repair attempt**; otherwise the deterministic rules planner
  is used (or the workflow stays in `DRAFT` with an error response).
- `$ref` values are resolved only from **completed** upstream steps at runtime.
- With no LLM key, `PLANNER_MODE=auto` silently uses the rules planner, so
  demos and tests never depend on the network.
- **Groq is supported out of the box and preferred.** Set `GROQ_KEY` and the
  planner, document Q&A and email drafting call Groq's OpenAI-compatible
  endpoint (`GROQ_BASE_URL`, `GROQ_MODEL`). The default
  `openai/gpt-oss-120b` handles JSON planning reliably. Groq takes precedence
  over Gemini and OpenAI. Each tool's allowed and required input fields are
  included in the prompt, so the model fills exact field names instead of
  guessing. Provider/transport errors fall back to rules; a structurally
  invalid plan gets one repair attempt, after which the workflow stays `DRAFT`
  with validation errors.
- **Gemini and OpenAI remain supported.** Set `GEMINI_API_KEY` or
  `OPENAI_API_KEY` when Groq is absent. `gemini-3.5-flash-lite` is the Gemini
  default because older models such as `gemini-2.5-flash` are retired for new
  API keys; switch `GEMINI_MODEL` to any current model your key can access.

---

## Execution semantics

### Idempotency

For every step:

```text
sha256(canonical_json({workflow_id, step_key, tool_name, input_data}))
```

is stored in `workflow_steps.idempotency_key` (unique). Tools persist their side
effect through `persist_record`, which first looks up an existing
`business_record` for the same step and record type and returns it instead of
inserting again. Consequences:

- Re-executing a terminal workflow returns the stored snapshot.
- Retrying a `COMPLETED` task returns `idempotent_replay: true`.
- A crash between the tool write and the step update cannot duplicate a record.
- Attempts and audit logs are committed independently of the business write, so
  failures are observable without leaking partial side effects.

### Retries

- `max_retry` is the number of **additional** attempts after the first one
  (default `2`, configurable per step).
- `retry_count` is the persisted budget counter; `attempt_number` is cumulative
  and derived from `tool_attempt` log rows, so manual retries continue at the
  next number rather than resetting to 1.
- Backoff is `min(base * 2^retry_count, 1.0s)`.
- A failed attempt rolls back its transaction; the retry/failed state and log
  rows are written in a separate transaction.
- Manual retry (`POST /tasks/{id}/retry`) is allowed only for a `FAILED` task in
  a non-terminal workflow. It resets the automatic budget, preserves completed
  steps and their outputs, and resumes the orchestrator.

### Approvals

- A gated tool is **not run** until an approval exists in `APPROVED` state.
- On request: approval row `PENDING`, step `WAITING_FOR_APPROVAL`, workflow
  `WAITING_FOR_APPROVAL`.
- On approve: approval `APPROVED`, step returned to `PENDING`, workflow
  `RUNNING`, then the orchestrator resumes in a separate transaction. If the
  tool fails after approval, the human decision remains committed.
- On reject: approval `REJECTED`, all unfinished steps `SKIPPED`, workflow
  `REJECTED` with a response containing the approver and comment.
- Expired approvals fail closed (`EXPIRED`); `approval_expiry_hours` defaults to
  72.

### Crash recovery

Workflow state is never cached in memory. Each loop re-reads workflow, step and
approval rows. A session-level advisory lock (`pg_try_advisory_lock`) prevents
two executions of the same workflow. On entry, leftover `RUNNING` steps are
returned to `PENDING` with an `execution_recovered` log event.

---

## Documents, RAG and assistant email

```text
Admin ──upload shared──┐
User  ──upload personal─┤──▶ text extraction ──▶ chunking ──▶ ChromaDB
                        │                                         │
                        └────────── visibility filter ◀───────────┘
                                              │
                       question ──▶ retrieve top-k ──▶ answer + sources
                                              │
                       "email someone…" ──▶ draft ──▶ user review ──▶ SMTP
```

- **Uploads.** `POST /documents` accepts PDF, DOCX, TXT, Markdown, CSV, JSON,
  HTML and XML. Text is extracted (`pypdf`, `python-docx`), normalised, chunked
  and indexed. Files are stored under `DOCUMENT_STORAGE_DIR`.
- **Shared vs personal.** `scope=shared` requires `document:upload_shared`, which
  only admins hold. `scope=personal` is private to the uploader. Listing, reading,
  asking and deleting all enforce the same rule.
- **Retrieval.** `POST /documents/ask` embeds the question with the offline
  hashing embedding function, queries ChromaDB with a metadata filter for
  `scope=shared OR owner=caller`, and asks the configured LLM to answer **only**
  from the excerpts. Without a key it returns the most relevant excerpts.
  If ChromaDB is unavailable it falls back to keyword search over stored text.
- **Extraction.** `POST /documents/{id}/extract` targets `hr_onboarding`,
  `resume`, `policy`, `invoice`, `generic` or `auto`, and optionally a list of
  field names. The result is stored on the document and returned with a summary,
  key points and warnings.
- **Assistant.** `POST /assistant/chat` answers the message and, when it detects
  an email intent, returns a draft (`to`, `subject`, `body`) for review.
  `POST /assistant/email` sends it. With no `SMTP_HOST` the delivery is recorded
  as `simulated` so the whole flow is testable offline.
- **Privacy.** ChromaDB metadata and the SQL row check are both applied, so a
  manager cannot retrieve another user's personal resume.

---

## API reference

All `/workflows`, `/tasks`, `/approvals`, `/documents`, `/assistant`, and `/admin`
endpoints require a bearer token, except `/health`, `/auth/login`, `/auth/signup`,
and `/` (service metadata).

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| `POST` | `/auth/login` | public | Email + password → JWT and user profile. |
| `POST` | `/auth/signup` | public | Self-service account; always created as `requester`. |
| `GET` | `/auth/me` | authenticated | Current user, role and permissions. |
| `GET` | `/health` | public | Liveness + database readiness. |
| `GET` | `/admin/users` | `user:manage` | List all accounts (admin only). |
| `PATCH` | `/admin/users/{id}/role` | `user:manage` | Promote or demote a user's role. |
| `DELETE` | `/admin/users/{id}` | `user:manage` | Disable a non-admin account (admins are protected). |
| `POST` | `/workflows` | `workflow:create` | Create and plan a workflow from a request. |
| `GET` | `/workflows` | view own/all | List visible workflows (`status`, `review_status`, `limit`, `offset`). |
| `GET` | `/workflows/{id}` | view own/all | Full detail: plan, steps, approvals, counts. |
| `POST` | `/workflows/{id}/plan` | `workflow:execute` | Re-plan a non-executed workflow. |
| `POST` | `/workflows/{id}/clarify` | `workflow:execute` | Answer missing-info questions and re-plan. |
| `POST` | `/workflows/{id}/validate` | `workflow:execute` | Re-run tool/RBAC/dependency/reference validation. |
| `POST` | `/workflows/{id}/execute` | `workflow:execute` | Execute until terminal or waiting. |
| `POST` | `/workflows/{id}/resume` | `workflow:execute` | Resume after approval, retry or restart. |
| `POST` | `/workflows/{id}/cancel` | `workflow:cancel` | Cancel and skip unfinished steps. |
| `POST` | `/workflows/{id}/review` | `workflow:review` | Accept or reject a request with an optional note. |
| `POST` | `/workflows/{id}/accept` | `workflow:review` | Convenience wrapper for `ACCEPTED`. |
| `POST` | `/workflows/{id}/reject` | `workflow:review` | Convenience wrapper for `REJECTED`. |
| `GET` | `/workflows/{id}/status` | view own/all | Progress, step buckets, active approvals. |
| `GET` | `/workflows/{id}/tasks` | view own/all | All steps for the workflow. |
| `GET` | `/workflows/{id}/logs` | view own/all | Chronological audit events. |
| `GET` | `/tasks/{id}` | view own/all | One step. |
| `POST` | `/tasks/{id}/retry` | `task:retry` | Manually retry a `FAILED` step. |
| `GET` | `/approvals` | `approval:decide` | Approval inbox (`?status=PENDING|ALL|...`). |
| `POST` | `/approvals/{id}/approve` | role match / admin | Approve and resume. |
| `POST` | `/approvals/{id}/reject` | role match / admin | Reject and skip the rest. |
| `GET` | `/documents` | authenticated | List shared documents plus your own (`?shared_only=true` for admins). |
| `POST` | `/documents` | `document:upload` | Multipart upload (`file`, `title`, `scope`); `shared` needs `document:upload_shared`. |
| `GET` | `/documents/{id}` | view own / shared | Document metadata and extracted fields. |
| `DELETE` | `/documents/{id}` | owner or `document:delete_any` | Delete the file, row and ChromaDB chunks. |
| `POST` | `/documents/{id}/extract` | view own / shared | Structured extraction (`document_type`, `fields`). |
| `POST` | `/documents/ask` | authenticated | RAG answer over visible documents, with cited sources. |
| `POST` | `/documents/{id}/ask` | view own / shared | RAG answer scoped to one document. |
| `POST` | `/assistant/chat` | authenticated | Q&A plus an email draft when the message asks to email someone. |
| `POST` | `/assistant/email` | `assistant:email` | Send (or simulate) an email from the caller's account. |
| `GET` | `/assistant/emails` | authenticated | The caller's recent email outbox entries. |

Interactive OpenAPI docs are served at `/docs` and `/redoc`.

---

## Web console

FastAPI serves a dependency-free console at **`/ui/`** (`/ui` redirects there).
It uses the same JWT APIs as any other client and needs **no Node, npm or build
step** — the assets are plain HTML, CSS and ES2020 JavaScript.

| Route | Purpose |
| --- | --- |
| `#/login`, `#/signup` | Sign in or create a requester account. |
| `#/workflows` | Request dashboard: description plus pending / accepted / rejected. |
| `#/create` | Natural-language composer with inline plan errors. |
| `#/workflows/{id}` | Step graph, step inspector, execute/resume/cancel/validate, missing-info form, review state, approvals, audit timeline and raw JSON. |
| `#/requests` | Review queue for managers and admins (accept / reject). |
| `#/approvals` | Pending / all / decided approval inbox (permission gated). |
| `#/documents` | Upload personal files, ask questions with cited sources, run structured extraction. |
| `#/assistant` | Chat over documents; drafts an email and lets the user review and send it. |
| `#/admin` | Admin-only user roles, pending request actions and shared-document publishing. |

Highlights:

- **State-aware actions** — Execute appears on `READY`, Resume on `FAILED`, and
  Cancel/Re-plan/Validate only when the API would accept them.
- **Permission-aware chrome** — review, approval and admin navigation appears
  only for the roles that hold the matching permission.
- **SVG Step Graph** — nodes are layered by dependency depth and coloured by status;
  click a node to jump to its step.
- **Audit timeline** — every plan, attempt, retry, review and decision, with
  expandable event data.
- **Failure recovery** — `FAILED` steps expose a Retry button for `task:retry`.
- **Documents workspace** — upload personal files, ask questions with sources,
  run structured extraction, and remove your own uploads.
- **Assistant** — chat across documents and review a generated email draft
  before it is sent from your account.
- **Operational feedback** — toast messages built from the server error envelope
  and automatic sign-out on `401`.

The console keeps no workflow state beyond the session token and the response
currently on screen; every render re-reads PostgreSQL through the API.

---

## Setup

### Prerequisites

- Python **3.11+** (tested on 3.13)
- A PostgreSQL database — **Neon** recommended, or a local PostgreSQL 15+
- Network access to the database

### 1. Install

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
```

Edit `.env`:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require&connect_timeout=10
JWT_SECRET=<random 32+ character string>
```

Generate a secret:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 3. Apply the schema

The schema contains DDL and seed data. Run it with a role that can create tables
**and** owns the target schema. On Neon that is typically `neondb_owner`, not an
application role that only has DML grants.

```bash
python scripts/init_db.py
```

Expected output ends with row counts for all 11 tables and four seeded users.

If you see `InsufficientPrivilege`, use an owner/DDL-capable connection string
for this one command, or grant the application role `CREATE` on the schema and
ownership of the 11 tables. See [Troubleshooting](#troubleshooting).

**Shared database with leftover tables?** Give the application its own schema
instead of dropping anything. Run this once as the database owner
(`neondb_owner` on Neon):

```sql
CREATE SCHEMA IF NOT EXISTS workflow AUTHORIZATION workflow_app;
GRANT USAGE, CREATE ON SCHEMA workflow TO workflow_app;
```

Then set `DB_SCHEMA=workflow` in `.env` and run `python scripts/init_db.py`.
`schema.sql` contains no hard-coded schema names, and every connection sets
`search_path` to `DB_SCHEMA`, so the 11 tables are created there while legacy
objects in `public` are left untouched.

### 4. Run

```bash
uvicorn app.main:app --reload --port 8000
```

Open <http://127.0.0.1:8000/ui/> for the web console, or
<http://127.0.0.1:8000/docs> for the OpenAPI explorer. Check health with:

```bash
curl http://127.0.0.1:8000/health
```

---

## Seeded users

The client demo database has a single account: **`ravi@company.com` / `root`**
(admin, IT). It owns the workspace, can upload/manage shared documents, and can
approve any workflow checkpoint. Because it is the only eligible approver, the
self-approval guard allows it (the audit log marks those decisions
`self_approved: true`).

`schema.sql` still contains optional demo roles (manager/requester/reader) used
by `scripts/run_demo.py` and the automated test suite; they are not created in
the current client database.

New accounts created from `/ui/#/signup` always start as `requester`; only an
admin can promote them to manager or admin from `#/admin`. Admins can also
remove non-admin accounts; admin accounts are protected and cannot be removed.
Removal disables the account (existing audit history is preserved) and blocks
further sign-in immediately.

---

## Demo

The demo is self-contained: it drives the real FastAPI app through `TestClient`,
so no separate server is needed.

```bash
python scripts/run_demo.py
```

It prints six sections and asserts each outcome:

1. **Authentication and RBAC** — all four users log in; the requester is denied
   the approval inbox with `403`.
2. **Complete workflow** — a four-step HR onboarding runs to `COMPLETED`; each
   step writes exactly one business record.
3. **Approval checkpoint** — an onboarding with IT provisioning pauses in
   `WAITING_FOR_APPROVAL`; the requester gets `403`; the manager approves and the
   workflow completes with exactly one IT account record.
4. **Rejection** — a second gated workflow is rejected; remaining steps become
   `SKIPPED` and the workflow is `REJECTED`.
5. **Simulated outage** — the welcome email fails three times
   (`FAILED`, `retry_count=2/2`), completed steps and their outputs are
   preserved, a manager manually retries, attempt `4` succeeds, and business
   record counts stay at exactly one per step.
6. **Reader RBAC** — a reader without `tool:hr_write` cannot plan an HR workflow
   (`422 plan_validation_error`).

Every run uses unique emails, so it is safe to run repeatedly against the same
database. The demo uses the deterministic rules planner so its assertions stay
stable; set `DEMO_PLANNER=llm` to plan with the configured Gemini/OpenAI provider
instead (plans may differ, so the strict checks can fail).

To explore the same scenarios by clicking instead, start the server and open
<http://127.0.0.1:8000/ui/>. Sign in as `ravi@company.com`; the admin account
can also approve checkpoints from the Approvals inbox.

---

## Tests

The suite covers step scheduling utilities, plan validation, RBAC, idempotency, full
workflow lifecycles, documents/RAG, assistant email, and the static web console
(80 tests).

```bash
# Windows PowerShell
$env:TEST_DATABASE_URL="postgresql://postgres@127.0.0.1:5432/workflow_ci?sslmode=disable"
python -m pytest -q

# macOS/Linux
TEST_DATABASE_URL="postgresql://postgres@127.0.0.1:5432/workflow_ci?sslmode=disable" \
  python -m pytest -q
```

Notes:

- Use a **disposable** database that is separate from the one the demo UI runs
  on. The session fixture applies `schema.sql` once (idempotently) and the
  authenticated fixtures log in as the four seeded demo accounts
  (`ravi`, `priya`, `rahul`, `vikram.it`).
- If `TEST_DATABASE_URL` is unset, the suite falls back to `DATABASE_URL` and
  prints a warning.
- If PostgreSQL is unreachable, database-backed tests are skipped with a clear
  message; pure unit and UI tests still run.
- Test data uses unique emails, so tests do not depend on a clean database and
  do not delete pre-existing rows. They do leave signup/workflow rows behind,
  which is why the test database should not be the demo database.

Test files:

| File | Focus |
| --- | --- |
| `tests/test_scheduler.py` | cycles, dependency order, ready steps, `$ref` resolution, plan validation. |
| `tests/test_rbac.py` | principal helpers plus API 401/403/422 behaviour. |
| `tests/test_idempotency.py` | stable keys, replay, no duplicate business records. |
| `tests/test_ui.py` | `/ui/` entrypoint, static assets, redirect, self-contained assets (no database needed). |
| `tests/test_admin_review.py` | signup role enforcement, admin role management, request accept/reject. |
| `tests/test_workflows_e2e.py` | happy path, approvals, rejection, retries, clarification, cancellation, visibility. |

---

## Example session

```bash
# 1. Login
curl -s -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"ravi@company.com","password":"root"}'

# 2. Create + plan (use the returned access_token)
curl -s -X POST http://127.0.0.1:8000/workflows \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"request":"Onboard Meera Rao (meera.rao@company.com) in Engineering and provision an IT account."}'

# 3. Execute (returns WAITING_FOR_APPROVAL)
curl -s -X POST http://127.0.0.1:8000/workflows/$WORKFLOW_ID/execute \
  -H "Authorization: Bearer $TOKEN"

# 4. Approval inbox (admin can break-glass; a manager role also works)
curl -s http://127.0.0.1:8000/approvals \
  -H "Authorization: Bearer $ADMIN_TOKEN"

# 5. Approve (resumes and completes)
curl -s -X POST http://127.0.0.1:8000/approvals/$APPROVAL_ID/approve \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"comment":"approved"}'

# 6. Inspect
curl -s http://127.0.0.1:8000/workflows/$WORKFLOW_ID/status -H "Authorization: Bearer $TOKEN"
curl -s http://127.0.0.1:8000/workflows/$WORKFLOW_ID/logs   -H "Authorization: Bearer $TOKEN"
```

For local exploration only, `DEV_HEADER_AUTH=true` allows
`X-User-Email: ravi@company.com` instead of a bearer token. Leave it `false`
otherwise.

---

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | required | PostgreSQL/Neon URL. `sslmode=require` and `connect_timeout=10` are added if missing. |
| `DB_SCHEMA` | `public` | Schema holding the 13 tables. |
| `AUTO_INIT_DB` | `false` | Apply `schema.sql` on startup (needs DDL rights). |
| `TEST_DATABASE_URL` | empty | Disposable database for pytest. |
| `APP_ENV` | `development` | `production` disables permissive CORS. |
| `LOG_LEVEL` | `INFO` | Python log level. |
| `JWT_SECRET` | required, 32+ chars | HS256 signing secret. |
| `JWT_ALGORITHM` | `HS256` | JWT algorithm. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `720` | Token lifetime. |
| `DEV_HEADER_AUTH` | `false` | Enable `X-User-Email` authentication. |
| `PLANNER_MODE` | `auto` | `auto`, `rules`, or `llm`. |
| `GROQ_KEY` | empty | Groq key; preferred over Gemini and OpenAI. |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Groq OpenAI-compatible endpoint. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model for planning and document Q&A. |
| `GEMINI_API_KEY` | empty | Gemini key; used when Groq is absent. |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` | Gemini OpenAI-compatible endpoint. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini planning model. |
| `OPENAI_API_KEY` | empty | Alternative LLM key when Groq and Gemini are absent. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible endpoint. |
| `OPENAI_MODEL` | `gpt-4o-mini` | Planning model. |
| `OPENAI_TIMEOUT_SECONDS` | `30` | LLM call timeout (both providers). |
| `MAX_WORKFLOW_STEPS` | `20` | Plan size limit. |
| `DEFAULT_MAX_RETRY` | `2` | Additional attempts per step. |
| `RETRY_BACKOFF_SECONDS` | `0.05` | Base backoff. |
| `APPROVAL_EXPIRY_HOURS` | `72` | Approval time-to-live. |
| `CHROMA_DIR` | `data/chroma` | Persistent ChromaDB directory (created on first upload). |
| `DOCUMENT_STORAGE_DIR` | `data/documents` | Where uploaded files are stored. |
| `DOCUMENT_MAX_BYTES` | `10485760` | Per-file upload limit (10 MB). |
| `DOCUMENT_CHUNK_SIZE` | `900` | Characters per indexed chunk. |
| `DOCUMENT_CHUNK_OVERLAP` | `150` | Overlap between chunks. |
| `RAG_TOP_K` | `5` | Default number of retrieved chunks. |
| `SMTP_HOST` | empty | SMTP server. When empty, email is recorded as simulated. |
| `SMTP_PORT` | `587` | SMTP port (`465` uses implicit TLS). |
| `SMTP_USERNAME` | empty | SMTP login. |
| `SMTP_PASSWORD` | empty | SMTP password. |
| `SMTP_FROM` | empty | From address (falls back to the username). |
| `SMTP_USE_TLS` | `true` | STARTTLS for non-465 ports. |
| `SMTP_TIMEOUT_SECONDS` | `10` | SMTP socket timeout. |

---

## Design decisions

- **Database is the workflow state machine.** No in-memory run state means
  restarts, deployments and multiple workers cannot lose progress.
- **Advisory lock over row polling.** `pg_try_advisory_lock` gives a cheap,
  correct per-workflow mutex without a separate queue. Concurrent execute calls
  return `409 workflow_execution_in_progress`.
- **Approval authorises a tool, it does not replace it.** Approving moves the
  step back to `PENDING`; the orchestrator then runs the gated tool exactly once.
  This keeps approval and execution in separate transactions.
- **Cumulative attempt numbers.** Auto-retries and manual retries share one
  attempt sequence derived from audit logs, making incident review unambiguous.
- **Deterministic simulated tools.** External references are `uuid5` values over
  `workflow_id`, `step_key` and a prefix, so a replayed tool returns the same
  `EMP-…`, `ITA-…`, `EMAIL-…` identifiers.
- **Rules planner as the default.** It makes the project testable offline while
  keeping the LLM path strictly JSON-only and optional.
- **One role per user.** Simpler RBAC for the assignment; the schema supports
  adding a join table later without changing the API contract.
- **Synchronous execution.** `execute` drives the workflow steps in-request. The same
  orchestrator can be invoked by a worker later without code changes; the
  advisory lock already makes it safe.

### Assumptions

- The business tools are **simulated**; no real HRIS, IdP or SMTP is contacted.
- Dates are stored as strings in tool inputs; validation is intentionally light.
- Approval role is derived from the tool spec (`manager` for IT accounts,
  `admin` for admin grants) unless the plan supplies one.
- The reader role models an IT observer who may run email-only workflows; it has
  no HR/IT write permissions.

---

## Troubleshooting

### `InsufficientPrivilege` / `permission denied for schema public`

The connection role cannot create tables. For Neon:

- Run `scripts/init_db.py` with the **owner** role (usually `neondb_owner`), or
- Ask the owner to run:

  ```sql
  GRANT CREATE ON SCHEMA public TO workflow_app;
  ALTER TABLE roles OWNER TO workflow_app;
  -- ...repeat for all 13 tables, or:
  REASSIGN OWNED BY neondb_owner TO workflow_app;  -- owner only
  ```

Then rerun `python scripts/init_db.py`.

### DNS failures for `*.neon.tech`

Some ISPs refuse Neon DNS queries. If public DNS resolves the host but the
system resolver does not, pin the address while keeping the hostname for TLS:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require&connect_timeout=10&hostaddr=54.255.3.74
```

`hostaddr` controls the TCP destination; `host` still drives SNI/certificate
verification. Update the IP if Neon changes it.

### `422 plan_validation_error`

The generated plan failed validation. The response lists every error, e.g.
`Role lacks permission 'tool:hr_write' required by tool 'create_employee'`.
Use a role with the required tool permission, or rephrase the request.

### Workflow stuck in `WAITING_FOR_APPROVAL`

Check `GET /approvals?status=ALL`. The required role must match the approver's
role (admins may break-glass). Self-approval is only allowed when no other
account can decide approvals, which is intentional for the single-admin demo;
add a second approver to restore strict four-eyes. Expired approvals must be
re-requested by replanning/retrying.

### Tests skip database cases

`TEST_DATABASE_URL` (or `DATABASE_URL`) is unreachable or points at a database
without the schema. Confirm with `python -c "from app.database.connection import Database; print(Database().health())"`.

---

## Security notes

- Passwords are hashed with **bcrypt** (`rounds=12`); failed logins burn
  comparable time even for unknown emails.
- JWTs are signed with HS256, require `exp` and `sub`, and expire.
- Production should disable `DEV_HEADER_AUTH` and restrict CORS.
- Every SQL statement is parameterised (`%s`); there is no string interpolation
  of user data.
- Tool executions are permission-checked against the **workflow creator's**
  role, not the caller's, preventing privilege escalation via a manager's token.
- The LLM never receives tool bindings or database access; it only returns
  validated JSON.
- Approval self-dealing is blocked; rejection and cancellation are audited.
- Errors are returned as `{detail, code, ...}` without leaking stack traces.
- `logs` is append-only by convention; the API never edits or deletes events.

---

## Limitations and next steps

- Replace the simulated workflow tools with real adapters (HRIS, IdP) behind the
  same `ToolSpec` interface. Assistant email already supports real SMTP.
- Move execution to a background worker/queue for long-running tools; the
  orchestrator and advisory lock are already worker-safe.
- Add refresh tokens, SSO/OIDC, per-tenant isolation and rate limiting for a
  multi-user deployment.
- Add approval delegation, group approvers and notification delivery.
- Add metrics/tracing (OpenTelemetry) and a read model for dashboards.
- Consider partitioning `logs` and archiving `business_record` as volume grows.
- Document retrieval uses a deterministic offline hashing embedding so the demo
  works without a model download. Swap in a real embedding model and per-tenant
  Chroma collections for production quality and isolation.
- Add OCR for scanned/image-only PDFs, antivirus scanning and object storage for
  uploads; the current extractor only reads embedded text.

---

**License:** demonstration code; adapt freely for evaluation and learning.
