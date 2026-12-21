"""Bounded, lossless input normalization before any policy or network call."""
from decimal import Decimal
import re

from .preflight import VALUE

NUMBER = r"[-−]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?"
_SIGNED_UNITS = {"cx:degC", "cx:degF", "cx:K"}


def amount(text):
    """Return a plain decimal, preserving literal decimals. Never round into scope."""
    if (not isinstance(text, str) or len(text) > 96 or not re.fullmatch(NUMBER, text)
            or re.match(r"[-−]?0[0-9]", text)):
        return None
    text = text.replace("−", "-")
    if "e" in text.lower():
        text = format(Decimal(text), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
    size = text.removeprefix("-")
    if not VALUE.fullmatch(size) or Decimal(size) > 1000000:
        return None
    return size if Decimal(size) == 0 else text


def signed_error(value, source, target, kind, role):
    if not value.startswith("-"):
        return None
    if (kind != "temperature" or source == target or source not in _SIGNED_UNITS or target not in _SIGNED_UNITS
            or role not in ("interval", "point")):
        return "VALUE_OUTSIDE_POLICY"
    floor = {"cx:degC": "-273.15", "cx:degF": "-459.67", "cx:K": "0"}
    if role == "point" and Decimal(value) < Decimal(floor[source]):
        return "BELOW_ABSOLUTE_ZERO"
    return None
