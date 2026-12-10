"""Export only explicitly saved reviews that retain raw source; curate before benchmarking."""
import argparse,json
from sqlalchemy import select
from ledger import Store
from src.telemetry import drafts
from src.schema import FIELDS
def main():
    p=argparse.ArgumentParser();p.add_argument("--database-url",required=True);p.add_argument("--user-id",required=True)
    p.add_argument("--output",default="evals/golden_dataset.jsonl");p.add_argument("--overwrite",action="store_true");a=p.parse_args()
    store=Store(a.database_url)
    with store.engine.connect() as c:
        rows=c.execute(select(drafts).where(drafts.c.state=="saved",drafts.c.user_id==a.user_id)).mappings().all()
    with open(a.output,"w" if a.overwrite else "x") as f:
        for row in rows:
            final=json.loads(row["final_json"])
            final["role_title"]=final.pop("role","")
            final["qualifications"]=final.pop("requirements","").splitlines()
            f.write(json.dumps({"id":row["id"],"raw_text":row["raw_text"],"expected_output":{k:final.get(k) or None for k in FIELDS},
                "tags":["needs_manual_curation"],"verified":False})+"\n")
    print(f"Exported {len(rows)} candidate cases. Manually verify and set verified=true. Legacy applications lack source text and cannot be exported honestly.")
if __name__=="__main__": main()
