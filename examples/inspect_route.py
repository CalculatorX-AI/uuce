"""Inspect Agent 0.18.5 routes locally. No HTTP, approval, receipt or conversion."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from uuce_agent import __version__, prepare_conversion
from uuce_agent.direct import transform
from uuce_agent.numbers import amount, signed_error
from uuce_agent.preflight import _in_policy
from uuce_agent.uuce import _reference_context, _reference_plan, _release

NAMED = _release("uuce-agent-policy-1.2.0.json")
REFERENCE = _release("uuce-reference-policy-1.0.0.json")
DEFAULT = NAMED["binding"]["registry_version"]
PIN = REFERENCE["binding"]
SCOPE = Path("public/data/units") / PIN["registry_version"] / "expression-reference-scope-v1.json"


def load_scope(path):
    data = Path(path).read_bytes()
    if sha256(data).hexdigest() != PIN["runtime_scope_sha256"]:
        raise ValueError("Reference scope digest mismatch")
    doc = json.loads(data)
    if doc["coverage_sha256"] != PIN["coverage_sha256"]:
        raise ValueError("Coverage digest mismatch")
    return doc["units"]


def inspect_route(value, source, target, *, kind=None, role=None, snapshot=None, scope=SCOPE):
    """Report the default route or the narrower route selected by a snapshot."""
    if __version__ != "0.18.5":
        raise ValueError("Use the matching Agent 0.18.5 package")
    if snapshot not in (None, DEFAULT, PIN["registry_version"]):
        return dict(decision="REFUSE", reason="SNAPSHOT_MISMATCH")
    if source.startswith("cx:") and target.startswith("cx:") and kind and role:
        value = amount(value)
        if value is None:
            return dict(decision="REFUSE", reason="VALUE_OUTSIDE_POLICY")
        if problem := signed_error(value, source, target, kind, role):
            return dict(decision="REFUSE", reason=problem)
        args = dict(value=value, from_unit_id=source, to_unit_id=target, quantity_kind=kind, role=role)
    else:
        request = {"value":value, "from":source, "to":target}
        if kind is not None:
            request["quantity_kind"] = kind
        if role is not None:
            request["role"] = role
        resolution = prepare_conversion(request)
        if resolution["decision"] != "READY":
            return resolution
        args = resolution["inputs"]
        source, target, kind, role, value = (args[k] for k in
            ("from_unit_id", "to_unit_id", "quantity_kind", "role", "value"))

    def route(policy, name, coverage, **extra):
        return dict(decision="CHECK_PREFLIGHT", inputs=args, capability_id=policy["capability_id"],
                    calculation_version=policy["calculation_version"], snapshot=policy["binding"]["registry_version"],
                    route=name, verification_scope=coverage, requires_current_receipt=True, **extra)

    if snapshot in (None, DEFAULT) and _in_policy(dict(args, snapshot=DEFAULT), NAMED["binding"],
                                                 NAMED["groups"], NAMED["policy_version"]):
        return route(NAMED, "named", "requested_pair")
    if snapshot == DEFAULT or (snapshot and value.startswith("-")):
        return dict(decision="REFUSE", reason="OUTSIDE_COVERAGE")
    units = load_scope(scope)
    if snapshot is None:
        plan = _reference_plan(source, target, kind, role, units, value.startswith("-"))
        if plan:
            name, policy, a, _ = plan
            return route(REFERENCE, name, "reference_legs_only", reference_unit_id=a[0],
                         policy_version=policy["policy_version"])
    if not value.startswith("-"):
        for uid, ref in ((source, target), (target, source)):
            if uid in units and units[uid][0] == ref and [kind, role] in units[uid][1]:
                if transform(uid, PIN["runtime_scope_sha256"]) is None:
                    return dict(decision="REFUSE", reason="LOCAL_CHECK_UNAVAILABLE")
                result = route(REFERENCE, "direct_reference", "requested_pair")
                if field := _reference_context(kind):
                    result.update(decision="NEEDS_CONTEXT", required_inputs=[field])
                return result
    return dict(decision="REFUSE", reason="OUTSIDE_COVERAGE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("value", "source", "target"):
        parser.add_argument(key)
    for key in ("kind", "role", "snapshot"):
        parser.add_argument("--" + key)
    parser.add_argument("--scope", type=Path, default=SCOPE)
    print(json.dumps(inspect_route(**vars(parser.parse_args())), ensure_ascii=False, indent=2))
