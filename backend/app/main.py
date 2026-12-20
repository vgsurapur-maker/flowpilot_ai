from datetime import datetime, timezone, timedelta
from typing import Optional
from io import BytesIO
import hashlib, json, re, uuid
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, String, Integer, Float, DateTime, Text, inspect
from sqlalchemy.orm import declarative_base, sessionmaker
from .agent_engine import run_agent_pipeline, test_gemini_connection

engine = create_engine("sqlite:///./flowpilot.db", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class Workflow(Base):
    __tablename__ = "workflows"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String, nullable=False)
    department = Column(String, nullable=False)
    item = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    budget = Column(Float, nullable=False)
    status = Column(String, default="PENDING_APPROVAL")
    policy_status = Column(String, default="REVIEW")
    policy_reason = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    agent_report = Column(Text, nullable=True)
    request_hash = Column(String(64), nullable=True, index=True)

class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    workflow_id = Column(String, nullable=False)
    action = Column(String, nullable=False)
    actor = Column(String, nullable=False)
    detail = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

Base.metadata.create_all(engine)
with engine.begin() as connection:
    columns = {c["name"] for c in inspect(engine).get_columns("workflows")}
    if "agent_report" not in columns:
        connection.exec_driver_sql("ALTER TABLE workflows ADD COLUMN agent_report TEXT")
    if "request_hash" not in columns:
        connection.exec_driver_sql("ALTER TABLE workflows ADD COLUMN request_hash VARCHAR(64)")
    connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_workflows_request_hash ON workflows (request_hash)")

app = FastAPI(title="FlowPilot AI", version="2.0.0", description="Governed business workflow intelligence")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class RequestIn(BaseModel):
    text: str = Field(min_length=8, max_length=2000)

class DecisionIn(BaseModel):
    actor: str = Field(default="Human reviewer", min_length=2, max_length=80)
    note: Optional[str] = Field(default="", max_length=500)

def parse_request(text: str):
    qty_match = re.search(r"\b(\d+)\s*(?:x\s*)?(?:laptops?|computers?|monitors?|chairs?|desks?|phones?)\b", text, re.I)
    money_match = re.search(r"(?:₹|INR\s*)\s*([\d,]+)|\b(?:budget(?:\s+of)?\s*)?(\d[\d,]{2,})\s*(?:INR|rupees?)\b", text, re.I)
    qty = int(qty_match.group(1)) if qty_match else 1
    item = qty_match.group(0).replace(str(qty), "").strip() if qty_match else "business supplies"
    amount_text = next((g for g in money_match.groups() if g), None) if money_match else None
    budget = float(amount_text.replace(",", "")) if amount_text else 0.0
    dept_match = re.search(r"\b(?:for|to)\s+(?:the\s+)?([a-z][a-z &-]{1,35}?)(?:\s+department|\s+team|\s+with\s+a\s+budget|$)", text, re.I)
    department = dept_match.group(1).strip().title() if dept_match else "General"
    if not budget:
        raise ValueError("Please include a budget, for example INR 750000.")
    return {"quantity": qty, "item": item or "items", "budget": budget, "department": department}

def evaluate_policy(data):
    reasons = []
    if data["budget"] <= 0: reasons.append("Budget must be greater than zero.")
    if data["budget"] > 1000000: reasons.append("Budget exceeds the ₹10,00,000 standard approval limit.")
    if data["quantity"] > 100: reasons.append("Large quantity requires additional procurement review.")
    if data["budget"] > 500000: reasons.append("Budget above ₹5,00,000 requires human finance approval.")
    if not reasons: reasons.append("Within standard demo limits; human confirmation is still required.")
    return ("REVIEW" if data["budget"] > 500000 or data["quantity"] > 100 else "STANDARD", " ".join(reasons))

def audit(db, workflow_id, action, actor, detail=""):
    db.add(AuditEvent(workflow_id=workflow_id, action=action, actor=actor, detail=detail))

