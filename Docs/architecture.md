# Architecture

This document describes the runtime architecture of the **Autonomous Business
Workflow Automation Assistant**. The diagrams are written in
[Mermaid](https://mermaid.js.org/) and render automatically on GitHub, GitLab and
many Markdown viewers.

---

## 1. System architecture

```mermaid
flowchart TB
    subgraph CLIENT["Client"]
        UI["Web console /ui/<br/>HTML · CSS · JS"]
        CLI["API clients<br/>curl · OpenAPI /docs"]
    end

    subgraph API["FastAPI application"]
        MW["Middleware<br/>request id · CORS · error envelope"]
        subgraph ROUTES["REST routes"]
            R_AUTH["/auth"]
            R_WF["/workflows · /tasks"]
            R_APPR["/approvals"]
            R_DOC["/documents"]
            R_ASST["/assistant"]
            R_ADMIN["/admin"]
            R_HEALTH["/health"]
        end
        DEPS["Auth + RBAC dependencies<br/>JWT · Principal · permissions"]
    end

    subgraph SVC["Application services"]
        WFS["WorkflowService<br/>create · plan · clarify · execute"]
        DOCS["DocumentService<br/>upload · extract · ask"]
        ASST["AssistantService<br/>chat · email draft · send"]
    end

    subgraph AGENTS["Agent layer"]
        PLAN["PlanningAgent<br/>LangGraph state machine"]
        VALID["PlanValidator<br/>tools · RBAC · DAG · refs"]
        DOCA["DocumentAgent<br/>structured extraction"]
    end

    subgraph ENGINE["Workflow engine"]
        ORCH["Orchestrator<br/>advisory lock · run loop · recovery"]
        DAG["dag_scheduler<br/>cycles · topo order · ready steps · $refs"]
        EXEC["TaskExecutor<br/>input resolution · tool call · retries"]
        RETRY["retry_manager<br/>idempotency keys · backoff"]
        APPR["ApprovalManager<br/>pending · decide · resume/reject"]
    end

    subgraph TOOLS["Tool layer (7 allow-listed tools)"]
        REG["registry"]
        HR["hr.py<br/>create_employee · assign_department<br/>generate_onboarding_docs"]
        IT["it.py<br/>create_it_account · grant_admin_access"]
        EMAIL["email.py<br/>send_welcome_email · send_notification_email"]
    end

    subgraph DATA["Repositories and storage"]
        REPOS["Repositories<br/>users · roles · tools · workflows · steps<br/>approvals · records · logs · documents · email"]
        RAG["RAG store<br/>hashing embeddings · ChromaDB"]
        FILES["Uploaded files<br/>data/documents"]
    end

    subgraph EXT["External services"]
        LLM["Gemini / OpenAI-compatible LLM"]
        SMTP["SMTP server (optional)"]
    end

    DB[("Neon PostgreSQL<br/>13 tables")]

    UI --> MW
    CLI --> MW
    MW --> ROUTES
    ROUTES --> DEPS
    ROUTES --> WFS

    WFS --> PLAN
    WFS --> ORCH
    WFS --> DOCS
    WFS --> ASST

    PLAN --> VALID
    PLAN --> LLM
    DOCA --> LLM

    ORCH --> DAG
    ORCH --> EXEC
    ORCH --> APPR
    EXEC --> RETRY
    EXEC --> REG

    REG --> HR
    REG --> IT
    REG --> EMAIL
    EMAIL --> SMTP

    WFS --> REPOS
    ORCH --> REPOS
    EXEC --> REPOS
    TOOLS --> REPOS
    REPOS --> DB

    DOCS --> DOCA
    DOCS --> RAG
    DOCS --> FILES
    ASST --> RAG
    ASST --> LLM
    ASST --> SMTP
```

### Layer responsibilities

| Layer | Modules | Responsibility |
| --- | --- | --- |
| **API edge** | `app/main.py`, `app/api/routes/*` | HTTP contract, request ids, error envelope, static UI |
| **Auth / RBAC** | `app/core/security.py`, `app/api/deps.py`, `app/models/principal.py` | bcrypt, JWT, permission checks |
| **Services** | `app/services/*`, `app/engine/workflow_service.py` | Application use-cases and orchestration entrypoints |
| **Agents** | `app/agents/*` | Natural language → validated JSON plan; document extraction |
| **Engine** | `app/engine/*` | DAG scheduling, step execution, retries, approvals, crash recovery |
| **Tools** | `app/tools/*` | The only seven side-effecting operations in the system |
| **Repositories** | `app/database/repositories/*` | Parameterised raw SQL inside explicit transactions |
| **Storage** | `app/rag/*`, `data/` | ChromaDB vectors, uploaded files, PostgreSQL source of truth |

---

## 2. Request lifecycle: natural language to completed workflow

```mermaid
sequenceDiagram
    autonumber
    actor U as Requester
    participant UI as Web console
    participant API as FastAPI
    participant S as WorkflowService
    participant P as PlanningAgent
    participant V as PlanValidator
    participant DB as PostgreSQL
    participant O as Orchestrator
    participant E as TaskExecutor
    participant T as Tool
    participant A as ApprovalManager
    actor M as Approver

    U->>UI: Enter a business request
    UI->>API: POST /workflows
    API->>S: create(request, principal)
    S->>DB: INSERT workflows (PLANNING)
    S->>P: plan(request, permissions, catalog)
    P->>P: analyze → detect missing → generate JSON
    P->>V: validate(plan)
    V-->>P: normalised plan or errors

    alt Missing information
        P-->>S: NEEDS_INFO
        S->>DB: UPDATE workflow WAITING_FOR_INFO
        S-->>UI: 200 + missing-info questions
        U->>UI: Answer the questions
        UI->>API: POST /workflows/{id}/clarify
        API->>S: clarify(answers)
        S->>P: re-plan with hints
    end

    P-->>S: PLANNED
    S->>DB: INSERT workflow_steps + step_dependencies
    S->>DB: UPDATE workflow READY + audit log
    S-->>UI: 201 WorkflowDetail

    U->>UI: Execute
    UI->>API: POST /workflows/{id}/execute
    API->>O: execute(workflow_id)
    O->>DB: pg_try_advisory_lock + recover RUNNING steps

    loop Until terminal or waiting
        O->>DB: Read ready steps and approval state
        O->>E: execute_step(step)
        E->>DB: Resolve $ref inputs from completed steps

        alt Step requires human approval
            E->>A: request approval
            A->>DB: INSERT approval_request (PENDING)
            A->>DB: step + workflow WAITING_FOR_APPROVAL
            O-->>API: paused
            API-->>UI: WAITING_FOR_APPROVAL
            M->>API: POST /approvals/{id}/approve
            API->>A: approve()
            A->>DB: APPROVED · step PENDING · workflow RUNNING
            A->>O: resume()
        else Executable step
            E->>T: run tool(inputs)
            T->>DB: INSERT business_record (idempotent)
            E->>DB: UPDATE step COMPLETED + INSERT logs
        end
    end

    O->>DB: UPDATE workflow COMPLETED / FAILED
    O-->>API: ExecuteResponse
    API-->>UI: status + step counts + response
```

---

## 3. Workflow state machine

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> PLANNING: plan
    PLANNING --> WAITING_FOR_INFO: missing information
    WAITING_FOR_INFO --> PLANNING: clarify
    PLANNING --> READY: valid plan
    PLANNING --> DRAFT: validation errors
    READY --> RUNNING: execute
    RUNNING --> WAITING_FOR_APPROVAL: gated step
    WAITING_FOR_APPROVAL --> RUNNING: approve
    WAITING_FOR_APPROVAL --> REJECTED: reject
    RUNNING --> COMPLETED: all steps completed
    RUNNING --> FAILED: retries exhausted
    RUNNING --> CANCELLED: cancel
    READY --> CANCELLED: cancel
    FAILED --> RUNNING: retry / resume
    COMPLETED --> [*]
    FAILED --> [*]
    REJECTED --> [*]
    CANCELLED --> [*]
```

Step states: `PENDING → READY → RUNNING → COMPLETED | FAILED`, plus
`WAITING_FOR_APPROVAL` and `SKIPPED`.

---

## 4. Planning agent internals (LangGraph)

```mermaid
flowchart LR
    START([request]) --> ANALYZE["analyze<br/>intent + entities"]
    ANALYZE --> MISSING{"missing<br/>information?"}
    MISSING -- yes --> FINAL1["finalize<br/>NEEDS_INFO"]
    MISSING -- no --> GENERATE["generate plan<br/>LLM or rules"]
    GENERATE --> VALIDATE["validate plan"]
    VALIDATE --> ERRORS{"errors?"}
    ERRORS -- yes, one repair --> REPAIR["LLM repair attempt"]
    REPAIR --> VALIDATE
    ERRORS -- no --> FINAL2["finalize<br/>PLANNED"]
    ERRORS -- yes, no repair --> FINAL3["finalize<br/>INVALID"]
    FINAL1 --> END([result])
    FINAL2 --> END
    FINAL3 --> END
```
