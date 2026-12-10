import json, time, uuid
from sqlalchemy import Table, Column, String, Text, Float, Integer, insert, select, update
from ledger import metadata
runs = Table("extraction_runs",metadata,Column("id",String,primary_key=True),Column("user_id",String,index=True),
    Column("model_used",String),Column("escalated",Integer),Column("escalation_reason",Text),Column("latency_ms",Float),
    Column("estimated_cost_usd",Float),Column("details",Text),Column("created",Float))
drafts = Table("review_drafts",metadata,Column("id",String,primary_key=True),Column("user_id",String,index=True),
    Column("raw_text",Text),Column("ai_json",Text),Column("final_json",Text),Column("created",Float),
    Column("state",String),Column("application_id",String))
edits = Table("user_edit_telemetry",metadata,Column("id",String,primary_key=True),Column("user_id",String,index=True),
    Column("draft_id",String,index=True),Column("field_name",String),Column("ai_value",Text),
    Column("user_final_value",Text),Column("was_edited",Integer),Column("review_ms",Float))
events = Table("workflow_events",metadata,Column("id",String,primary_key=True),Column("user_id",String,index=True),
    Column("draft_id",String),Column("event",String),Column("created",Float))

def owner(store, token):
    with store.engine.connect() as c:
        return store.owner(c,token)

def log_run(store, uid, run):
    with store.engine.begin() as c:
        c.execute(insert(runs).values(id=uuid.uuid4().hex,user_id=uid,created=time.time(),
            details=json.dumps(run),**{k:run[k] for k in ("model_used","escalated","escalation_reason","latency_ms","estimated_cost_usd")}))

def new_draft(store,uid,raw,ai):
    ident=uuid.uuid4().hex
    with store.engine.begin() as c:
        c.execute(insert(drafts).values(id=ident,user_id=uid,raw_text=raw,ai_json=json.dumps(ai),state="review",created=time.time()))
    return ident

def get_draft(c,uid,ident):
    row=c.execute(select(drafts).where(drafts.c.id==ident,drafts.c.user_id==uid)).mappings().first()
    if not row: raise ValueError("Draft unavailable")
    return row

def event(store,uid,ident,name):
    if name not in ("regenerate","abandon","review_open"):
        raise ValueError("Unknown event")
    with store.engine.begin() as c:
        row=get_draft(c,uid,ident)
        if row["state"]!="review": return
        c.execute(insert(events).values(id=uuid.uuid4().hex,user_id=uid,draft_id=ident,event=name,created=time.time()))
        if name in ("abandon","regenerate"):
            c.execute(update(drafts).where(drafts.c.id==ident).values(state=name))

from ledger import clean_record, duplicates, applications
from src.schema import legacy
from datetime import datetime, timezone

def approve(store, user, ident, values, allow_duplicate=False):
    item=clean_record(values)
    # Preserve new extraction attributes in the existing JSON payload.
    for key in ("visa_sponsorship","tech_stack"):
        v=values.get(key)
        if v is not None and not isinstance(v,(str,list)):
            raise ValueError("Invalid "+key)
        if len(json.dumps(v))>10000: raise ValueError("Field too long")
        item[key]=v
    with store.engine.begin() as c:
        row=get_draft(c,user[1],ident)
        if row["state"]=="saved": return {"id":row["application_id"]}
        if row["state"]!="review": raise ValueError("Draft is no longer active")
        existing=[dict(json.loads(r.payload),id=r.id) for r in c.execute(select(applications).where(applications.c.user_id==user[1]))]
        if not allow_duplicate and duplicates(existing,item):
            raise ValueError("Possible duplicate. Review existing records before allowing a duplicate.")
        app_id=uuid.uuid4().hex
        changed=c.execute(update(drafts).where(drafts.c.id==ident,drafts.c.state=="review").values(
            state="saved",final_json=json.dumps(item),application_id=app_id)).rowcount
        if changed!=1: raise ValueError("Draft changed. Refresh.")
        c.execute(insert(applications).values(id=app_id,user_id=user[1],payload=json.dumps(item),revision=1,created=datetime.now(timezone.utc).isoformat()))
        ai=legacy(json.loads(row["ai_json"]))
        for key in ai:
            final=item.get(key)
            c.execute(insert(edits).values(id=uuid.uuid4().hex,user_id=user[1],draft_id=ident,field_name=key,
                ai_value=json.dumps(ai[key]),user_final_value=json.dumps(final),was_edited=int(ai[key]!=final),
                review_ms=(time.time()-row["created"])*1000))
    return {"id":app_id}

budgets = Table("request_budgets",metadata,Column("id",String,primary_key=True),
    Column("user_id",String,index=True),Column("count",Integer),Column("window",Integer))
def reserve(store,uid,limit=10):
    """Atomic per-account admission, shared across API workers."""
    from sqlalchemy.exc import IntegrityError
    window=int(time.time()//60);key=uid+":"+str(window)
    try:
        with store.engine.begin() as c:
            c.execute(insert(budgets).values(id=key,user_id=uid,count=0,window=window))
    except IntegrityError:
        pass
    with store.engine.begin() as c:
        if not c.execute(update(budgets).where(budgets.c.id==key,budgets.c.count<limit).values(count=budgets.c.count+1)).rowcount:
            raise ValueError("AI request budget reached. Wait one minute before retrying.")
        from sqlalchemy import delete
        c.execute(delete(budgets).where(budgets.c.window<window-2))
