\# Contributing to BUSINESS-WORKFLOW-AUTOMATION-AGENT



Thank you for your interest in contributing to \*\*BUSINESS-WORKFLOW-AUTOMATION-AGENT\*\*!



We welcome contributions from developers who want to improve our autonomous business workflow automation system.



This document explains our development workflow, coding standards, Git branching strategy, and pull request guidelines to maintain consistency and code quality across the project.



\## 1. About the Project



BUSINESS-WORKFLOW-AUTOMATION-AGENT is an AI-powered business workflow automation system designed to understand business requests, plan tasks, resolve dependencies, execute workflows, and manage human approvals.



The system uses:



\- \*\*FastAPI\*\* – Backend API framework.

\- \*\*LLM\*\* – Natural language understanding and task planning.

\- \*\*LangGraph\*\* – Agent orchestration and state-driven execution.

\- \*\*Python Execution Engine\*\* – Custom workflow execution and dependency management.

\- \*\*PostgreSQL\*\* – Workflow persistence and execution state management.

\- \*\*Business Tools\*\* – Simulated HR, Email, and IT operations.

\- \*\*Human-in-the-Loop (HITL)\*\* – Approval and authorization mechanisms.



The architecture is organized around three primary agents:



1\. \*\*Orchestrator Agent\*\* – Coordinates workflow planning and execution.

2\. \*\*Execution Agent\*\* – Handles task execution through registered business tools.

3\. \*\*Approval Agent\*\* – Manages approval requests and human intervention.



Contributors should understand the overall architecture before implementing changes that affect multiple components.



\## 2. Getting Started



\### Prerequisites



Before contributing, make sure you have:



\- Python (version specified by the project configuration).

\- Git.

\- PostgreSQL.

\- An IDE such as VS Code or PyCharm.

\- Access to the required LLM configuration and API credentials.



\### Fork and Clone the Repository



1\. Fork the repository on GitHub.

2\. Clone your fork:



```bash

git clone https://github.com/<your-username>/BUSINESS-WORKFLOW-AUTOMATION-AGENT.git



cd BUSINESS-WORKFLOW-AUTOMATION-AGENT

```



3\. Add the original repository as the upstream remote:



```bash

git remote add upstream https://github.com/DEEPAK21072005/BUSINESS-WORKFLOW-AUTOMATION-AGENT.git

```



4\. Verify your remotes:



```bash

git remote -v

```



\## 3. Development Environment Setup



\### Create a Virtual Environment



Windows PowerShell:



```powershell

python -m venv .venv

.venv\\Scripts\\Activate.ps1

```



Linux/macOS:



```bash

python3 -m venv .venv

source .venv/bin/activate

```



\### Install Dependencies



Install dependencies using the dependency configuration maintained by the project.



If the repository uses `requirements.txt`:



```bash

pip install -r requirements.txt

```



If the repository uses `uv`:



```bash

uv sync

```



\### Environment Configuration



Create a local `.env` file containing the required configuration.



Example:



```env

DATABASE\_URL=

LLM\_API\_KEY=

LLM\_MODEL=

```



Use the actual variable names defined by the project.



\*\*Important:\*\*



\- Never commit `.env` files.

\- Never expose API keys, passwords, or database credentials.

\- Keep `.env.example` updated when introducing new environment variables.

\- Do not hardcode credentials in source code.



\### Running the Application



Run the application using the project's configured FastAPI entry point.



For example:



```bash

uvicorn <module>:app --reload

```



Once running, access the Swagger documentation at:



```text

http://127.0.0.1:8000/docs

```



Replace the module path with the actual application entry point.



\## 4. Project Architecture Guidelines



All contributions must follow the established project architecture.



\### Core Components



| Component | Responsibility |

|---|---|

| FastAPI Backend | Handles API requests and responses |

| Planner | Converts business requests into structured tasks |

| Orchestrator Agent | Coordinates workflow execution |

| Dependency Resolver | Determines task execution order |

| Execution Agent | Executes individual workflow tasks |

| Approval Agent | Handles human approval requirements |

| Workflow Engine | Manages execution state and dependencies |

