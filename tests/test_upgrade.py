import json
import pytest
from src.schema import Extraction
from src.verification import verify_quote,verify
from src.extractor import extract,ExtractionFailure
from src.agent import run_agent
from evals.metrics import score_field

def response(source="Acme"):
    return dict(relevant=True,multiple_jobs=False,**{k:dict(value="Acme",evidence_quote="Acme",confidence=.95) for k in
        ("company","role_title","location","deadline","pay","url","visa_sponsorship","qualifications","tech_stack")})
def test_normalized_and_fuzzy_spans():
    assert verify_quote(" ACME\n Engineer ","acme engineer")== (True,1.)
    assert verify_quote("experience building scalable Python services","experience building scalable Pythom services")[0]
    assert not verify_quote("No sponsorship","Yes sponsorship")[0]
    assert not verify_quote("Acme","")[0]
def test_ungrounded_confidence():
    r=verify("other",response())
    assert r["company"]["effective_confidence"]==0 and r["company"]["confidence_label"]=="LOW"
def test_routes_on_low_confidence_and_accounts_for_both_calls(monkeypatch):
    models=("gemini-3.5-flash-lite","gemini-3.8-flash")
    monkeypatch.setenv("TIER1_MODEL",models[0])
    monkeypatch.setenv("TIER2_MODEL",models[1])
    monkeypatch.setenv("MODEL_PRICES_JSON",json.dumps({m:{"input":1,"output":2} for m in models}))
    calls=[]
    def generate(model,source):
        calls.append(model);r=response()
        if len(calls)==1:r["company"]["evidence_quote"]="invented"
        return json.dumps(r),{"input_tokens":100,"output_tokens":50}
    result=extract("Acme",generate=generate)
    assert len(calls)==2 and result["run"]["escalated"]
    assert result["run"]["estimated_cost_usd"]==pytest.approx(.0004)
def test_full_page_over_old_limit_is_sent_intact():
    source = ("irrelevant navigation and footer text " * 5000) + "Acme"
    seen = []
    def generate(model, sent_source):
        seen.append(sent_source)
        return json.dumps(response()), {"input_tokens": 100, "output_tokens": 50}
    result = extract(source, generate=generate)
    assert len(source) > 120000
    assert seen == [source]
    assert result["fields"]["company"]["is_grounded"]


def test_malformed_escalates_and_missing_schema_fails():
    calls=[]
    def generate(m,s):
        calls.append(m)
        return ("{" if len(calls)==1 else json.dumps(response())),{}
    assert extract("Acme",generate=generate)["run"]["escalated"]
    logs=[]
    with pytest.raises(ExtractionFailure):extract("Acme",generate=lambda m,s:("{}",{}),log=logs.append)
    assert logs[0]["status"]=="failed"
def test_auth_failure_no_escalation():
    calls=[]
    def fail(m,s):
        calls.append(m);e=Exception();e.code=403;raise e
    with pytest.raises(ExtractionFailure):extract("Acme",generate=fail)
    assert len(calls)==1
def test_modes_and_multi_role():
    assert not extract("Acme",mode="tier2_only",generate=lambda m,s:(json.dumps(response()),{}))["run"]["escalated"]
    r=response();r["multiple_jobs"]=True
    with pytest.raises(ExtractionFailure):extract("Acme",generate=lambda m,s:(json.dumps(r),{}))
def test_metrics_duplicates_nulls():
    assert score_field(["Python","Python"],["Python"],True)["fp"]==1
    assert score_field("invented",None)["hallucination"]==1
    assert score_field(None,"expected")["omission"]==1
def test_agent_guardrails_and_recovery():
    assert run_agent(lambda h:{"name":"delete","arguments":{}},{})["status"]=="blocked"
    assert run_agent(lambda h:{"name":"extract","arguments":{}},{"extract":lambda:1})["error"]=="Repeated tool call"
    def broken():raise ConnectionError()
    result=run_agent(lambda h:{"name":"extract" if not h else "finish","arguments":{}},{"extract":broken})
    assert result["status"]=="complete" and result["steps"][0]["ok"] is False