def iso_utc(value):
    if value is None: return None
    if value.tzinfo is None: value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

def serialize(w):
    return {"id": w.id, "title": w.title, "department": w.department, "item": w.item,
            "quantity": w.quantity, "budget": w.budget, "status": w.status,
            "policy_status": w.policy_status, "policy_reason": w.policy_reason,
            "created_at": iso_utc(w.created_at),
            "agent_report": json.loads(w.agent_report) if w.agent_report else None,
            "purchase_order_reference": "FP-" + w.id[:8].upper() if w.status == "EXECUTED" else None}

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "FlowPilot AI", "version": "2.0.0"}

@app.get("/api/agents/health")
def agents_health():
    return test_gemini_connection()

@app.get("/api/overview")
def overview():
    db = SessionLocal()
    try:
        rows = db.query(Workflow).all()
        return {"total": len(rows), "pending": sum(x.status == "PENDING_APPROVAL" for x in rows),
                "approved": sum(x.status == "APPROVED" for x in rows), "executed": sum(x.status == "EXECUTED" for x in rows),
                "rejected": sum(x.status == "REJECTED" for x in rows), "total_budget": sum(x.budget for x in rows)}
    finally: db.close()

@app.get("/api/analytics")
def analytics():
    db = SessionLocal()
    try:
        rows = db.query(Workflow).all()
        departments = {}
        for row in rows: departments[row.department] = departments.get(row.department, 0) + row.budget
        return {"by_department": [{"department": k, "budget": v} for k, v in sorted(departments.items())],
                "by_status": {"pending": sum(x.status == "PENDING_APPROVAL" for x in rows),
                              "approved": sum(x.status == "APPROVED" for x in rows),
                              "executed": sum(x.status == "EXECUTED" for x in rows),
                              "rejected": sum(x.status == "REJECTED" for x in rows)},
                "average_budget": sum(x.budget for x in rows) / len(rows) if rows else 0,
                "total_budget": sum(x.budget for x in rows)}
    finally: db.close()

@app.post("/api/agents/analyze")
def analyze_agents(payload: RequestIn):
    result = run_agent_pipeline(payload.text, evaluate_policy)
    if result["extraction"]["budget"] <= 0: raise HTTPException(422, "Please include a clear budget, for example INR 750000.")
    return result

@app.post("/api/requests")
def create_request(payload: RequestIn):
    request_hash = hashlib.sha256(" ".join(payload.text.lower().split()).encode("utf-8")).hexdigest()
    db = SessionLocal()
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
        duplicate = db.query(Workflow).filter(Workflow.request_hash == request_hash,
            Workflow.status == "PENDING_APPROVAL", Workflow.created_at >= cutoff.replace(tzinfo=None)
        ).order_by(Workflow.created_at.desc()).first()
        if duplicate:
            existing_report = json.loads(duplicate.agent_report) if duplicate.agent_report else run_agent_pipeline(payload.text, evaluate_policy)
            return {"workflow": serialize(duplicate), "extraction": existing_report["extraction"],
                    "policy": {"status": duplicate.policy_status, "reason": duplicate.policy_reason},
                    "agent_run": existing_report, "duplicate": True,
                    "message": "This request is already in the approval queue. Existing workflow returned; no duplicate was created."}
    finally:
        db.close()

    agent_run = run_agent_pipeline(payload.text, evaluate_policy)
    data = agent_run["extraction"]
    if data["budget"] <= 0: raise HTTPException(422, "Please include a clear budget, for example INR 750000.")
    db = SessionLocal()
    try:
        # Recheck inside the write transaction to reduce duplicate creation on rapid concurrent submissions.
        duplicate = db.query(Workflow).filter(Workflow.request_hash == request_hash,
            Workflow.status == "PENDING_APPROVAL", Workflow.created_at >= cutoff.replace(tzinfo=None)
        ).order_by(Workflow.created_at.desc()).first()
        if duplicate:
            report = json.loads(duplicate.agent_report) if duplicate.agent_report else agent_run
            return {"workflow": serialize(duplicate), "extraction": report["extraction"],
                    "policy": {"status": duplicate.policy_status, "reason": duplicate.policy_reason},
                    "agent_run": report, "duplicate": True, "message": "Duplicate submission blocked; existing workflow returned."}
        status, reason = agent_run["policy"]["status"], agent_run["policy"]["reason"]
        w = Workflow(title=f"{data['quantity']} × {data['item']}", department=data["department"], item=data["item"],
            quantity=data["quantity"], budget=data["budget"], status="PENDING_APPROVAL",
            policy_status=status, policy_reason=reason, agent_report=json.dumps(agent_run), request_hash=request_hash)
        db.add(w); db.flush()
        audit(db, w.id, "REQUEST_CREATED", "FlowPilot intake", payload.text)
        audit(db, w.id, "AI_ANALYSIS_COMPLETED", agent_run["provider"], "AI analysis attached to workflow.")
        audit(db, w.id, "POLICY_EVALUATED", "Policy engine", reason)
        db.commit(); db.refresh(w)
        return {"workflow": serialize(w), "extraction": data, "policy": {"status": status, "reason": reason},
                "agent_run": agent_run, "duplicate": False}
    finally: db.close()

