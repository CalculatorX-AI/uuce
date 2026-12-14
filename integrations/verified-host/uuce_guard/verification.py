"""Independent result check using the release's local conversion table."""
from decimal import Context, Decimal, ROUND_HALF_EVEN
from fractions import Fraction
import re

from .scales import SCALES

# The named engine defines its projections using this fixed rational approximation.
_PI = Fraction("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")


def check_reference_steps(gate, args):
    """Bind every recorded reference sample to this pair, role and local scale."""
    route = gate.get("route")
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
    for uid in dict.fromkeys(units):
        ref, n, d, power, offset_n, offset_d = SCALES[uid]
        if ref != gate["reference_unit_id"] or power:
            raise ValueError("Incorrect reference")
        offset = Fraction(offset_n, offset_d) if args["role"] == "point" else 0
        for sample in ((0, 1) if offset else (1,)):
            val = sample * Fraction(n, d) + offset
            expected.append({"from": uid, "to": ref, "value": str(sample), "exact": {
                "numerator": str(val.numerator), "denominator": str(val.denominator), "pi_power": 0}})
    if gate["legs"] != expected:
        raise ValueError("Reference steps differ")


def checked_value(result, args):
    a, b = (SCALES[args[side+"_unit_id"]] for side in ("from", "to"))
    if a[0] != b[0]:
        raise ValueError("Reference mismatch")
    value = Fraction(args["value"]) * Fraction(a[1], a[2])
    if args["role"] == "point":
        value += Fraction(a[4], a[5]) - Fraction(b[4], b[5])
    value /= Fraction(b[1], b[2])
    power = a[3] - b[3] if value else 0
    exact = result["exact"]
    if (type(exact.get("pi_power")) is not int or exact["pi_power"] != power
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
            or result["binary64"] != float(projected)):
        raise ValueError("Projection mismatch")
    if power == 1:
        return ("" if value.numerator == 1 else str(value.numerator)) + "π" + (
            "" if value.denominator == 1 else "/" + str(value.denominator))
    if power == -1:
        return str(value.numerator) + ("/π" if value.denominator == 1 else "/(" + str(value.denominator) + "π)")
    if power:
        raise ValueError("Unsupported symbolic exponent")
    return str(value)
