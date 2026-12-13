"""Local expression conversion using the published Node.js replay artifact."""

import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


class ExpressionRegistry:
    """Use as a context manager. Supply the executable digest from a trusted release."""

    def __init__(self, executable, *, sha256, snapshot, syntax="uuce-expression-1"):
        data = Path(executable).read_bytes()
        if hashlib.sha256(data).hexdigest() != sha256:
            raise ValueError("Expression executable differs from the expected SHA-256")
        self._directory = TemporaryDirectory()
        self._module = Path(self._directory.name, "expressions.mjs").resolve()
        self._module.write_bytes(data)
        self.snapshot = snapshot
        self.syntax = syntax

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._directory.cleanup()

    def convert_many(self, inputs):
        """Return ordered result/error envelopes from one Node process."""
        requests = []
        for item in inputs:
            if item.get("snapshot", self.snapshot) != self.snapshot or item.get("syntax", self.syntax) != self.syntax:
                raise ValueError("Input snapshot or syntax differs from this registry")
            requests.append({**item, "snapshot": self.snapshot, "syntax": self.syntax})
        process = subprocess.run(
            ["node", str(self._module)], input=json.dumps(requests), text=True,
            capture_output=True, check=True,
        )
        return json.loads(process.stdout)

    def convert(self, value, source, target, *, quantity_kind, role):
        return self.convert_many([{
            "value": value, "from": source, "to": target, "quantity_kind": quantity_kind, "role": role,
        }])[0]
