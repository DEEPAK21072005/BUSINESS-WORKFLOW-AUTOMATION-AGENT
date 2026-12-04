# Autonomous Business Workflow Automation Assistant

<p align="center">

**An AI-powered autonomous business workflow orchestration and execution platform**

Transform natural-language business requests into structured, executable workflows with intelligent planning, dependency resolution, automated tool execution, human approvals, persistent state management, and failure recovery.

</p>

---

## 1. Project Overview

The **Autonomous Business Workflow Automation Assistant** is an AI-powered platform designed to automate complex and repetitive business operations.

Traditional business automation systems require users to manually configure workflows, define conditions, connect tools, and specify execution sequences.

Our system introduces an intelligent automation layer that allows users to describe business requirements in natural language. The AI interprets the request, generates a structured workflow, identifies dependencies, and passes the workflow to a custom execution engine.

The execution engine manages the entire lifecycle, including task scheduling, business tool execution, approval management, persistent state, error handling, and recovery.

### Example Business Scenario: Employee Onboarding

A manager provides the following instruction:

> Onboard a new employee named Deepak as an AI Engineer in the Engineering department. Create the employee record, assign the department, generate onboarding documents, request manager approval, and send a welcome email after approval.

The system automatically:

1. Understands the business request.
2. Extracts the required information.
3. Generates a structured workflow.
4. Creates a Directed Acyclic Graph (DAG).
5. Resolves task dependencies.
6. Executes independent operations.
7. Pauses execution for manager approval.
8. Resumes execution after approval.
9. Sends the welcome notification.
10. Stores execution history and final status.

**Core Principle:**

The AI determines what needs to happen, while the workflow engine determines how it should happen reliably.

---

## 2. Problem Statement

Businesses perform numerous repetitive operations across departments such as HR, IT, Finance, and Administration.

Existing automation approaches often face the following limitations:

- Manual workflow configuration.
- Lack of intelligent task planning.
- Rigid execution sequences.
- Difficulty managing task dependencies.
- Limited human approval integration.
- Poor visibility into execution status.
- Failure handling that requires manual intervention.
- Lack of reliable execution-state persistence.
- Duplicate execution of business operations.

Our objective is to develop an autonomous system that addresses these challenges through intelligent planning and reliable workflow execution.

---

## 3. Proposed Solution

We propose a modular AI-powered business workflow automation platform consisting of two major subsystems.

### A. Intelligent Planning System

Responsible for understanding user instructions and generating structured workflows.

Responsibilities:

- Natural-language understanding.
- Business request extraction.
- LLM-based task planning.
- Structured JSON generation.
- Workflow validation.
- DAG construction.
- Dependency identification.

### B. Workflow Execution System

Responsible for executing the generated workflow reliably.

Responsibilities:

- Workflow orchestration.
- Dependency resolution.
- Task scheduling.
- Business tool execution.
- Approval management.
- State persistence.
- Retry and recovery.
- Execution logging.
- Duplicate execution prevention.

---

# 4. System Architecture

## 4.1 High-Level Architecture (HLD)

```mermaid
flowchart TB
    U["Business User"]
    UI["User Interface / Swagger"]
    API["FastAPI Backend"]

    subgraph AI["INTELLIGENT PLANNING LAYER"]
        NLP["Natural Language Processing"]
        LLM["LLM Planning Agent"]
        VALID["Workflow Validation"]
        DAG["DAG Generation"]
    end

    subgraph ENGINE["WORKFLOW EXECUTION LAYER"]
        ORCH["Workflow Orchestrator"]
        DEP["Dependency Resolver"]
        SCHED["Task Scheduler"]
        EXEC["Task Executor"]
        STATE["State Manager"]
        REC["Recovery Manager"]
    end

    subgraph TOOLS["BUSINESS TOOL EXECUTION"]
        HR["HR Tools"]
        EMAIL["Email Tools"]
        IT["IT Tools"]
        CUSTOM["Custom Business Tools"]
    end

    subgraph APPROVAL["HUMAN-IN-THE-LOOP"]
        AM["Approval Manager"]
        HUMAN["Manager Approval"]
    end

    subgraph DATA["PERSISTENCE LAYER"]
        DB["PostgreSQL"]
        LOG["Execution Logs"]
    end

    U --> UI
    UI --> API
    API --> NLP
    NLP --> LLM
    LLM --> VALID
    VALID --> DAG
    DAG --> ORCH

    ORCH --> DEP
    DEP --> SCHED
    SCHED --> EXEC

    EXEC --> HR
    EXEC --> EMAIL
    EXEC --> IT
    EXEC --> CUSTOM

    EXEC --> AM
    AM --> HUMAN
    HUMAN --> AM

    ORCH --> STATE
    EXEC --> REC
    REC --> ORCH

    STATE --> DB
    EXEC --> LOG
    LOG --> DB
    DB --> STATE
```

