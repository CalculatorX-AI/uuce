"""Local expression conversion using the published Node.js replay artifact."""

import hashlib
import re
from functools import lru_cache
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


@lru_cache(maxsize=1)
def _pint():
    return json.loads(Path(__file__).with_name("pint-0.26.2.json").read_bytes())


def _adapt(request):
    if (request["syntax"] != "pint-0.26.2" or request["snapshot"] != _pint()["snapshot"] or
            not all(isinstance(request.get(k), str) and len(request[k]) <= 160 for k in ("from", "to"))):
        return request
    profile = _pint()
    def expand(text):
        text = re.sub(r"[A-Za-z][A-Za-z0-9_]*", lambda m: profile["aliases"].get(m[0], m[0]), text)
        return re.sub(r"\*\*(?=\s*[-+]?[0-9])", "^", text)
    a, b = (expand(request[k]) for k in ("from", "to"))
    pair = [profile["direct"].get(x.strip()) for x in (a, b)]
    if request.get("role") == "scalar" and all(r and r[0] == request.get("quantity_kind") for r in pair):
        return {**request, "syntax":"uuce-expression-1", "from":pair[0][1], "to":pair[1][1]}
    return {**request, "from":a, "to":b}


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
        adapted = list(map(_adapt, requests))
        process = subprocess.run(
            ["node", str(self._module)], input=json.dumps(adapted), text=True,
            capture_output=True, check=True,
        )
        answers = json.loads(process.stdout)
        for original, actual, answer in zip(requests, adapted, answers):
            if original != actual and "result" in answer:
                result = answer["result"]
                result["source_adapter"] = dict(version="1", **{k:actual[k] for k in ("syntax","from","to")})
                result["syntax"] = original["syntax"]
                for side in ("from", "to"):
                    result[side]["expression"] = original[side]
        return answers

    def convert(self, value, source, target, *, quantity_kind, role):
        return self.convert_many([{
            "value": value, "from": source, "to": target, "quantity_kind": quantity_kind, "role": role,
        }])[0]