| Business Tools | Performs HR, Email and IT operations |

| Persistence Layer | Stores workflows, tasks, approvals and logs |

| Recovery Mechanism | Handles failures, retries and execution recovery |



\### Architecture Rules



\- Keep agents modular and independently maintainable.

\- Separate planning from actual task execution.

\- Keep business logic separate from API route handlers.

\- Use the custom Python execution engine for workflow execution.

\- Respect DAG dependencies when scheduling tasks.

\- Maintain execution state consistently.

\- Implement human approval wherever authorization is required.

\- Maintain execution logs for traceability.

\- Handle failures and retries without corrupting workflow state.

\- Ensure that workflow execution can be paused and resumed where supported.



\### Database Guidelines



\- Use PostgreSQL for persistent storage.

\- Follow the approved database schema.

\- Keep database operations inside the designated persistence or repository layer.

\- Use parameterized SQL queries.

\- Maintain transaction safety.

\- Handle database errors appropriately.

\- Update the database schema documentation whenever structural changes are introduced.



\*\*Important architectural restriction:\*\*



SQLAlchemy and ORM-based database access must not be introduced. Database operations should follow the project's custom database access implementation.



\## 5. Branching Strategy



We follow a feature-based Git branching workflow.



| Branch | Purpose |

|---|---|

| `main` | Stable production code |

| `dev` | Development integration branch |

| `feature/\*` | New features |

| `fix/\*` | Bug fixes |

| `docs/\*` | Documentation updates |

| `refactor/\*` | Code restructuring |

| `test/\*` | Testing-related changes |



\*\*Important:\*\* Never push directly to `main` or `dev`.



All contributions must go through feature branches and Pull Requests.



\## 6. Creating a New Branch



Always synchronize your local development branch before starting new work.



```bash

git fetch upstream



git switch dev



git pull upstream dev

```



Create a branch based on the type of contribution.



Feature example:



```bash

git switch -c feature/workflow-execution

```



Bug fix example:



```bash

git switch -c fix/dependency-resolution

```



Documentation example:



```bash

git switch -c docs/update-architecture

```



Keep each branch focused on a single contribution whenever possible.



\## 7. Development Guidelines



Please follow these coding standards:



\- Follow PEP 8 conventions.

\- Use meaningful variable, class, and function names.

\- Write modular and reusable Python code.

\- Maintain separation of responsibilities.

\- Avoid unnecessary dependencies.

\- Add comments and docstrings where necessary.

\- Handle exceptions appropriately.

\- Validate API inputs and outputs.

\- Use appropriate logging instead of unnecessary print statements.

\- Avoid tightly coupling agents with business tools.

\- Write tests for new functionality.

\- Keep existing functionality backward-compatible whenever possible.



\### Agent Development Guidelines



When modifying or introducing agents:



\- Maintain clearly defined agent responsibilities.

\- Avoid duplicating responsibilities across agents.

\- Use structured state management.

\- Keep agent communication and execution flow predictable.

\- Handle unexpected LLM responses.

\- Validate generated workflow plans before execution.

\- Never allow an LLM-generated plan to bypass execution or approval controls.



\### Workflow Execution Guidelines



When implementing workflow functionality:



\- Respect task dependencies.

\- Execute tasks only when their prerequisites are satisfied.

\- Maintain workflow and task execution statuses.

\- Record execution history.

\- Handle failures and retries appropriately.

\- Support approval checkpoints.

\- Ensure safe pause and resume behavior.

\- Avoid executing the same task multiple times unintentionally.



\### Dependency Management



Use the dependency management approach already configured in the repository.



Do not introduce unnecessary packages or manually change dependency versions without updating the corresponding dependency configuration and lockfile.



\## 8. Commit Message Convention



We follow Conventional Commits.



Use the following format:



```text

<type>: <short description>

```



Examples:



```bash

git commit -m "feat: add workflow dependency resolver"



git commit -m "fix: resolve task execution failure"



git commit -m "docs: update workflow architecture"



git commit -m "refactor: improve orchestrator agent"



git commit -m "test: add workflow execution tests"



git commit -m "chore: update project dependencies"

```



Common commit types:



