from rapidfuzz.fuzz import ratio
from src.verification import normalize

def nonempty(v): return v is not None and v!="" and v!=[]
def values(v): return v if isinstance(v,list) else [v] if nonempty(v) else []
def score_field(predicted,expected,fuzzy=False):
    p,g=values(predicted),values(expected)
    # Maximum bipartite matching prevents duplicate predictions claiming the same truth.
    edges={i:[j for j,b in enumerate(g) if (ratio(normalize(str(a)),normalize(str(b)))>=85 if fuzzy else normalize(str(a))==normalize(str(b)))] for i,a in enumerate(p)}
    matched={}
    def augment(i,seen):
        for j in edges[i]:
            if j in seen: continue
            seen.add(j)
            if j not in matched or augment(matched[j],seen):
                matched[j]=i; return True
        return False
    tp=sum(augment(i,set()) for i in range(len(p)))
    fp,fn=len(p)-tp,len(g)-tp
    precision=tp/(tp+fp) if tp+fp else 0.
    recall=tp/(tp+fn) if tp+fn else 0.
    return dict(tp=tp,fp=fp,fn=fn,precision=precision,recall=recall,
        f1=2*precision*recall/(precision+recall) if precision+recall else 0.,
        exact_match=int(normalize(str(predicted))==normalize(str(expected))),
        omission=int(nonempty(expected) and not nonempty(predicted)),
        hallucination=int(not nonempty(expected) and nonempty(predicted)))