### Architecture Explanation

| Layer | Responsibility |
|---|---|
| Presentation Layer | Accepts business instructions and displays execution progress. |
| API Layer | Handles requests, validation and communication. |
| AI Planning Layer | Converts natural language into structured workflow definitions. |
| Workflow Execution Layer | Controls scheduling, task execution and dependencies. |
| Business Tool Layer | Executes real or simulated business operations. |
| Approval Layer | Handles human decisions and execution checkpoints. |
| Persistence Layer | Stores workflows, tasks, approvals and execution history. |

## 4.2 Low-Level Architecture (LLD)

The application follows a modular, layered architecture.

```mermaid
flowchart TB
    A["FastAPI Routes"]
    B["Request Validation"]
    C["Workflow Service"]

    subgraph PLANNING["Planning Components"]
        D["LLM Client"]
        E["Planning Agent"]
        F["Workflow Parser"]
        G["Workflow Validator"]
    end

    subgraph EXECUTION["Execution Components"]
        H["Workflow Orchestrator"]
        I["Dependency Resolver"]
        J["Task Scheduler"]
        K["Task Executor"]
        L["Tool Registry"]
    end

    subgraph CONTROL["Control Components"]
        M["Approval Manager"]
        N["State Manager"]
        O["Retry Manager"]
        P["Execution Logger"]
    end

    subgraph DATABASE["Database Components"]
        Q["Database Connection Manager"]
        R["Query Executor"]
        S["Repository Layer"]
        T["PostgreSQL"]
    end

    A --> B --> C
    C --> D
    D --> E --> F --> G
    G --> H
    H --> I --> J --> K
    K --> L

    H --> M
    H --> N
    K --> O
    K --> P

    N --> Q
    P --> Q
    M --> S
    Q --> R --> S --> T
```

---

# 5. Workflow Lifecycle

The platform follows a controlled workflow execution lifecycle.

```mermaid
flowchart TD
    A["User Business Request"]
    B["Request Validation"]
    C["LLM Workflow Planning"]
    D["Structured Workflow JSON"]
    E["Workflow Validation"]
    F["DAG Construction"]
    G["Dependency Resolution"]
    H["Ready Task Identification"]
    I["Task Execution"]
    J{"Execution Result?"}
    K["Update Task State"]
    L{"Approval Required?"}
    M["Wait for Human Approval"]
    N{"Approved?"}
    O["Continue Workflow"]
    P["Retry / Recovery"]
    Q["Workflow Completed"]
    R["Workflow Rejected / Failed"]

    A --> B --> C --> D --> E --> F --> G --> H --> I
    I --> J
    J -->|Success| K
    J -->|Failure| P
    P -->|Retry| I
    P -->|Unrecoverable| R
    K --> L
    L -->|Yes| M
    L -->|No| O
    M --> N
    N -->|Yes| O
    N -->|No| R
    O --> G
    G -->|All tasks completed| Q
```

### Workflow States

| State | Description |
|---|---|
| CREATED | Workflow has been created. |
| PLANNING | AI is generating the workflow. |
| READY | Workflow is validated and ready for execution. |
| RUNNING | Tasks are being executed. |
| WAITING_FOR_APPROVAL | Human approval is required. |
| PAUSED | Workflow execution is temporarily stopped. |
| COMPLETED | All required tasks are completed. |
| FAILED | Workflow execution has failed. |
| CANCELLED | Workflow was cancelled. |

### Task States

