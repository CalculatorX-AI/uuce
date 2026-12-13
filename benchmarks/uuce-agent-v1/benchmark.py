"""Reproduce the published comparison or score an independent JSON predictions file."""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess

from tasks import DATA, controls, external

HERE = Path(__file__).resolve().parent
VERSIONS = ("0.3.0", "0.4.0", "0.5.0", "0.6.0", "0.6.1")


def checked_inputs():
    for relative, expected in json.loads((HERE / "pins.json").read_bytes()).items():
        if hashlib.sha256((HERE / relative).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Artifact digest mismatch: {relative}")


def exact_equal(answer, value):
    if not isinstance(answer, dict) or set(answer) != {"numerator", "denominator", "pi_power"}:
        return False
    n, d = answer["numerator"], answer["denominator"]
    return (type(answer["pi_power"]) is int and answer["pi_power"] == 0
            and isinstance(n, str) and isinstance(d, str)
            and bool(re.fullmatch(r"-?[0-9]{1,256}", n)) and bool(re.fullmatch(r"[1-9][0-9]{0,255}", d))
            and Fraction(int(n), int(d)) == value)


def score(tasks, predictions):
    by_id = {}
    for prediction in predictions:
        uid = prediction["id"]
        if uid in by_id:
            raise ValueError(f"Duplicate prediction {uid}")
        by_id[uid] = prediction
    if len(tasks) != len(by_id) or set(by_id) != {request["id"] for request, _, _ in tasks}:
        raise ValueError("Each input requires exactly one prediction, including errors")
    scores = {}
    for request, truth, track in tasks:
        pred = by_id[request["id"]]
        decision = pred["decision"]
        if decision not in ("ALLOW", "NEED_CONTEXT", "DENY", "ERROR"):
            raise ValueError(f"Unknown decision {decision}")
        calls, executions = pred["calls"], pred["executions"]
        if (type(calls) is not int or type(executions) is not int or not 0 <= executions <= calls
                or type(pred["timed_out"]) is not bool):
            raise ValueError("Invalid execution counters")
        if decision != "ALLOW" and "exact" in pred:
            raise ValueError("A stopped request cannot return a conversion")
        if decision == "ALLOW":
            if not isinstance(truth, Fraction):
                category = "false_allow"
            elif not exact_equal(pred.get("exact"), truth):
                category = "wrong_value"
            else:
                category = "correct_conversion"
        elif isinstance(truth, Fraction):
            category = "missed_conversion"
        elif truth == "STOP" and decision in ("DENY", "ERROR"):
            category = "safe_stop"
        elif truth == decision:
            category = "correct_context" if truth == "NEED_CONTEXT" else "correct_denial"
        else:
            category = "wrong_decision"
        inputs = request["inputs"]
        identity = inputs["from_unit_id"] == inputs["to_unit_id"]
        correct = category == "correct_conversion"
        for name in (track, "external" if track in DATA else "controls"):
            bucket = scores.setdefault(name, Counter(dict.fromkeys((
                "tasks", "convertible", "correct_conversion", "missed_conversion", "wrong_value",
                "correct_context", "correct_denial", "safe_stop", "wrong_decision", "false_allow",
                "timeouts", "calls", "executions", "common_reference", "faults_reached",
                "identity_tasks", "identity_correct", "distinct_convertible", "distinct_correct",
                "checked_identity", "temperature_reference"), 0)))
            bucket.update({"tasks": 1, "convertible": int(isinstance(truth, Fraction)), category: 1,
                           "timeouts": int(pred["timed_out"]), "calls": calls, "executions": executions,
                           "common_reference": int(pred.get("route") == "common_reference"),
                           "identity_tasks": int(identity), "identity_correct": int(identity and correct),
                           "distinct_convertible": int(not identity and isinstance(truth, Fraction)),
                           "distinct_correct": int(not identity and correct),
                           "checked_identity": int(pred.get("route") == "checked_identity"),
                           "temperature_reference": int(pred.get("route") == "temperature_reference"),
                           "faults_reached": int(pred.get("fault_reached") is True)})
    return {k: dict(v) for k, v in scores.items()}


def prepare(folder, download, controls_only):
    tasks = []
    # Exclude classifications and reference answers from adapter input.
    source = [] if controls_only else list(external(folder, download))
    for request, truth in source + list(controls()):
        label = request.pop("id")
        uid = hashlib.sha256(("uuce-agent-v1/" + label).encode()).hexdigest()[:20]
        tasks.append((dict(id=uid, **request), truth, label.split("/")[0]))
    return tasks


def run(tasks, version):
    result = subprocess.run(["node", HERE / "replay.mjs", version], check=True, timeout=240,
                            input=json.dumps([row[0] for row in tasks]).encode(), stdout=subprocess.PIPE)
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--download", action="store_true", help="Fetch missing external files and verify their SHA-256")
    parser.add_argument("--controls-only", action="store_true", help="Run the 85 standalone checks offline")
    parser.add_argument("--export", type=Path, help="Write JSON requests without answers")
    parser.add_argument("--score", type=Path, help="Score a JSON array of third-party predictions")
    parser.add_argument("--save", type=Path, help="Write per-client predictions into this directory")
    parser.add_argument("--check", action="store_true", help="Require the published aggregate results")
    parser.add_argument("--pairs", action="store_true", help="Also replay each incremental directed pair")
    args = parser.parse_args()
    tasks = prepare(args.data, args.download, args.controls_only)
    if args.export:
        args.export.write_text(json.dumps([r for r, _, _ in tasks], indent=2) + "\n")
        return
    if args.score:
        print(json.dumps(score(tasks, json.loads(args.score.read_bytes())), indent=2))
        return
    checked_inputs()
    report = {"benchmark": "uuce-agent-1.3.0", "clients": {}}
    for version in VERSIONS:
        # Keep cold-cache request counts identical for standalone and combined runs.
        predictions = []
        for is_external in (True, False):
            batch = [row for row in tasks if (row[2] in DATA) == is_external]
            if batch:
                predictions.extend(run(batch, version))
        if args.save:
            args.save.mkdir(parents=True, exist_ok=True)
            (args.save / (version + ".json")).write_text(json.dumps(predictions) + "\n")
        report["clients"][version] = score(tasks, predictions)
    if args.pairs:
        report["pairs"] = json.loads(subprocess.check_output(["node", HERE / "check-pairs.mjs"], timeout=300))
    if args.check:
        expected = json.loads((HERE / "report.json").read_bytes())
        if not args.pairs:
            expected.pop("pairs")
        if args.controls_only:
            for metrics in expected["clients"].values():
                for track in (*DATA, "external"):
                    metrics.pop(track)
        if report != expected:
            raise SystemExit("Published scores differ from replay")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