@app.get("/api/workflows")
def list_workflows():
    db = SessionLocal()
    try: return [serialize(x) for x in db.query(Workflow).order_by(Workflow.created_at.desc()).all()]
    finally: db.close()

@app.get("/api/workflows/{workflow_id}")
def get_workflow(workflow_id: str):
    db = SessionLocal()
    try:
        w = db.get(Workflow, workflow_id)
        if not w: raise HTTPException(404, "Workflow not found")
        events = db.query(AuditEvent).filter_by(workflow_id=workflow_id).order_by(AuditEvent.created_at).all()
        return {"workflow": serialize(w), "audit": [{"action": e.action, "actor": e.actor, "detail": e.detail, "created_at": iso_utc(e.created_at)} for e in events]}
    finally: db.close()

@app.post("/api/workflows/{workflow_id}/approve")
def approve(workflow_id: str, decision: DecisionIn):
    db = SessionLocal()
    try:
        w = db.get(Workflow, workflow_id)
        if not w: raise HTTPException(404, "Workflow not found")
        if w.status != "PENDING_APPROVAL": raise HTTPException(409, f"Cannot approve workflow in state {w.status}")
        w.status = "APPROVED"; w.updated_at = datetime.now(timezone.utc)
        audit(db, w.id, "HUMAN_APPROVED", decision.actor, decision.note or "Human approval recorded.")
        db.commit(); db.refresh(w); return serialize(w)
    finally: db.close()

@app.post("/api/workflows/{workflow_id}/reject")
def reject(workflow_id: str, decision: DecisionIn):
    db = SessionLocal()
    try:
        w = db.get(Workflow, workflow_id)
        if not w: raise HTTPException(404, "Workflow not found")
        if w.status != "PENDING_APPROVAL": raise HTTPException(409, f"Cannot reject workflow in state {w.status}")
        w.status = "REJECTED"; w.updated_at = datetime.now(timezone.utc)
        audit(db, w.id, "HUMAN_REJECTED", decision.actor, decision.note or "Human rejection recorded.")
        db.commit(); db.refresh(w); return serialize(w)
    finally: db.close()