@pytest.fixture
def web(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from ledger import Store
    from src import api
    monkeypatch.setenv("COOKIE_SECURE","false")
    monkeypatch.setattr(api,"store",Store("sqlite:///"+str(tmp_path/"test.db")))
    client=TestClient(api.app,headers={"X-Ledger-Request":"1"})
    data={"email":"a@example.com","password":"secure-test-password"}
    assert client.post("/api/register",json=data).status_code==200
    assert client.post("/api/login",json=data).status_code==200
    return client,api

def test_save_edit_atomic_status_isolation_and_export(web,tmp_path):
    client,api=web
    uid=api.t.owner(api.store,client.cookies["session"])
    fields=verify("Acme Engineer Python",response())
    fields["role_title"]["value"]="Engineer"
    for name in ("deadline","url","pay"): fields[name]["value"]=None
    ident=api.t.new_draft(api.store,uid,"Acme Engineer Python",fields)
    values=api.legacy(fields);values.update(company="Corrected",status="Applied")
    result=client.post(f"/api/drafts/{ident}/save",json={"values":values})
    assert result.status_code==200,result.text
    assert client.post(f"/api/drafts/{ident}/save",json={"values":values}).json()==result.json()
    rows=client.get("/api/applications").json();assert len(rows)==1
    assert client.patch("/api/applications/"+rows[0]["id"]+"/status",json={"status":"Offer","revision":1}).status_code==200
    assert client.patch("/api/applications/"+rows[0]["id"]+"/status",json={"status":"Saved","revision":1}).status_code==400
    assert client.get("/api/insights").json()["field_edit_rates"]["company"]==1
    client.post("/api/logout")
    client.post("/api/register",json={"email":"b@example.com","password":"secure-test-password"})
    client.post("/api/login",json={"email":"b@example.com","password":"secure-test-password"})
    assert client.get("/api/applications").json()==[]
    assert client.post(f"/api/drafts/{ident}/save",json={"values":values}).status_code==400

def test_request_guard_and_abandon(web):
    client,api=web
    assert client.post("/api/logout",headers={"X-Ledger-Request":"0"}).status_code==403
    uid=api.t.owner(api.store,client.cookies["session"])
    ident=api.t.new_draft(api.store,uid,"Acme",verify("Acme",response()))
    assert client.post(f"/api/drafts/{ident}/events",json={"event":"abandon"}).status_code==200
    assert client.get("/api/insights").json()["events"]["abandon"]==1

def test_budget_migration_and_dataset_export(tmp_path,monkeypatch):
    from src.migrate import migrate
    from ledger import Store
    from src import telemetry as t
    from src.schema import legacy
    from evals.build_dataset import main
    db="sqlite:///"+str(tmp_path/"ledger.db")
    store=Store(db);store.register("export@example.com","secure-test-password")
    token=store.login("export@example.com","secure-test-password");uid=t.owner(store,token)
    t.reserve(store,uid,1)
    with pytest.raises(ValueError,match="budget"):t.reserve(store,uid,1)
    fields=verify("Acme",response())
    for k in ("deadline","url"):fields[k]["value"]=None
    ident=t.new_draft(store,uid,"Acme",fields)
    t.approve(store,(token,uid),ident,dict(legacy(fields),status="Saved"))
    migrate(db);assert len(store.list(token))==1
    output=tmp_path/"gold.jsonl"
    monkeypatch.setattr("sys.argv",["build_dataset","--database-url",db,"--user-id",uid,"--output",str(output)])
    main();row=json.loads(output.read_text())
    assert row["raw_text"]=="Acme" and row["verified"] is False
    assert row["expected_output"]["role_title"]=="Acme"

def test_manual_crud_and_export(web):
    c,api=web
    result=c.post("/api/applications",json={"values":{"company":"Manual","role":"Engineer","visa_sponsorship":"Unknown","tech_stack":["Python"]}})
    assert result.status_code==200,result.text
    ident=result.json()["id"]
    assert c.patch(f"/api/applications/{ident}/status",json={"status":"Interviewing","revision":1}).status_code==200
    row=c.get("/api/applications").json()[0]
    assert row["tech_stack"]==["Python"]
    assert row["status"]=="Interviewing"
    assert c.get("/api/export").status_code==200
    assert c.put(f"/api/applications/{ident}",json={"values":dict(row,notes="Follow up"),"revision":2}).status_code==200
    assert c.delete(f"/api/applications/{ident}").status_code==200
    assert c.get("/api/applications").json()==[]


def test_long_page_boundaries_and_original_evidence():
    from src.extractor import MAX_POSTING_CHARS
    from src.api import Posting
    from pydantic import ValidationError
    source = "Navigation " * 12000 + "Acme" + " footer" * 12000
    assert Posting(raw_text=source).raw_text == source
    result = extract(source, generate=lambda m, s: (json.dumps(response()), {}))
    assert result["fields"]["company"]["is_grounded"]
    calls = []
    with pytest.raises(ValueError, match="500,000"):
        extract("x" * (MAX_POSTING_CHARS + 1), generate=lambda *a: calls.append(a))
    assert not calls
    with pytest.raises(ValidationError):
        Posting(raw_text="x" * (MAX_POSTING_CHARS + 1))