| Type | Purpose |

|---|---|

| `feat` | New functionality |

| `fix` | Bug fixes |

| `docs` | Documentation changes |

| `refactor` | Code improvements |

| `test` | Adding or updating tests |

| `chore` | Maintenance tasks |



Keep commit messages short, descriptive, and meaningful.



\## 9. Testing Your Changes



Before submitting a Pull Request, ensure that your changes work correctly.



Run the project's test suite:



```bash

pytest

```



Or, if the project uses `uv`:



```bash

uv run pytest

```



\### Important Testing Scenarios



Depending on the functionality being modified, test:



\- Successful workflow execution.

\- Invalid workflow requests.

\- Task dependency resolution.

\- Execution ordering.

\- Human approval and rejection.

\- Workflow pause and resume.

\- Tool execution failures.

\- Retry and recovery mechanisms.

\- Database persistence.

\- API validation and error responses.



Ensure that existing tests continue to pass after your changes.



\## 10. Submitting a Pull Request



After completing your changes:



\*\*1. Check your changes\*\*



```bash

git status



git diff

```



\*\*2. Stage and commit\*\*



```bash

git add .



git commit -m "feat: describe your contribution"

```



\*\*3. Push your feature branch\*\*



```bash

git push origin feature/your-feature-name

```



\*\*4. Open a Pull Request on GitHub.\*\*



\*\*5. Select the correct branches:\*\*



\- Base branch: `dev`

\- Compare branch: Your feature branch.



\*\*6. Provide a clear description of your contribution.\*\*



\*\*7. Wait for review and address requested changes.\*\*



Pull Requests must be reviewed before merging into the development branch.



\## 11. Pull Request Guidelines



Every Pull Request should include:



\- A clear and descriptive title.

\- Description of the implemented changes.

\- Reason for the changes.

\- Related issue number, if applicable.

\- Testing details.

\- Screenshots, API responses, or logs when relevant.

\- Updated documentation, if necessary.



\### Pull Request Description Template



```markdown

\## Description



Briefly explain the changes introduced.



\## Changes



\- Added:

\- Modified:

\- Removed:



\## Architecture Impact



Explain whether the changes affect agents,

workflow execution, database schema, or APIs.



\## Related Issue



Closes #<issue-number>



\## Testing



\- \[ ] Unit tests passed.

\- \[ ] Integration tests passed.

\- \[ ] Existing functionality verified.

\- \[ ] Documentation updated where necessary.



\## Additional Notes



Mention any limitations or important implementation details.

```



\## 12. Keeping Your Fork Updated



Before starting new work, synchronize your fork with the original repository.



```bash

git fetch upstream



git switch dev



git merge upstream/dev



git push origin dev

```



Always start new feature branches from the latest development branch.



Avoid force-pushing shared branches.



\## 13. Documentation Guidelines



Project documentation is maintained inside the `docs/` directory.



Contributors should:



\- Update architecture documentation when architectural decisions change.

\- Update database schema documentation when database structures change.

\- Keep workflow documentation consistent with implementation.

\- Document newly introduced agents and tools.

\- Include relevant diagrams when they improve understanding.

\- Use relative paths for documentation assets.



Keep the root directory organized and avoid placing unrelated documentation files directly in the repository root.



\## 14. Reporting Bugs



When reporting a bug:



\- Check whether the issue already exists.

\- Explain the problem clearly.

\- Provide steps to reproduce it.

\- Include expected and actual behavior.

\- Attach relevant error logs or screenshots.

\- Mention the affected component or agent.

\- Include environment details where relevant.



\## 15. Code of Conduct



All contributors are expected to:



\- Be respectful and professional.

\- Communicate constructively.

\- Respect existing architectural decisions.

\- Provide meaningful code reviews.

\- Avoid unnecessary changes outside their assigned scope.

\- Collaborate transparently with other contributors.



We encourage knowledge sharing, constructive feedback, and continuous improvement.



\---



Thank you for contributing to \*\*BUSINESS-WORKFLOW-AUTOMATION-AGENT\*\*!



Every contribution helps us build a more reliable, modular, and intelligent business workflow automation system.

