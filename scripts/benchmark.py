"""Disposable SQLite benchmark; not a production performance claim."""
import json
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ledger import Store

with tempfile.TemporaryDirectory() as folder:
    store = Store(f"sqlite:///{folder}/bench.db")
    store.register("benchmark@example.com", "benchmark-password")
    token = store.login("benchmark@example.com", "benchmark-password")
    start = time.perf_counter()
    for i in range(100):
        store.save(token, {"company": f"Company {i}", "role": f"Engineer {i}"}, allow_duplicate=True)
    inserted = time.perf_counter() - start
    start = time.perf_counter()
    rows = store.list(token)
    print(json.dumps({"backend": "temporary SQLite", "records": len(rows),
        "insert_total_seconds": round(inserted, 4),
        "list_seconds": round(time.perf_counter()-start, 4)}, indent=2))
