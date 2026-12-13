"""Pinned wire constants and the final decimal projection of a local fraction."""

import re
from decimal import Context, Decimal, ROUND_HALF_EVEN

UNIT_ID = re.compile(r"cx:[A-Za-z0-9_.-]{1,124}\Z")
UUCE_POLICY = "uuce-rational-pi-decimal34-v1"


def decimal34(value):
    if not value:
        return "0"
    context = Context(prec=34, rounding=ROUND_HALF_EVEN)
    decimal = context.divide(Decimal(value.numerator), Decimal(value.denominator))
    mantissa, exponent = format(decimal, "e").split("e")
    if "." in mantissa:
        mantissa = mantissa.rstrip("0").rstrip(".")
    return f"{mantissa}e{int(exponent)}"
