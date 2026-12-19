from datetime import datetime, timezone
from typing import Optional
import json, re, uuid
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .agent_engine import run_agent_pipeline
from sqlalchemy import create_engine, Column, String, Integer, Float, DateTime, Text
from sqlalchemy.orm import declarative_base, sessionmaker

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

class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    workflow_id = Column(String, nullable=False)
    action = Column(String, nullable=False)
    actor = Column(String, nullable=False)
    detail = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

Base.metadata.create_all(engine)
app = FastAPI(title="FlowPilot AI", version="1.0.0", description="Governed business workflow automation MVP")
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
    reasons=[]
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
    return {"id":w.id,"title":w.title,"department":w.department,"item":w.item,"quantity":w.quantity,"budget":w.budget,"status":w.status,"policy_status":w.policy_status,"policy_reason":w.policy_reason,"created_at":iso_utc(w.created_at)}

@app.get("/api/health")
def health(): return {"status":"ok","service":"FlowPilot AI"}
@app.get("/api/overview")
def overview():
    db=SessionLocal()
    try:
        rows=db.query(Workflow).all()
        return {"total":len(rows),"pending":sum(x.status=="PENDING_APPROVAL" for x in rows),"approved":sum(x.status=="APPROVED" for x in rows),"executed":sum(x.status=="EXECUTED" for x in rows),"rejected":sum(x.status=="REJECTED" for x in rows),"total_budget":sum(x.budget for x in rows)}
    finally: db.close()
@app.post("/api/agents/analyze")
def analyze_agents(payload: RequestIn):
    result = run_agent_pipeline(payload.text, evaluate_policy)
    if result["extraction"]["budget"] <= 0:
        raise HTTPException(422, "Please include a clear budget, for example INR 750000.")
    return result

@app.post("/api/requests")
def create_request(payload: RequestIn):
    agent_run = run_agent_pipeline(payload.text, evaluate_policy)
    data = agent_run["extraction"]
    if data["budget"] <= 0:
        raise HTTPException(422, "Please include a clear budget, for example INR 750000.")
    policy_status = agent_run["policy"]["status"]
    reason = agent_run["policy"]["reason"]
    db=SessionLocal()
    try:
        w=Workflow(title=f"{data['quantity']} × {data['item']}",department=data["department"],item=data["item"],quantity=data["quantity"],budget=data["budget"],status="PENDING_APPROVAL",policy_status=policy_status,policy_reason=reason)
        db.add(w); db.flush()
        audit(db,w.id,"REQUEST_CREATED","Request parser",payload.text)
        audit(db,w.id,"POLICY_EVALUATED","Policy engine",reason)
        db.commit(); db.refresh(w)
        return {"workflow":serialize(w),"extraction":data,"policy":{"status":policy_status,"reason":reason},"agent_run":agent_run}
    finally: db.close()
@app.get("/api/workflows")
def list_workflows():
    db=SessionLocal()
    try: return [serialize(x) for x in db.query(Workflow).order_by(Workflow.created_at.desc()).all()]
    finally: db.close()
@app.get("/api/workflows/{workflow_id}")
def get_workflow(workflow_id:str):
    db=SessionLocal()
    try:
        w=db.get(Workflow,workflow_id)
        if not w: raise HTTPException(404,"Workflow not found")
        events=db.query(AuditEvent).filter_by(workflow_id=workflow_id).order_by(AuditEvent.created_at).all()
        return {"workflow":serialize(w),"audit":[{"action":e.action,"actor":e.actor,"detail":e.detail,"created_at":iso_utc(e.created_at)} for e in events]}
    finally: db.close()
@app.post("/api/workflows/{workflow_id}/approve")
def approve(workflow_id:str, decision:DecisionIn):
    db=SessionLocal()
    try:
        w=db.get(Workflow,workflow_id)
        if not w: raise HTTPException(404,"Workflow not found")
        if w.status!="PENDING_APPROVAL": raise HTTPException(409,f"Cannot approve workflow in state {w.status}")
        w.status="APPROVED"; w.updated_at=datetime.now(timezone.utc)
        audit(db,w.id,"HUMAN_APPROVED",decision.actor,decision.note or "Human approval recorded.")
        db.commit(); db.refresh(w); return serialize(w)
    finally: db.close()
@app.post("/api/workflows/{workflow_id}/reject")
def reject(workflow_id:str, decision:DecisionIn):
    db=SessionLocal()
    try:
        w=db.get(Workflow,workflow_id)
        if not w: raise HTTPException(404,"Workflow not found")
        if w.status!="PENDING_APPROVAL": raise HTTPException(409,f"Cannot reject workflow in state {w.status}")
        w.status="REJECTED"; w.updated_at=datetime.now(timezone.utc)
        audit(db,w.id,"HUMAN_REJECTED",decision.actor,decision.note or "Human rejection recorded.")
        db.commit(); db.refresh(w); return serialize(w)
    finally: db.close()
@app.post("/api/workflows/{workflow_id}/execute")
def execute(workflow_id:str):
    db=SessionLocal()
    try:
        w=db.get(Workflow,workflow_id)
        if not w: raise HTTPException(404,"Workflow not found")
        if w.status!="APPROVED": raise HTTPException(409,"Human approval is required before simulated execution.")
        w.status="EXECUTED"; w.updated_at=datetime.now(timezone.utc)
        audit(db,w.id,"SIMULATED_EXECUTION","Execution engine","Demo purchase order generated; no real order was placed.")
        db.commit(); db.refresh(w)
        return {"workflow":serialize(w),"purchase_order":{"reference":"FP-"+w.id[:8].upper(),"status":"SIMULATED","message":"Demo execution complete. No external purchase was made."}}
    finally: db.close()
@app.get("/api/audit")
def audit_log():
    db=SessionLocal()
    try:
        rows=db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(100).all()
        return [{"id":e.id,"workflow_id":e.workflow_id,"action":e.action,"actor":e.actor,"detail":e.detail,"created_at":e.created_at.isoformat()} for e in rows]
    finally: db.close()
