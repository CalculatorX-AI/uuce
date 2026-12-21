"""Independent result check using the release's local conversion table."""
from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN
from fractions import Fraction
import re

from importlib.resources import files
import json

SCALES = {uid: (ref, *map(int, row)) for uid, (ref, *row) in
          json.loads(files(__package__).joinpath("scales.json").read_bytes()).items()}

# The named engine defines its projections using this fixed rational approximation.
_PI = Fraction(json.loads(files(__package__).joinpath("measurement.json").read_bytes())["pi"])


def _expanded(args):
    return any(args[side+"_unit_id"] not in SCALES for side in ("from","to"))


def _catalog_plan(args):
    from .catalog import _scope
    from .uuce import _reference_plan
    return _reference_plan(args["from_unit_id"], args["to_unit_id"], args["quantity_kind"],
                           args["role"], _scope(), args["value"].startswith("-"))


def _scales(args, plan):
    if not plan:
        return {uid: SCALES[uid] for uid in (args["from_unit_id"], args["to_unit_id"])}
    _, doc, a, b = plan
    rows = {}
    for uid, (ref, _, n, d) in zip((args["from_unit_id"],args["to_unit_id"]), (a,b)):
        offset = doc.get("offsets", {}).get(uid, ("0","1"))
        rows[uid] = (ref, int(n), int(d), 0, int(offset[0]), int(offset[1]))
    return rows


def _direct_value(result, args):
    from .catalog import _scope
    from .direct import check_direct, transform
    from .uuce import _release
    scope = _scope()
    source, target = args["from_unit_id"], args["to_unit_id"]
    for inverse, uid, ref in ((False,source,target), (True,target,source)):
        if (uid in scope and scope[uid][0] == ref
                and [args["quantity_kind"],args["role"]] in scope[uid][1]):
            pin = _release("uuce-reference-policy-1.0.0.json")["binding"]["runtime_scope_sha256"]
            check_direct(result, args["value"], args["role"], transform(uid,pin), inverse)
            exact = result["exact"]
            if not exact["pi_power"] and len(exact) == 3:
                return str(Fraction(int(exact["numerator"]), int(exact["denominator"])))
            # Keep the full symbolic expression in the proof. The verified
            # 34-digit projection is safe to render even for roots and logs.
            return result["decimal"]
    raise ValueError("No published reference leg")


def check_reference_steps(gate, args):
    """Bind every recorded reference sample to this pair, role and local scale."""
    route = gate.get("route")
    plan = _catalog_plan(args) if _expanded(args) else None
    if _expanded(args):
        if (gate["capability_id"] != "units.expressions" or route != (plan[0] if plan else None)
                or gate.get("arithmetic_check") != ("reference_factors" if plan else "local_transforms")):
            raise ValueError("Unexpected directory route")
        if plan and any(gate.get(k) != plan[1][k] for k in ("policy_sha256","runtime_scope_sha256","policy_version")):
            raise ValueError("Unexpected factor policy")
    if args["value"].startswith("-") and route != "temperature_reference":
        raise ValueError("Signed temperature requires checked reference samples")
    if not route:
        return
    if (route not in ("common_reference", "temperature_reference", "checked_identity")
            or gate["capability_id"] != "units.expressions"
            or gate["verification_scope"] != "reference_legs_only"
            or not gate["policy_version"]
            or any(not re.fullmatch("[0-9a-f]{64}", gate[key])
                   for key in ("policy_sha256", "runtime_scope_sha256"))):
        raise ValueError("Incomplete reference audit")
    units = [args["from_unit_id"], args["to_unit_id"]]
    if (route == "checked_identity") != (units[0] == units[1]):
        raise ValueError("Incorrect identity route")
    expected = []
    scales = _scales(args, plan)
    for uid in dict.fromkeys(units):
        ref, n, d, power, offset_n, offset_d = scales[uid]
        if ref != gate["reference_unit_id"] or power:
            raise ValueError("Incorrect reference")
        if route == "temperature_reference" and uid == ref:
            continue
        offset = Fraction(offset_n, offset_d) if args["role"] == "point" else 0
        for sample in ((0, 1) if offset else (1,)):
            val = sample * Fraction(n, d) + offset
            expected.append({"from": uid, "to": ref, "value": str(sample), "exact": {
                "numerator": str(val.numerator), "denominator": str(val.denominator), "pi_power": 0}})
    if gate["legs"] != expected:
        raise ValueError("Reference steps differ")


def checked_value(result, args):
    plan = _catalog_plan(args) if _expanded(args) else None
    if not plan and _expanded(args):
        return _direct_value(result, args)
    scales = _scales(args, plan)
    a, b = (scales[args[side+"_unit_id"]] for side in ("from", "to"))
    if a[0] != b[0]:
        raise ValueError("Reference mismatch")
    value = Fraction(args["value"]) * Fraction(a[1], a[2])
    if args["role"] == "point":
        value += Fraction(a[4], a[5]) - Fraction(b[4], b[5])
    value /= Fraction(b[1], b[2])
    power = a[3] - b[3] if value else 0
    exact = result["exact"]
    if (set(exact) != {"numerator", "denominator", "pi_power"}
            or type(exact.get("pi_power")) is not int or exact["pi_power"] != power
            or exact["numerator"] != str(value.numerator) or exact["denominator"] != str(value.denominator)):
        raise ValueError("Exact result disagrees with the pinned transforms")
    projected = value * _PI ** power
    rounded = Context(prec=34, rounding=ROUND_HALF_EVEN).divide(
        Decimal(projected.numerator), Decimal(projected.denominator))
    decimal = result["decimal"]
    if (not isinstance(decimal, str) or len(decimal) > 100
            or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,3})?", decimal)
            or Decimal(decimal) != rounded
            or result["binary64_status"] != "finite" or type(result["binary64"]) not in (int, float)
            # JSON.stringify may print a large binary64 as an integer with
            # fewer significant digits. Compare the decoded IEEE values.
            or float(result["binary64"]) != float(projected)):
        raise ValueError("Projection mismatch")
    if power == 1:
        return ("" if value.numerator == 1 else str(value.numerator)) + "π" + (
            "" if value.denominator == 1 else "/" + str(value.denominator))
    if power == -1:
        return str(value.numerator) + ("/π" if value.denominator == 1 else "/(" + str(value.denominator) + "π)")
    if power:
        raise ValueError("Unsupported symbolic exponent")
    return str(value)


def check_echo(data, args):
    result, gate = data["result"], data["production_preflight"]
    cap, att = gate["capability_id"], gate["attestation_id"]
    expires = gate["expires_at"]
    if (cap not in ("units.convert", "units.expressions") or gate.get("decision") != "ALLOW"
            or gate.get("code") != "IN_POLICY" or gate.get("calculation_version") != "0.1.1"
            or not isinstance(att, str) or not re.fullmatch("[0-9a-f]{64}", att)
            or not isinstance(expires, str) or not expires.endswith("Z")):
        raise ValueError("No matching receipt")
    until = datetime.fromisoformat(expires[:-1]+"+00:00")
    now = datetime.now(timezone.utc)
    if not now < until <= now + timedelta(days=7):
        raise ValueError("Outside receipt lifetime")
    field = "unit_id" if cap == "units.convert" else "expression"
    if (result["input"] != {k: args[k] for k in ("value", "quantity_kind", "role")}
            or any(result[side][field] != args[side+"_unit_id"] for side in ("from", "to"))):
        raise ValueError("Conversion echo differs")
    return result, gate
