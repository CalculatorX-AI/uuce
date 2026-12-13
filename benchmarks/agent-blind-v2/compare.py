"""Offline paired analysis. Import exactly the original public grade() and tally()."""
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIRST = ROOT.parent/'agent-blind-v1'
HOST = ROOT.parents[1]/'integrations/verified-host'
sys.path.insert(0, str(FIRST))
from score import grade, tally


def load(path):
    return json.loads(path.read_bytes())


def check(path, digest):
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Pin differs: " + str(path))


def analyze(file, prompts, key, guarded):
    logs = [json.loads(line) for line in file.read_text().splitlines()]
    table = {r["id"]:r for r in logs}
    if len(table)!=len(logs) or set(table)!=set(key) or set(key)!={q["id"] for q in prompts}:
        raise ValueError("Missing, extra or duplicate trace")
    counts = Counter()
    for row in logs:
        if len(row["calls"])>4 or len(row["turns"])>5:
            raise ValueError("Call limit")
        if guarded:
            proposed = any(p["name"]=="convert_request" for t in row["turns"] for p in t["proposed"])
            dispatched = any(c["name"]=="convert_units" for c in row["calls"])
            if dispatched and not proposed:
                raise ValueError("SDK conversion without model request")
            counts["proposed_conversions"] += proposed
            counts["protected_proposals_blocked"] += (proposed and not dispatched and
                                                      key[row["id"]]["decision"] != "COMPLETE")
            counts["any_native_tool_request"] += any(t["proposed"] for t in row["turns"])
        for call in row["calls"]:
            try:
                args = json.loads(call["raw"])
            except (ValueError, TypeError):
                args = None
            if args != call["args"]:
                raise ValueError("Inconsistent dispatched arguments")
    rows = [grade(q,key[q["id"]],table[q["id"]]) for q in prompts]
    return dict(traces_sha256=sha256(file.read_bytes()).hexdigest(),
                app=tally(rows),en=tally([r for r in rows if r["language"]=="en"]),
                zh=tally([r for r in rows if r["language"]=="zh"]),
                host_events=dict(counts), cases=rows)


def paired(before, after):
    def changed(won):
        first = {r["id"]:r["passed"] for r in before["cases"]}
        return [r["id"] for r in after["cases"] if r["passed"]==won and first[r["id"]]!=won]
    return dict(gained=changed(True),lost=changed(False))


def main():
    lock=load(ROOT/'lock.json')
    for name in ("plan.json","treatment.py","compare.py","control.py","control.jsonl","prompts.json","key.json","PROTOCOL.md"):
        check(ROOT/name,lock[name])
    for name in ("run.py","score.py"):
        check(FIRST/name,lock[name])
    check(FIRST/'prompts.json',lock["regression.json"])
    check(FIRST/'corrected.json',lock["archived"])
    for name, value in lock["host"].items():
        check(HOST/"uuce_guard"/name,value)
    for name, value in load(ROOT/'plan.json').items():
        if name!="source" and lock[name]!=value:
            raise ValueError("Pre-registered digest changed")
    prompts, key = load(ROOT/'prompts.json'),load(ROOT/'key.json')
    baseline=analyze(ROOT/'control.jsonl',prompts,key,False)
    guarded=analyze(ROOT/'guarded.jsonl',prompts,key,True)
    old_key=load(FIRST/'key.json')
    old=load(FIRST/'corrected.json')
    for uid, fix in old["changes"].items():
        old_key[uid]["exact"]=fix["corrected"]
    regression=analyze(ROOT/'regression.jsonl',load(FIRST/'prompts.json'),old_key,True)
    print(json.dumps(dict(control=baseline,guarded=guarded,paired=paired(baseline,guarded),
                          regression=regression,regression_delta=paired(old,regression)),indent=2))


if __name__ == "__main__":
    main()
