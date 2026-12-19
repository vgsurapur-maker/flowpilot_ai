# Backend

FastAPI API with SQLite persistence. Start from this directory:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs for interactive API documentation. The policy engine is deterministic and approval is always a human action. Execution is simulated.