- PENDING
- READY
- RUNNING
- COMPLETED
- FAILED
- WAITING_FOR_APPROVAL
- RETRYING
- SKIPPED
- CANCELLED

---

# 6. DAG-Based Workflow Management

A Directed Acyclic Graph (DAG) represents the relationship between individual workflow tasks.

Each node represents an operation, and each directed edge represents a dependency.

### Example: Employee Onboarding

```mermaid
flowchart TD
    A["Create Employee Record"]
    B["Assign Department"]
    C["Generate Onboarding Documents"]
    D["Request Manager Approval"]
    E["Send Welcome Email"]
    F["Complete Onboarding"]

    A --> B
    A --> C
    B --> D
    C --> D
    D --> E
    E --> F
```

### Why DAG?

DAG-based execution provides:

- Dependency-aware task execution.
- Identification of independently executable tasks.
- Parallel execution opportunities.
- Prevention of circular dependencies.
- Better scheduling and resource utilization.
- Controlled workflow progression.

### Dependency Resolution

The dependency resolver uses topological sorting to identify tasks that can execute.

A task becomes READY only when all its required predecessor tasks have completed successfully.

---

# 7. AI Planning Architecture

The AI planning layer converts user instructions into structured workflow definitions.

### Planning Pipeline

```text
Natural Language Input
        |
        v
Request Understanding
        |
        v
Business Information Extraction
        |
        v
LLM-Based Workflow Planning
        |
        v
Structured JSON Generation
        |
        v
Workflow Schema Validation
        |
        v
Dependency Identification
        |
        v
DAG Generation
        |
        v
Execution Engine
```

### Responsibilities of the LLM

- Understand business intent.
- Identify required operations.
- Extract entities and parameters.
- Select appropriate business tools.
- Identify task relationships.
- Generate structured workflow definitions.

### Important Design Principle

The LLM must not directly execute arbitrary business operations.

It generates a structured plan. The backend validates that plan, checks available tools and permissions, and passes approved operations to the execution engine.

---

# 8. Business Tool Execution Architecture

The tool execution subsystem allows the workflow engine to interact with different business systems.

### Initial Business Tools

| Business Domain | Example Operations |
|---|---|
| HR | Create employee, update employee, assign department. |
| Email | Send welcome email, send notification. |
| IT | Create account request, request system access. |
| Documents | Generate onboarding documents. |
| Approval | Submit approval request, retrieve decision. |

### Tool Execution Flow

```mermaid
flowchart TD
    A["Workflow Task"]
    B["Tool Registry"]
    C["Tool Identification"]
    D["Input Validation"]
    E["Permission Check"]
    F["Tool Execution"]
    G{"Result"}
    H["Save Result"]
    I["Return Failure"]
    J["Update Workflow State"]

    A --> B --> C --> D --> E --> F --> G
    G -->|Success| H --> J
    G -->|Failure| I --> J
```

### Tool Registry

The Tool Registry maintains the available business tools and their execution interfaces.

Each tool should define:

- Tool name.
- Description.
- Input schema.
- Output schema.
- Execution function.
- Permission requirements.
- Idempotency behavior.

Tools should be registered through controlled Python interfaces rather than allowing arbitrary LLM-generated code execution.

---

# 9. Human-in-the-Loop Approval System

Certain business operations require human authorization before execution.

Examples:

- Employee onboarding approval.
- Financial transaction approval.
- IT access authorization.
- Sensitive business record updates.

### Approval Lifecycle

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant A as Approval Manager
    participant DB as PostgreSQL
    participant M as Manager

    O->>A: Request Approval
    A->>DB: Store Approval Request
    A-->>M: Notify Manager

    M->>A: Approve / Reject
    A->>DB: Update Decision

    A-->>O: Approval Result

    alt Approved
        O->>O: Resume Workflow
    else Rejected
        O->>O: Stop or Handle Rejection
    end
