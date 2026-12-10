import re
def analyze(resume, fields):
    value=lambda k: fields.get(k,{}).get("value")
    requirements=value("qualifications") or []
    if isinstance(requirements,str): requirements=[requirements]
    tokens=lambda s:set(re.findall(r"[a-z0-9+#]+",s.casefold()))-{"and","the","with","of","in","a","to","or"}
    rt=tokens(resume)
    rows=[{"requirement":q,"keyword_coverage":round(len(tokens(q)&rt)/max(1,len(tokens(q))),3)} for q in requirements]
    return {"rubric":"Lexical coverage only; not a hiring prediction or eligibility determination.",
        "requirements":rows,"missing_keywords":sorted(set().union(*(tokens(q) for q in requirements))-rt) if requirements else [],
        "visa_statement":value("visa_sponsorship"),"eligibility":"Requires human review"}
