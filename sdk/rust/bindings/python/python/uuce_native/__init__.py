"""Native, offline conversion of UUCE registered units."""

import json
import sys
from functools import lru_cache
from dataclasses import dataclass

from ._native import batch_exact_json, batch_float, prepare_array_json
from ._native import CALCULATION_VERSION, FULL_SNAPSHOT, SNAPSHOT, NativeRegistry, full_convert_exact_json

__all__ = ["Registry", "Quantity", "CALCULATION_VERSION", "SNAPSHOT", "FULL_SNAPSHOT", "convert_exact",
           "convert_batch", "prepare_array", "convert_array"]


def convert_exact(request: dict) -> dict:
    """Convert stable IDs using the full, bundled registry. Return symbolic exact output."""
    return json.loads(full_convert_exact_json(json.dumps(request, allow_nan=False)))


def _template(template):
    if (not isinstance(template, dict) or "value" in template or
            any(not isinstance(k, str) or not isinstance(v, str) for k, v in template.items())):
        raise ValueError("Supply one string-field template without value")
    return json.dumps(dict(template, value="0"), allow_nan=False)


def convert_batch(template: dict, values, *, mode="exact"):
    """One checked ID pair. Return exact records or opt-in linear binary64 numbers.

    The template has the fields of convert_exact except value. The entire call
    raises on error, including the first invalid index for a numeric failure.
    """
    if isinstance(values, (str, bytes, dict)):
        raise ValueError("Supply a sequence of values")
    if mode == "exact":
        return json.loads(batch_exact_json(_template(template), values))
    if mode == "binary64":
        np = sys.modules.get("numpy")
        if (np is not None and type(values) is np.ndarray and values.ndim == 1
                and values.dtype == np.float64):
            # Preserve the original list-returning API for ndarray callers.
            return convert_array(template, values).tolist()
        return batch_float(_template(template), values)
    raise ValueError("Use exact or binary64")


def prepare_array(template: dict):
    """Resolve one linear conversion. Call the returned plan with (values, out=None)."""
    request = _template(template)
    import numpy as np
    plan = prepare_array_json(request)

    dtype = np.dtype(np.float64)

    def convert(values, *, out=None):
        """Convert a plain float64 ndarray. Preserve shape and fail before changing out."""
        if type(values) is not np.ndarray or values.dtype != dtype:
            raise TypeError("Expected a plain native float64 ndarray")
        if out is not None:
            if type(out) is not np.ndarray or out.dtype != dtype:
                raise TypeError("Expected a plain native float64 output ndarray")
            if not (out.flags.c_contiguous and out.flags.aligned and out.flags.writeable):
                raise ValueError("Output must be writable, aligned and C-contiguous")
        if not (values.flags.c_contiguous and values.flags.aligned):
            if out is not None and np.shares_memory(values, out):
                raise ValueError("Overlapping arrays require contiguous out=values")
            values = np.require(values, requirements=["C", "A"])
        result = np.empty_like(values) if out is None else out
        plan.apply(values, result, out is None)
        return result

    return convert


@lru_cache(maxsize=64)
def _cached_plan(fields):
    return prepare_array(dict(fields))


def convert_array(template: dict, values, *, out=None):
    """Convert a float64 ndarray. Reuse prepare_array(template) for recurring batches."""
    # Cache only successful plain unit templates. Never keep user-provided
    # reference context, input arrays or outputs. Mutating a template changes its key.
    if type(template) is dict and len(template) == 5:
        fields = tuple(template.items())
        if all(type(k) is str and type(v) is str for k, v in fields):
            return _cached_plan(fields)(values, out=out)
    return prepare_array(template)(values, out=out)


class Registry:
    """Load the digest-checked registry bytes once for repeated conversions."""

    def __init__(self, registry_bytes: bytes):
        self._registry = NativeRegistry(registry_bytes)

    def quantity(self, value: str, unit: str, *, quantity_kind: str, role: str):
        """Keep the declared physical meaning when selecting a target unit."""
        return Quantity(self, value, unit, quantity_kind, role)

    def convert(self, request: dict) -> dict:
        """Return a result or conversion error. Invalid request shapes raise ValueError."""
        encoded = json.dumps(request, allow_nan=False)
        return json.loads(self._registry.convert_json(encoded))


@dataclass(frozen=True)
class Quantity:
    registry: Registry
    value: str
    unit: str
    quantity_kind: str
    role: str

    def to(self, target: str) -> dict:
        """Convert to a stable target unit ID and return the result/error envelope."""
        return self.registry.convert({
            "calculation_version": CALCULATION_VERSION,
            "inputs": {
                "snapshot": SNAPSHOT, "value": self.value, "from_unit_id": self.unit,
                "to_unit_id": target, "quantity_kind": self.quantity_kind, "role": self.role,
            },
        })
