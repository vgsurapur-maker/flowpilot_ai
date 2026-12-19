# FlowPilot AI

**Autonomous Business Workflow Intelligence Platform**

FlowPilot AI turns natural-language business requests into governed, traceable workflows. It combines structured natural-language parsing (deterministic in this MVP) with deterministic policy checks, human approval gates, simulated execution, and an audit trail. A live LLM provider is not yet connected.

> Hackathon MVP: procurement workflow automation. All purchasing actions are simulated; the application does not place real orders or move money.

## Why FlowPilot?

Business requests often arrive as unstructured messages and then move between teams, spreadsheets, email, and approval chains. FlowPilot provides one transparent path from request to decision:

1. Capture a natural-language request.
2. Extract the intent, department, quantity, and budget.
3. Generate a structured workflow.
4. Evaluate deterministic policy rules.
5. Route the request to human approval when required.
6. Simulate execution only after approval.
7. Record every decision and event for auditability.

## Core capabilities

- Natural-language procurement request intake.
- Structured request extraction with a deterministic fallback.
- Policy checks for budget thresholds and required approvals.
- Human-in-the-loop approve/reject flow.
- Simulated purchase-order execution.
- Workflow status tracking and audit events.
- Operational metrics and anomaly flags.
- API documentation through FastAPI's OpenAPI page.

## Architecture

```text
React + Vite dashboard
        |
        v
FastAPI REST API
        |
        +--> Request parser (AI-ready, deterministic fallback)
        +--> Policy engine (deterministic rules)
        +--> Workflow engine
        +--> Approval service
        +--> Simulated execution service
        |
        v
SQLite database + audit events
```

## Tech stack

- Frontend: React, Vite, plain CSS
- Backend: Python, FastAPI, Pydantic, SQLAlchemy
- Database: SQLite for a zero-configuration hackathon demo
- Tests: pytest

## Quick start

### Requirements

- Python 3.10+
- Node.js 18+

### 1. Start the backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Backend: http://localhost:8000  
API docs: http://localhost:8000/docs

### 2. Start the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend: http://localhost:5173

The Vite development server proxies `/api` requests to the backend.

## Demo scenario

Paste this request into the command center:

```text
I need 15 laptops for the development department with a budget of INR 750000.
```

Create the workflow, inspect the policy result, approve it, and run the simulated execution. The audit timeline records the lifecycle.

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Health check |
| GET | `/api/overview` | Dashboard metrics |
| POST | `/api/requests` | Parse and create a request/workflow |
| GET | `/api/workflows` | List workflows |
| GET | `/api/workflows/{id}` | Workflow details |
| POST | `/api/workflows/{id}/approve` | Approve a pending workflow |
| POST | `/api/workflows/{id}/reject` | Reject a pending workflow |
| POST | `/api/workflows/{id}/execute` | Run simulated execution |
| GET | `/api/audit` | Audit events |

## Security and responsible automation

- AI output is advisory; policy enforcement is deterministic backend logic.
- Approval is a separate human action.
- Execution is simulated and cannot make real purchases.
- Never commit API keys, passwords, or production credentials.
- For a real deployment, add authentication, role-based authorization, rate limits, secret management, and a persistent production database.

## Project status

This repository contains a functional hackathon MVP foundation. The request parser is deterministic rather than a live LLM integration. Validate it locally, add screenshots from the running application, and document your team's actual contributions before submission.

## Team

Add your team members and roles here.

## License

MIT. See [LICENSE](LICENSE).
