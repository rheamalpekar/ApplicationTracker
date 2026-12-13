import os, json, time, uuid
from pathlib import Path
from datetime import datetime, timezone
from fastapi import FastAPI, Request, Response, Depends, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import insert,select,update
from ledger import Store, applications, clean_record, duplicates, STATUSES, export_csv
from src import telemetry as t
from src.schema import legacy
from src.extractor import MAX_POSTING_CHARS, extract
from src.gap import analyze

url=os.getenv("DATABASE_URL","sqlite:///ledger.db").replace("postgres://","postgresql+psycopg://").replace("postgresql://","postgresql+psycopg://")
store=Store(url)
from src.tracing import configure
configure()
app=FastAPI(title="Application Ledger")
class Credentials(BaseModel):
    email:str=Field(max_length=254)
    password:str=Field(min_length=12,max_length=128)
class Posting(BaseModel):
    raw_text:str=Field(min_length=1,max_length=500000)
class SaveDraft(BaseModel):
    values:dict
    allow_duplicate:bool=False
class Status(BaseModel):
    status:str
    revision:int
class Event(BaseModel):
    event:str
class Gap(BaseModel):
    resume:str=Field(max_length=60000)
class AgentInput(Posting):
    resume:str=Field(max_length=60000)

@app.middleware("http")
async def security(request, call_next):
    if request.method not in ("GET","HEAD","OPTIONS") and request.url.path.startswith("/api/"):
        if request.headers.get("x-ledger-request")!="1":
            return JSONResponse({"detail":"Missing request guard"},403)
        origin=request.headers.get("origin")
        if origin and origin.rstrip("/")!=str(request.base_url).rstrip("/") and origin!=os.getenv("PUBLIC_ORIGIN"):
            return JSONResponse({"detail":"Origin rejected"},403)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="same-origin"
    response.headers["Cache-Control"]="no-store"
    return response

@app.exception_handler(ValueError)
async def value_error(request,exc):
    return JSONResponse({"detail":str(exc)},400)
@app.exception_handler(PermissionError)
async def permission_error(request,exc):
    return JSONResponse({"detail":str(exc)},401)
def auth(request:Request):
    token=request.cookies.get("session","")
    return token,t.owner(store,token)
@app.get("/api/health")
def health():
    with store.engine.connect() as c: c.execute(select(1))
    return {"status":"ok"}
@app.post("/api/register")
def register(data:Credentials):
    store.register(data.email,data.password)
    return {"ok":True}
@app.post("/api/login")
def login(data:Credentials,response:Response):
    token=store.login(data.email,data.password)
    response.set_cookie("session",token,httponly=True,secure=os.getenv("COOKIE_SECURE","true")=="true",samesite="strict",max_age=28800)
    return {"ok":True}
@app.post("/api/logout")
def logout(response:Response,user=Depends(auth)):
    store.logout(user[0]);response.delete_cookie("session")
    return {"ok":True}
@app.get("/api/applications")
def listing(user=Depends(auth)):
    return store.list(user[0])
@app.post("/api/applications")
def manual(data:SaveDraft,user=Depends(auth)):
    return {"id":store.save(user[0],data.values,allow_duplicate=data.allow_duplicate)}
class EditApplication(SaveDraft):
    revision:int
@app.put("/api/applications/{ident}")
def edit_application(ident:str,data:EditApplication,user=Depends(auth)):
    return {"id":store.save(user[0],data.values,ident,data.revision,data.allow_duplicate)}
@app.delete("/api/applications/{ident}")
def remove_application(ident:str,user=Depends(auth)):
    store.remove(user[0],ident)
    return {"ok":True}
@app.get("/api/export")
def export(user=Depends(auth)):
    return Response(export_csv(store.list(user[0])),media_type="text/csv",
        headers={"Content-Disposition":'attachment; filename="applications.csv"'})
@app.patch("/api/applications/{ident}/status")
def status(ident:str,data:Status,user=Depends(auth)):
    records=store.list(user[0])
    item=next((x for x in records if x["id"]==ident),None)
    if not item: raise HTTPException(404,"Application unavailable")
    item["status"]=data.status
    store.save(user[0],item,ident,data.revision,True)
    return {"ok":True}

def make_draft(raw,uid):
    t.reserve(store,uid)
    result=extract(raw,log=lambda run:t.log_run(store,uid,run))
    result["id"]=t.new_draft(store,uid,raw,result["fields"])
    result["values"]=legacy(result["fields"])
    return result
@app.post("/api/extract")
def extraction(data:Posting,user=Depends(auth)):
    return make_draft(data.raw_text,user[1])
@app.post("/api/drafts/{ident}/regenerate")
def regenerate(ident:str,user=Depends(auth)):
    with store.engine.connect() as c: row=t.get_draft(c,user[1],ident)
    result=make_draft(row["raw_text"],user[1])
    t.event(store,user[1],ident,"regenerate")
    return result
@app.post("/api/drafts/{ident}/events")
def event(ident:str,data:Event,user=Depends(auth)):
    t.event(store,user[1],ident,data.event)
    return {"ok":True}
@app.post("/api/drafts/{ident}/save")
def save(ident:str,data:SaveDraft,user=Depends(auth)):
    return t.approve(store,user,ident,data.values,data.allow_duplicate)

@app.post("/api/drafts/{ident}/gap")
def gap(ident:str,data:Gap,user=Depends(auth)):
    with store.engine.connect() as c: row=t.get_draft(c,user[1],ident)
    return analyze(data.resume,json.loads(row["ai_json"]))
@app.get("/api/insights")
def insights(user=Depends(auth)):
    with store.engine.connect() as c:
        edit_rows=c.execute(select(t.edits).where(t.edits.c.user_id==user[1])).mappings().all()
        event_rows=c.execute(select(t.events).where(t.events.c.user_id==user[1])).mappings().all()
        run_rows=c.execute(select(t.runs).where(t.runs.c.user_id==user[1])).mappings().all()
        draft_rows=c.execute(select(t.drafts).where(t.drafts.c.user_id==user[1])).mappings().all()
    rates={}
    for row in edit_rows: rates.setdefault(row["field_name"],[]).append(row["was_edited"])
    return {"field_edit_rates":{k:sum(v)/len(v) for k,v in rates.items()},
        "events":{name:sum(r["event"]==name for r in event_rows) for name in ("abandon","regenerate","review_open")},
        "stale_reviews_24h":sum(r["state"]=="review" and r["created"]<time.time()-86400 for r in draft_rows),
        "runs":[{k:r[k] for k in ("model_used","escalated","latency_ms","estimated_cost_usd")} for r in run_rows],
        "review_ms":list({r["draft_id"]:r["review_ms"] for r in edit_rows}.values())}
@app.post("/api/agent")
def agent(data:AgentInput,user=Depends(auth)):
    from src.agent import run_agent,gemini_decider
    state={}
    def first():
        state["draft"]=make_draft(data.raw_text,user[1])
        return {"draft_id":state["draft"]["id"],"health_score":state["draft"]["health_score"]}
    def second():
        if "draft" not in state: raise ValueError("Extract first")
        state["gap"]=analyze(data.resume,state["draft"]["fields"])
        return state["gap"]
    t.reserve(store,user[1])
    result=run_agent(gemini_decider,{"extract":first,"gap_analysis":second})
    return dict(result,**state)

static=Path(__file__).resolve().parents[1]/"frontend"/"dist"
if static.exists():
    app.mount("/",StaticFiles(directory=static,html=True),name="frontend")
