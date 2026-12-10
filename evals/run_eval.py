import argparse,json,math,statistics
from pathlib import Path
from datetime import datetime,timezone
from src.extractor import extract
from src.schema import FIELDS
from evals.metrics import score_field,nonempty

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=["tier1_only","tier2_only","routed"],default="routed")
    p.add_argument("--dataset",default="evals/golden_dataset.jsonl");p.add_argument("--smoke",action="store_true")
    p.add_argument("--limit",type=int);p.add_argument("--reports",default="evals/reports")
    p.add_argument("--min-f1",type=float,default=0.);a=p.parse_args()
    cases=[json.loads(x) for x in Path(a.dataset).read_text().splitlines() if x.strip()]
    cases=cases[:a.limit] if a.limit else cases
    if not cases: raise SystemExit("Dataset empty")
    results=[]
    for case in cases:
        if not case.get("verified"): raise SystemExit("Unverified case: "+case["id"])
        def mock(model,source):
            # Fixture replay checks harness plumbing only. It is NOT AI quality evidence.
            return json.dumps(case["mock_response"]),{"input_tokens":0,"output_tokens":0}
        logs=[]
        try:
            result=extract(case["raw_text"],a.mode,mock if a.smoke else None,logs.append)
            error=None
        except Exception as exc:
            result={"fields":{},"run":logs[-1] if logs else {"latency_ms":0,"escalated":False,"estimated_cost_usd":None}}
            error=type(exc).__name__
        fields=result["fields"]
        metrics={k:score_field(fields.get(k,{}).get("value"),case["expected_output"].get(k),k in ("qualifications","tech_stack")) for k in FIELDS}
        present=[f for f in fields.values() if nonempty(f["value"])]
        results.append(dict(id=case["id"],tags=case["tags"],error=error,metrics=metrics,run=result["run"],
            grounded=sum(f["is_grounded"] for f in present),non_null=len(present)))
    aggregate={}
    for k in FIELDS:
        sums={m:sum(r["metrics"][k][m] for r in results) for m in ("tp","fp","fn","omission","hallucination","exact_match")}
        tp,fp,fn=(sums[x] for x in ("tp","fp","fn"))
        aggregate[k]=dict(sums,precision=tp/(tp+fp) if tp+fp else 0,recall=tp/(tp+fn) if tp+fn else 0,
            f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)
    lat=sorted(r["run"]["latency_ms"] for r in results);costs=[r["run"]["estimated_cost_usd"] for r in results]
    summary=dict(mode=a.mode,smoke_fixture_replay=a.smoke,cases=len(results),failures=sum(bool(r["error"]) for r in results),
        groundedness_rate=sum(r["grounded"] for r in results)/max(1,sum(r["non_null"] for r in results)),
        escalation_rate=sum(r["run"]["escalated"] for r in results)/len(results),
        average_latency_ms=statistics.mean(lat),p95_latency_ms=lat[math.ceil(.95*len(lat))-1],
        estimated_cost_per_100=None if any(c is None for c in costs) else sum(costs)/len(costs)*100,
        omission_rate=sum(r["metrics"][k]["omission"] for r in results for k in FIELDS)/(len(results)*len(FIELDS)),
        hallucination_rate=sum(r["metrics"][k]["hallucination"] for r in results for k in FIELDS)/(len(results)*len(FIELDS)))
    md="# Extraction evaluation\n\n"+("SYNTHETIC FIXTURE REPLAY — not a live model benchmark.\n\n" if a.smoke else "")+"| Field | Precision | Recall | F1 |\n|---|---:|---:|---:|\n"
    md+="\n".join(f"| {k} | {v['precision']:.3f} | {v['recall']:.3f} | {v['f1']:.3f} |" for k,v in aggregate.items())
    md+="\n\n"+ "\n".join(f"- {k}: {v}" for k,v in summary.items())
    out=Path(a.reports);out.mkdir(parents=True,exist_ok=True)
    stem=out/("eval_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")+"_"+a.mode)
    stem.with_suffix(".json").write_text(json.dumps(dict(summary=summary,fields=aggregate,records=results),indent=2))
    stem.with_suffix(".md").write_text(md);print(md)
    if summary["failures"] or statistics.mean(v["f1"] for v in aggregate.values())<a.min_f1: raise SystemExit(1)
if __name__=="__main__": main()
