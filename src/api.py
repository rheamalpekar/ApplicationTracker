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
