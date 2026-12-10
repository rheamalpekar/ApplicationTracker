"""Live provider evaluation; labels are synthetic and intentionally small."""
import json
import os
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from extraction import extract

if not os.environ.get("GEMINI_API_KEY"):
    sys.exit("Set GEMINI_API_KEY before running live evaluation.")
results = []
for sample in json.loads((ROOT / "evaluation/postings.json").read_text()):
    try:
        actual = extract(os.environ["GEMINI_API_KEY"], os.environ.get("GEMINI_MODEL", "auto"), sample["text"])
        results.append({"expected": sample["expected"], "actual": actual,
            "matches": {k: actual.get(k) == v for k, v in sample["expected"].items()}})
    except ValueError as exc:
        results.append({"error": str(exc)})
(ROOT / "evaluation-results.json").write_text(json.dumps(results, indent=2))
print(json.dumps(results, indent=2))
