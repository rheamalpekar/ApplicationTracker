import json
from types import SimpleNamespace
import pytest
from extraction import extract, chunks, choose_model

def payload(extra=(), relevant=True, multiple=False):
    return json.dumps(dict(relevant=relevant, multiple_jobs=multiple, facts=[
        dict(field="company", value="Acme", quote="Acme"),
        dict(field="role", value="Engineer", quote="Engineer"), *extra]))

def test_irrelevant_rejected():
    with pytest.raises(ValueError, match="No sufficiently"):
        extract("x", "auto", "lunch tomorrow", lambda _: payload(relevant=False))

def test_invented_quote_and_invalid_date_discarded():
    r = extract("x", "auto", "Acme Engineer February 30", lambda _: payload([
        dict(field="pay", value="$999", quote="not in source"),
        dict(field="deadline", value="2027-02-30", quote="February 30")]))
    assert r["pay"] == r["deadline"] == ""
    assert r["discarded_facts"] == 2

def test_multiple_jobs_rejected():
    with pytest.raises(ValueError, match="Multiple jobs"):
        extract("x", "auto", "Acme Engineer", lambda _: payload(multiple=True))

def test_entire_long_source_covered():
    source = "a" * 90000 + "END"
    parts = list(chunks(source))
    assert parts[-1].endswith("END")
    assert parts[0] + "".join(p[1000:] for p in parts[1:]) == source

def test_conflict_not_silently_overwritten():
    r = extract("x", "auto", "Acme Engineer $10 $20", lambda _: payload([
        dict(field="pay", value="$10", quote="$10"),
        dict(field="pay", value="$20", quote="$20")]))
    assert r["pay"] == "" and "pay" in r["uncertain_fields"]

def test_discovery_excludes_nontext_models():
    models = [SimpleNamespace(name="models/"+n, supported_actions=["generateContent"])
              for n in ["gemini-flash-image", "gemini-flash-preview", "gemini-flash"]]
    assert choose_model(models) == "gemini-flash"
    with pytest.raises(ValueError, match="unavailable"):
        choose_model(models, "retired-model")
