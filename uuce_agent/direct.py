"""Check the direct reference wire result against the frozen expression registry."""
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from importlib.resources import files
import json
import math
import re

from .verification import _PI


@lru_cache(maxsize=1)
def table():
    doc = json.loads(files(__package__).joinpath("reference-transforms.json").read_bytes())
    doc["logs"] = tuple(map(Fraction, doc["logs"]))
    return doc


def transform(uid, scope_digest):
    doc = table()
    if doc["runtime_scope_sha256"] != scope_digest or uid not in doc["index"]:
        return None
    return doc["factors"][doc["index"][uid]]


def _projection(value, base, digits, root):
    """Round from a positive rational or its square root, including subnormals."""
    if not value:
        return 0, 0
    n, d = value.numerator, value.denominator
    exponent = (n.bit_length() - d.bit_length() if base == 2 else len(str(n)) - len(str(d)))
    if n * base ** max(-exponent, 0) < d * base ** max(exponent, 0):
        exponent -= 1
    degree = 2 if root else 1
    unit = exponent // degree - digits + 1
    if base == 2:
        unit = max(-1074, unit)
    n *= base ** (degree * max(-unit, 0))
    d *= base ** (degree * max(unit, 0))
    lower = math.isqrt(n // d) if root else n // d
    distance = n * 2**degree - d * (2 * lower + 1)**degree
    return lower + int(distance > 0 or (not distance and lower % 2)), unit


def check_direct(result, value, role, row, inverse):
    n, d, twice_pi, radical, ln2, ln3, ln10, shift, div = row
    factor = Fraction(int(n), int(d))
    amount = Fraction(value)
    offset = Fraction(int(shift), int(div)) if role == "point" else 0
    if radical:
        amount *= amount
    coefficient = (amount - offset) / factor if inverse else amount * factor + offset
    direction = (-1 if inverse else 1) if coefficient else 0
    pi = direction * twice_pi
    whole = math.trunc(pi / 2)
    residual = pi - 2 * whole
    root = bool(coefficient and (radical or residual))
    if residual and not radical:
        coefficient *= abs(coefficient)
    expected = dict(numerator=str(coefficient.numerator), denominator=str(coefficient.denominator),
                    pi_power=whole)
    if root:
        expected["square_root"] = True
    if residual:
        expected["radicand_pi_power"] = residual
    degree = 2 if root else 1
    projected = abs(coefficient) * _PI ** (whole * degree + residual)
    for label, power, log in zip(("ln2_power", "ln3_power", "ln10_power"), (ln2, ln3, ln10), table()["logs"]):
        if direction and power:
            expected[label] = direction * power
            projected *= log ** (degree * direction * power)
    exact = result["exact"]
    if exact != expected or any(type(exact[k]) is not type(v) for k, v in expected.items()):
        raise ValueError("Direct exact mismatch")
    sign = -1 if coefficient < 0 else 1
    mantissa, unit = _projection(projected, 10, 34, root)
    decimal = result["decimal"]
    if (not isinstance(decimal, str) or len(decimal) > 100
            or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,3})?", decimal)
            or Decimal(decimal) != Decimal(f"{sign * mantissa}e{unit}")):
        raise ValueError("Direct decimal mismatch")
    mantissa, unit = _projection(projected, 2, 53, root)
    try:
        binary = math.ldexp(sign * mantissa, unit)
        status = "underflow" if not binary and projected else "finite"
    except OverflowError:
        status, binary = "overflow", None
    if result["binary64_status"] != status or (
            (type(result["binary64"]) not in (int, float) or float(result["binary64"]) != binary)
            if status == "finite" else result["binary64"] is not None):
        raise ValueError("Direct binary64 mismatch")
