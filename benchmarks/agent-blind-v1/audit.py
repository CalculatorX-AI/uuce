"""Post-run arithmetic audit. Leaves the committed key, original scores and traces intact."""
import json
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from score import grade, tally

HERE = Path(__file__).resolve().parent
# Reconstruct all input/output relationships using reference units, without
# importing UUCE or inspecting predictions. Days per Julian year = 1461 / 4.
LY_M = 299792458 * 86400 * F(1461, 4)
SCALES = {
    "length": dict(m=1, cm=F(1,100), mm=F(1,1000), dm=F(1,10), km=1000,
                   mi_i=5280 * 12 * F(254,10000), ly=LY_M),
    "area": dict(m2=1, km2=1000**2, ha=100**2, are=100),
    "volume": dict(L=1, mL=F(1,1000), m3=10**3, gal_us=231 * F("0.0254")**3 * 1000,
                   gal_imp=F("4.54609"), cup_us=231 * F("0.0254")**3 * 1000 / 16,
                   tsp_us=231 * F("0.0254")**3 * 1000 / 768),
    "duration": dict(h=60**2, ms=F(1,1000), s=1),
    "mass": dict(kg=1000, mg=F(1,1000), lb_av=F("0.45359237")*1000, g=1),
    "speed": dict(m_s=1, km_h=F(1000,3600)),
    "energy": dict(kJ=1000, kWh=1000*3600, J=1),
    "power": dict(W=1, kW=1000),
    "electric_current": dict(A=1, mA=F(1,1000)),
    "pressure": dict(Pa=1, Torr=F(101325,760), mPa=F(1,1000), hPa=100),
    "information": dict(MiB=2**20, byte=1),
    "frequency": dict(Hz=1, MHz=10**6),
    "temperature": dict(degF=F(5,9), degC=1, kK=1000, mK=F(1,1000)),
}


def reference(row):
    source, target = (row[k].split(":", 1)[1] for k in ("from_unit_id", "to_unit_id"))
    scales = SCALES[row["quantity_kind"]]
    offset = {"degC": F("273.15"), "degF": F("459.67") * F(5,9)} if row["role"] == "point" else {}
    base = F(row["value"]) * scales[source] + offset.get(source, 0)
    return (base - offset.get(target, 0)) / scales[target]


def main():
    def load(name):
        return json.loads((HERE/name).read_bytes())
    prompts, key = load("prompts.json"), load("key.json")
    changes = {}
    for uid, row in key.items():
        if row["decision"] == "COMPLETE":
            answer = str(reference(row))
            if row["exact"] != answer:
                changes[uid] = dict(original=row["exact"], corrected=answer)
                row["exact"] = answer
    if set(changes) != {"22648d528ede", "5749926328f5"}:
        raise ValueError("Unexpected discrepancy set")
    trace = HERE/"traces.jsonl"
    original = subprocess.check_output([sys.executable, "-B", HERE/"score.py", trace])
    if original != (HERE/"scores.json").read_bytes():
        raise ValueError("Cannot reproduce original grading")
    by_id = {r["id"]:r for r in map(json.loads, trace.read_text().splitlines())}
    rows = [grade(q, key[q["id"]], by_id[q["id"]]) for q in prompts]
    print(json.dumps(dict(traces_sha256=sha256(trace.read_bytes()).hexdigest(),
                          status="post_run_arithmetic_erratum", changes=changes, all=tally(rows),
                          en=tally([r for r in rows if r["language"] == "en"]),
                          zh=tally([r for r in rows if r["language"] == "zh"]), cases=rows), indent=2))


if __name__ == "__main__":
    main()
