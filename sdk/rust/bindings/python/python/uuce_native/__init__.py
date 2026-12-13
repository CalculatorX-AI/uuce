"""Native, offline conversion of UUCE registered units."""

import json
from dataclasses import dataclass

from ._native import CALCULATION_VERSION, FULL_SNAPSHOT, SNAPSHOT, NativeRegistry, full_convert_exact_json

__all__ = ["Registry", "Quantity", "CALCULATION_VERSION", "SNAPSHOT", "FULL_SNAPSHOT", "convert_exact"]


def convert_exact(request: dict) -> dict:
    """Convert stable IDs using the full, bundled registry. Return symbolic exact output."""
    return json.loads(full_convert_exact_json(json.dumps(request, allow_nan=False)))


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
