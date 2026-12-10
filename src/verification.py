"""Quote presence is evidence provenance, not proof of semantic entailment."""
import re
from rapidfuzz.fuzz import partial_ratio_alignment
from src.schema import FIELDS

def normalize(text):
    return re.sub(r"\s+", " ", text).strip().casefold()

def verify_quote(source, quote, threshold=.90):
    if threshold < .85:
        raise ValueError("Threshold must be at least .85")
    source, quote = normalize(source), normalize(quote)
    if not quote:
        return False, 0.0
    if quote in source:
        return True, 1.0
    # Short fuzzy quotes are unsafe (e.g. changing 'no' to 'yes').
    if len(quote) < 24:
        return False, 0.0
    match = partial_ratio_alignment(quote, source)
    score = match.score / 100 if match else 0.
    return score >= threshold, round(score, 4)

def verify(source, result):
    fields = {}
    for name in FIELDS:
        field = result[name].copy()
        grounded, score = verify_quote(source, field["evidence_quote"])
        if field["value"] is None or field["value"] == []:
            grounded, score = False, 0.
        field.update(is_grounded=grounded, grounding_score=score,
            effective_confidence=field["confidence"] if grounded else 0.,
            confidence_label=("HIGH" if field["confidence"] >= .8 else "MEDIUM" if field["confidence"] >= .5 else "LOW") if grounded else "LOW")
        fields[name] = field
    return fields
