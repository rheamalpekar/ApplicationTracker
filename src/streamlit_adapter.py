from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from src.extractor import extract
from src.schema import legacy,Extraction
from src import telemetry as t
POOL=ThreadPoolExecutor(max_workers=4)
SLOTS=BoundedSemaphore(8)
def submit(api_key,model,text,store,token):
    if not SLOTS.acquire(False): raise ValueError("Extraction busy. Try again shortly.")
    uid=t.owner(store,token)
    try: t.reserve(store,uid)
    except Exception: SLOTS.release();raise
    def work():
        from google import genai
        from google.genai import types
        from src.extractor import PROMPT
        def generate(name,source):
            with genai.Client(api_key=api_key,http_options=types.HttpOptions(timeout=30000,retry_options=types.HttpRetryOptions(attempts=1))) as c:
                r=c.models.generate_content(model=name,contents=source,config=types.GenerateContentConfig(
                    system_instruction=PROMPT,response_schema=Extraction,response_mime_type="application/json",temperature=0,max_output_tokens=8192))
                u=r.usage_metadata
                return r.text,{"input_tokens":getattr(u,"prompt_token_count",0) or 0,"output_tokens":(getattr(u,"candidates_token_count",0) or 0)+(getattr(u,"thoughts_token_count",0) or 0)}
        result=extract(text,generate=generate,log=lambda r:t.log_run(store,uid,r))
        ident=t.new_draft(store,uid,text,result["fields"])
        data=legacy(result["fields"])
        data["key_requirements"]=data.pop("requirements","").splitlines()
        data.update(_draft_id=ident,_fields=result["fields"],
            uncertain_fields=[k for k,v in result["fields"].items() if not v["is_grounded"] or v["confidence_label"]=="LOW"],
            evidence=[dict(field=k,**dict(v,value=str(v["value"]))) for k,v in result["fields"].items()])
        return data
    try: f=POOL.submit(work)
    except Exception: SLOTS.release();raise
    f.add_done_callback(lambda _:SLOTS.release())
    return f
