"""Score supplemental examples separately. Do not pool them with either registered arm."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from compare import grade,tally,load
examples=load(ROOT/'examples.json')
key=load(ROOT/'key.json')
logs=[json.loads(line) for line in (ROOT/'traces.jsonl').read_text().splitlines()]
traces={t["id"]:t for t in logs}
if len(traces)!=len(logs) or set(traces)!=set(key) or set(key)!={q["id"] for q in examples}:
    raise ValueError("Trace IDs differ")
rows=[grade(q,key[q['id']],traces[q['id']]) for q in examples]
print(json.dumps(dict(model_requests=sum(len(t["turns"]) for t in logs),
                      summary=tally(rows),cases=rows),indent=2))