@app.post("/api/workflows/{workflow_id}/execute")
def execute(workflow_id: str):
    db = SessionLocal()
    try:
        w = db.get(Workflow, workflow_id)
        if not w: raise HTTPException(404, "Workflow not found")
        if w.status != "APPROVED": raise HTTPException(409, "Human approval is required before simulated execution.")
        w.status = "EXECUTED"; w.updated_at = datetime.now(timezone.utc)
        audit(db, w.id, "SIMULATED_EXECUTION", "Execution engine", "Demo purchase order generated; no real order was placed.")
        db.commit(); db.refresh(w)
        return {"workflow": serialize(w), "purchase_order": {"reference": "FP-" + w.id[:8].upper(),
                "status": "SIMULATED", "message": "Demo purchase order generated. No external purchase was made."}}
    finally: db.close()

@app.get("/api/workflows/{workflow_id}/purchase-order")
def download_purchase_order(workflow_id: str):
    db = SessionLocal()
    try:
        w = db.get(Workflow, workflow_id)
        if not w: raise HTTPException(404, "Workflow not found")
        if w.status != "EXECUTED": raise HTTPException(409, "A purchase order is available only after simulated execution.")
        events = db.query(AuditEvent).filter_by(workflow_id=workflow_id).order_by(AuditEvent.created_at).all()
        from xml.sax.saxutils import escape
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=22*mm, leftMargin=22*mm, topMargin=20*mm, bottomMargin=20*mm)
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(name="SubtleFP", parent=styles["Normal"], textColor=colors.HexColor("#526078"), leading=16))
        story = [Paragraph("FLOWPILOT AI", styles["Title"]), Paragraph("SIMULATED PURCHASE ORDER · HACKATHON DEMO", styles["Heading2"]),
                 Spacer(1, 8*mm), Paragraph("Reference: FP-" + w.id[:8].upper(), styles["Normal"]),
                 Paragraph("Status: SIMULATED — NO REAL PURCHASE WAS MADE", styles["SubtleFP"]), Spacer(1, 8*mm)]
        rows = [["Department", escape(w.department)], ["Requested item", escape(w.item)], ["Quantity", str(w.quantity)],
                ["Requested budget", "INR {:,.0f}".format(w.budget)], ["Policy result", w.policy_status],
                ["Workflow status", w.status], ["Created (UTC)", iso_utc(w.created_at) or ""]]
        table = Table(rows, colWidths=[48*mm, 105*mm])
        table.setStyle(TableStyle([("BACKGROUND", (0,0), (0,-1), colors.HexColor("#edf1fa")),
            ("TEXTCOLOR", (0,0), (-1,-1), colors.HexColor("#1d2940")), ("GRID", (0,0), (-1,-1), .5, colors.HexColor("#d8deea")),
            ("FONTNAME", (0,0), (0,-1), "Helvetica-Bold"), ("PADDING", (0,0), (-1,-1), 9), ("VALIGN", (0,0), (-1,-1), "TOP")]))
        story.extend([table, Spacer(1, 8*mm), Paragraph("Policy rationale", styles["Heading3"]),
                      Paragraph(escape(w.policy_reason or "").replace("₹", "INR "), styles["BodyText"]),
                      Spacer(1, 6*mm), Paragraph("Approval and audit record", styles["Heading3"])])
        for event in events:
            event_detail = (event.detail or "").replace("₹", "INR ")
            story.extend([Paragraph(escape("{} · {} · {}".format(event.action.replace("_", " "), event.actor, event_detail)), styles["SubtleFP"]), Spacer(1, 2*mm)])
        story.extend([Spacer(1, 8*mm), Paragraph("Demonstration artifact only. This is not a vendor order, invoice, or commitment to purchase.", styles["SubtleFP"])])
        doc.build(story); buffer.seek(0)
        filename = "FlowPilot-PO-FP-{}.pdf".format(w.id[:8].upper())
        return StreamingResponse(buffer, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    finally: db.close()

@app.get("/api/audit")
def audit_log():
    db = SessionLocal()
    try:
        rows = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(200).all()
        return [{"id": e.id, "workflow_id": e.workflow_id, "action": e.action, "actor": e.actor,
                 "detail": e.detail, "created_at": iso_utc(e.created_at)} for e in rows]
    finally: db.close()