```

### Important Requirements

- Persist approval requests.
- Store approver identity.
- Store approval timestamps.
- Support approval and rejection.
- Pause dependent task execution.
- Resume execution after approval.
- Maintain an audit trail.

LangGraph can support the planning and agent workflow, while the application-level approval manager controls the actual business workflow checkpoint and persistence.

---

# 10. Database Architecture

Database: PostgreSQL

Database access will be implemented using a custom database layer.

**Restrictions:**
- SQLAlchemy is not permitted.
- ORM-based database access is not permitted.
- Database operations must use explicitly written SQL queries.
- Implement our own connection management, query execution and repository abstractions.

### Proposed Database Schema

```mermaid
erDiagram
    USERS ||--o{ WORKFLOWS : creates
    WORKFLOWS ||--o{ WORKFLOW_TASKS : contains
    WORKFLOW_TASKS ||--o{ TASK_DEPENDENCIES : has
    WORKFLOW_TASKS ||--o{ APPROVALS : requires
    WORKFLOWS ||--o{ EXECUTION_LOGS : records
    WORKFLOW_TASKS ||--o{ EXECUTION_LOGS : generates
    WORKFLOWS ||--o{ WORKFLOW_EXECUTIONS : tracks
    WORKFLOW_EXECUTIONS ||--o{ EXECUTION_LOGS : records

    USERS {
        int user_id PK
        string name
        string email
        string role
        timestamp created_at
    }

    WORKFLOWS {
        int workflow_id PK
        int user_id FK
        string workflow_name
        string status
        json workflow_definition
        timestamp created_at
        timestamp updated_at
    }

    WORKFLOW_TASKS {
        int task_id PK
        int workflow_id FK
        string task_name
        string tool_name
        json input_data
        json output_data
        string status
        int retry_count
        timestamp created_at
        timestamp updated_at
    }

    TASK_DEPENDENCIES {
        int dependency_id PK
        int task_id FK
        int depends_on_task_id FK
    }

    APPROVALS {
        int approval_id PK
        int task_id FK
        int approver_id FK
        string status
        string comments
        timestamp requested_at
        timestamp decided_at
    }

    WORKFLOW_EXECUTIONS {
        int execution_id PK
        int workflow_id FK
        string status
        timestamp started_at
        timestamp completed_at
    }

    EXECUTION_LOGS {
        int log_id PK
        int workflow_id FK
        int task_id FK
        int execution_id FK
        string event_type
        text message
        timestamp created_at
    }
```

### Database Responsibilities

- Workflow persistence.
- Task persistence.
- Dependency mapping.
- Approval history.
- Execution tracking.
- Tool execution results.
- Retry tracking.
- Audit logging.

Use database transactions for critical state changes.

Use appropriate foreign keys, indexes, constraints and timestamps.

---

# 11. State Management and Recovery

The State Manager ensures that workflow execution can continue from the correct point.

For example:

If a workflow has five tasks and the fourth task fails, the system should not unnecessarily execute the first three completed tasks again.

### Recovery Mechanism

```mermaid
flowchart TD
    A["Execute Task"]
    B{"Success?"}
    C["Persist Completed State"]
    D["Persist Failure Details"]
    E{"Retry Available?"}
    F["Increment Retry Count"]
    G["Execute Again"]
    H["Mark Task Failed"]
    I["Resume Workflow"]
    J["Workflow Failure"]

    A --> B
    B -->|Yes| C --> I
    B -->|No| D --> E
    E -->|Yes| F --> G --> A
    E -->|No| H --> J
```

### Reliability Features

1. Persistent workflow state.
2. Task-level status management.
3. Retry limits.
4. Failure logging.
5. Idempotency keys.
6. Database transactions.
7. Execution checkpoints.
8. Recovery after server restart.

**Important:** Exactly-once execution cannot be guaranteed merely through retries. Critical external operations need idempotency controls and appropriate handling of uncertain execution outcomes.

---

# 12. Proposed Technology Stack

| Category | Technology |
|---|---|
| Programming Language | Python |
| Backend Framework | FastAPI |
| API Documentation | Swagger / OpenAPI |
| AI Integration | LLM |
| Agent Workflow | LangGraph |
| Workflow Representation | JSON |
| Dependency Management | Custom DAG implementation |
| Workflow Execution | Custom Python Orchestrator |
| Database | PostgreSQL |
| Database Connectivity | PostgreSQL driver |
| Database Architecture | Custom connection manager, query executor and repositories |
| Validation | Pydantic |
| Testing | Pytest |
| Version Control | Git and GitHub |

### Technology Design Decisions

- FastAPI handles HTTP requests and backend communication.
- Pydantic validates request and workflow structures.
- LangGraph supports AI planning and agent orchestration.
- The custom DAG implementation handles business task dependencies.
- The custom workflow orchestrator controls execution.
- PostgreSQL stores persistent workflow information.
- Explicit SQL queries are used instead of ORM abstractions.

LangGraph is not a replacement for our complete business workflow engine. It supports the agent/planning side, while our custom engine handles durable business execution and task lifecycle management.

---

# 13. Backend API Design

Proposed REST API endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /workflows | Create a workflow request |
| GET | /workflows | List workflows |
| GET | /workflows/{id} | Get workflow details |
| POST | /workflows/{id}/plan | Generate workflow plan |
| POST | /workflows/{id}/validate | Validate workflow |
| POST | /workflows/{id}/execute | Start execution |
| GET | /workflows/{id}/status | Get execution status |
| GET | /workflows/{id}/tasks | List workflow tasks |
| GET | /tasks/{id} | Get task details |
| POST | /tasks/{id}/retry | Retry a failed task |
| GET | /approvals | List approval requests |
| POST | /approvals/{id}/approve | Approve a request |
| POST | /approvals/{id}/reject | Reject a request |
| GET | /workflows/{id}/logs | Retrieve execution logs |
| POST | /workflows/{id}/cancel | Cancel workflow |

All endpoints should implement appropriate validation, authentication and authorization as required.

---

# 14. Suggested Project Directory Structure

```text
autonomous-business-automation/
│
├── app/
│   │
│   ├── main.py
│   │
│   ├── api/
│   │   ├── routes/
│   │   │   ├── workflow_routes.py
│   │   │   ├── task_routes.py
│   │   │   ├── approval_routes.py
│   │   │   └── execution_routes.py
│   │   └── dependencies.py
│   │
│   ├── agents/
│   │   ├── planning_agent.py
│   │   ├── request_analyzer.py
│   │   ├── workflow_generator.py
│   │   └── prompts/
│   │       └── planning_prompt.py
│   │
│   ├── engine/
│   │   ├── orchestrator.py
│   │   ├── task_scheduler.py
│   │   ├── task_executor.py
│   │   ├── state_manager.py
│   │   ├── retry_manager.py
│   │   └── recovery_manager.py
│   │
│   ├── tools/
│   │   ├── tool_registry.py
│   │   ├── hr_tools.py
│   │   ├── email_tools.py
│   │   ├── it_tools.py
│   │   └── document_tools.py
│   │
│   ├── approvals/
│   │   ├── approval_manager.py
│   │   └── approval_service.py
│   │
│   ├── database/
│   │   ├── connection.py
│   │   ├── query_executor.py
│   │   ├── transaction_manager.py
│   │   ├── repositories/
│   │   │   ├── workflow_repository.py
│   │   │   ├── task_repository.py
│   │   │   ├── approval_repository.py
│   │   │   └── execution_repository.py
│   │   └── schema.sql
│   │
│   ├── models/
│   │   ├── workflow.py
│   │   ├── task.py
│   │   ├── approval.py
│   │   └── execution.py
│   │
│   ├── schemas/
│   │   ├── workflow_schema.py
│   │   ├── task_schema.py
│   │   └── approval_schema.py
│   │
│   ├── services/
│   │   ├── workflow_service.py
│   │   ├── execution_service.py
│   │   └── approval_service.py
│   │
│   └── core/
│       ├── config.py
│       ├── exceptions.py
│       └── logging.py
│
├── tests/
│   ├── test_workflow.py
│   ├── test_dag.py
│   ├── test_execution.py
│   ├── test_approvals.py
│   ├── test_tools.py
│   └── test_recovery.py
│
├── docs/
│   ├── architecture.md
│   ├── database_design.md
│   └── api_documentation.md
│
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
└── run.py
```

This is the proposed logical structure. Actual files and modules may be adjusted during implementation without changing the architectural responsibilities.

---

# 15. Development Roadmap

The project is planned for five working days.

| Day | Main Milestone | Expected Outcome |
|---|---|---|
| Day 1 | Architecture and Foundation | Project structure, database schema, API foundation and workflow definitions |
| Day 2 | Core Development | LLM planning, DAG generation, dependency resolution and database layer |
| Day 3 | Agent and Execution | Workflow orchestration, business tools and approval integration |
| Day 4 | Reliability and Integration | State persistence, retry, recovery and module integration |
| Day 5 | Testing and Delivery | End-to-end validation, debugging, documentation and demonstration |

---

# 16. Testing Strategy

Testing is performed at multiple levels.

### Unit Testing

Test individual components:

- Workflow parser.
- DAG builder.
- Dependency resolver.
- Tool registry.
- Task executor.
- Approval manager.
- State manager.
- Retry manager.

### Integration Testing

Test interactions between:

- FastAPI and workflow services.
- LLM planning and DAG generation.
- DAG and execution engine.
- Execution engine and business tools.
- Approval manager and orchestrator.
- State manager and PostgreSQL.

### End-to-End Testing

**Scenario 1: Successful Employee Onboarding**

All tasks execute successfully.

**Scenario 2: Approval Required**

Workflow pauses and resumes after manager approval.

**Scenario 3: Approval Rejected**

Workflow follows the configured rejection policy.

**Scenario 4: Business Tool Failure**

A failed operation is retried according to the retry policy.

**Scenario 5: Server Restart**

A running workflow resumes from its persisted state without unnecessarily repeating completed operations.

**Scenario 6: Duplicate Execution**

The same critical operation is not accidentally executed twice.

---

# 17. Security and Reliability Considerations

The system must follow these principles:

- Validate all user requests.
- Validate all LLM-generated workflow definitions.
- Use controlled tool registration.
- Restrict sensitive tool operations.
- Implement authentication and authorization.
- Protect API credentials using environment variables.
- Never expose secrets in execution logs.
- Use database transactions for critical updates.
- Implement idempotency for critical business operations.
- Record approval decisions and audit events.
- Prevent unauthorized workflow execution.
- Apply appropriate retry limits and timeouts.

---

# 18. Team Structure and Responsibilities

The project has four members.

| Team Member | Primary Responsibility | Total Available Hours |
|---|---|---:|
| Deepak | Database (PostgreSQL), AI Planning and Workflow Orchestrator | 40 |
| Ravi | FastAPI Backend, Execution Agent and Business Tools | 40 |
| Garima | Approval Agent (Human-in-the-Loop), DAG Engine, State and Retry | 40 |
| Himanshu | Testing and End-to-End Validation | 10 |
| **Total** | | **130** |

Primary ownership does not restrict cross-functional contributions. All members can collaborate across modules according to availability and task dependencies.

---

# 19. Future Enhancements

Potential extensions beyond the initial implementation:

- Finance and accounting automation.
- CRM integrations.
- Real email service integration.
- Enterprise HR integrations.
- Multiple business departments.
- Advanced role-based access control.
- Workflow templates.
- Visual workflow builder.
- Multi-agent collaboration.
- Real-time execution monitoring.
- Advanced analytics and reporting.
- Multi-tenant business environments.
- Scheduled and event-triggered workflows.
- Human approval escalation.
- Advanced workflow versioning.

---

# 20. Expected Project Outcome

The final deliverable will be an autonomous business workflow automation platform capable of:

1. Understanding natural-language business requirements.
2. Generating structured workflow definitions.
3. Creating and validating DAG-based task dependencies.
4. Executing business operations through registered tools.
5. Supporting human approval checkpoints.
6. Maintaining persistent workflow state.
7. Handling failures and retries.
8. Preventing duplicate critical operations.
9. Maintaining execution history and audit logs.
10. Demonstrating complete HR onboarding automation.

The objective is not simply to build an AI chatbot that suggests business actions.

It is to build an intelligent system that can plan, execute, monitor and recover real business workflows through a controlled and reliable architecture.

---

## Project Philosophy

**"From Natural Language to Autonomous Business Execution."**

AI provides the intelligence.  
The workflow engine provides control.  
The database provides persistence.  
Business tools provide execution.  
Human approval provides accountability.

