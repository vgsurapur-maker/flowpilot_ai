# FlowPilot AI

**Governed Business Workflow Intelligence Platform**

FlowPilot converts natural-language procurement requests into governed, traceable workflows using Gemini-assisted understanding, deterministic policy checks, human approvals, simulated execution, analytics and audit history.

> **Hackathon safety boundary:** All purchasing actions are simulated. FlowPilot does not place real orders, contact vendors, or move money.

## Features

- Gemini-assisted request extraction, planning, risk identification and recommendations.
- Live Gemini connectivity check in the dashboard, with deterministic fallback if unavailable.
- AI analysis saved with each workflow and visible in the workflow inspector.
- Deterministic policy engine; AI cannot override policy, approve, or execute.
- Duplicate-submission protection for identical pending requests within a 10-minute window.
- Human approval and rejection queue with audit events.
- Simulated purchase-order generation and downloadable PDF demo artifact.
- Analytics by department, workflow status, average budget and total budget.
- Workspace audit register and workflow-level timeline.
- SQLite database with automatic additive migration for new workflow metadata.

## Stack

- Frontend: React + Vite
- Backend: Python + FastAPI
- Database: SQLite + SQLAlchemy
- AI: Google Gemini (google-genai)
- PDF: ReportLab
- Tests: pytest

## Run locally

### Backend (PowerShell)

~~~powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend/.env and set GEMINI_API_KEY locally.
uvicorn app.main:app --reload --port 8000
~~~

### Frontend (second terminal)

~~~powershell
cd frontend
npm install
npm run dev
~~~

Open http://localhost:5173. API docs: http://localhost:8000/docs.

## Gemini configuration

Set GEMINI_API_KEY in backend/.env (never in frontend code or GitHub). The dashboard calls /api/agents/health to test a real Gemini response. The AI provider used for each workflow is shown in the saved analysis report. If Gemini is not configured or unavailable, deterministic fallback keeps the demo functional.

## Demo scenario

Submit:

~~~text
I need 15 laptops for the development department with a budget of INR 750000.
~~~

1. Show the Gemini connectivity indicator and generated AI analysis.
2. Open the workflow inspector and explain extracted fields, plan and risks.
3. Explain that the deterministic policy engine requires finance approval above ₹5,00,000.
4. Open Approvals and approve as the human reviewer.
5. Generate the simulated purchase order and download its PDF.
6. Show analytics and the audit timeline.
7. Submit the same request again within the duplicate-protection window and show that the existing pending workflow is returned instead of creating a duplicate.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Backend health |
| GET | /api/agents/health | Live Gemini connectivity test |
| POST | /api/agents/analyze | Analyze request without creating workflow |
| POST | /api/requests | Analyze and create governed workflow |
| GET | /api/overview | Dashboard summary |
| GET | /api/analytics | Department and status analytics |
| GET | /api/workflows | Workflow register |
| GET | /api/workflows/{id} | Workflow and audit details |
| POST | /api/workflows/{id}/approve | Human approval |
| POST | /api/workflows/{id}/reject | Human rejection |
| POST | /api/workflows/{id}/execute | Simulated execution after approval |
| GET | /api/workflows/{id}/purchase-order | Download simulated PO PDF |
| GET | /api/audit | Workspace audit history |

## Governance and limitations

Gemini output is advisory and treated as untrusted input. Backend policy rules are authoritative. Approval is a separate human action. Execution is simulation-only. Vendor prices, availability, quotations and savings are not fabricated. For production use, add authentication, role-based access control, rate limiting, managed secrets, monitoring and a production database.

## Team

Add the actual team members and roles before submission.

## License

MIT. See LICENSE.
