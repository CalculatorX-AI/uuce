"""Application client for the versioned CalculatorX UUCE preflight contract."""

import hashlib
import json
import math
import re
import unicodedata
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from .live import ProbeError, check_uuce_result, request_json
from .pack import SHA256, load_pack
from .reference import decimal34
from .numbers import amount, signed_error
from .verification import SCALES, checked_value
from .direct import transform, check_direct
from .preflight import ORIGIN, USE_CASE, VALUE, _receipt_expiry, approve, pinned_binding

CALCULATION_VERSION = "0.1.1"
CONVERSION_PATH = "/api/v1/units/convert"
BINDING_FIELDS = {
    "profile", "verification_revision", "cvp_core_sha256", "registry_version",
    "definition_sha256", "execution_projection_sha256", "integrity_manifest_sha256", "numerical_policy",
}
INPUT_FIELDS = {"value", "from_unit_id", "to_unit_id", "quantity_kind", "role", "snapshot"}


class UuceError(RuntimeError):
    def __init__(self, message, *, decision=None, code=None, status=None, retry_after=None):
        super().__init__(message)
        self.decision = decision
        self.code = code
        self.status = status
        self.retry_after = retry_after


def binding_from_release(pack, release_record, *, manifest_sha256):
    """Resolve pins from an authenticated pack and a separately trusted release record."""
    manifest, digest = load_pack(Path(pack), manifest_sha256=manifest_sha256)
    return pinned_binding(Path(release_record), manifest, digest)


def _verify_arithmetic(result, inputs):
    try:
        checked_value(result, inputs)
    except (ArithmeticError, KeyError, TypeError, ValueError, AttributeError) as error:
        raise UuceError("Result differs from the pinned transforms", code="RESULT_MISMATCH") from error


def _convert_named(inputs: dict[str, str], *, binding: dict[str, str], use_case: str, policy=None) -> dict:
    """Run an explicitly low-risk conversion only after production approval."""
    if use_case != USE_CASE:
        raise UuceError("Confirm standalone_low_risk before requesting a conversion",
                        decision="NEED_CONTEXT", code="CONTEXT_REQUIRED")
    inputs, binding = dict(inputs), dict(binding)
    if (set(binding) != BINDING_FIELDS or any(not isinstance(pin, str) or not pin for pin in binding.values())
            or any(not SHA256.fullmatch(pin) for name, pin in binding.items() if name.endswith("_sha256"))):
        raise UuceError("Supply a complete, independently trusted UUCE binding", code="INVALID_TRUST_PIN")
    if set(inputs) != INPUT_FIELDS or any(not isinstance(value, str) or not value for value in inputs.values()):
        raise UuceError("Supply explicit unit IDs, decimal text, quantity kind, role and snapshot", code="INVALID_INPUT")
    gate = {}
    try:
        receipt = approve(CALCULATION_VERSION, binding, inputs, gate, policy=policy)
        _, response = request_json(
            ORIGIN + CONVERSION_PATH, body={"calculation_version": CALCULATION_VERSION, "inputs": inputs},
            version=CALCULATION_VERSION,
        )
        result = check_uuce_result(response, CALCULATION_VERSION, binding, inputs)
        _verify_arithmetic(result, inputs)
        _receipt_expiry(receipt, CALCULATION_VERSION, binding)
    except ProbeError as error:
        decision = gate.get("decision") if gate.get("decision") != "ALLOW" else None
        code = gate.get("code") if decision in ("DENY", "NEED_CONTEXT") else None
        if error.status == 429:
            code = "RATE_LIMITED"
        raise UuceError(str(error), decision=decision, code=code,
                        status=error.status, retry_after=error.retry_after) from error
    gate.update(arithmetic_check="local_transforms", capability_id="units.convert", calculation_version=CALCULATION_VERSION)
    return {"result": result, "production_preflight": gate}


@lru_cache(maxsize=2)
def _release(filename):
    return json.loads(Path(__file__).with_name(filename).read_bytes())


@lru_cache(maxsize=1)
def _reference_scope():
    pins = _release("uuce-reference-policy-1.0.0.json")["binding"]
    path = f"/data/units/{pins['registry_version']}/expression-reference-scope-v1.json"
    _, scope = request_json(ORIGIN + path, sha256=pins["runtime_scope_sha256"])
    if scope.get("coverage_sha256") != pins["coverage_sha256"] or not isinstance(scope.get("units"), dict):
        raise ProbeError("Invalid pinned expression reference scope")
    return scope["units"]


def _reference_context(kind):
    if kind.startswith("international_unit_activity") or kind == "reciprocal_international_unit_activity":
        return "iu_reference"
    if kind in ("arbitrary_unit", "reciprocal_arbitrary_unit"):
        return "arbitrary_unit_reference"
    return None


def _reference_result(source, target, echo, context, receipt, policy):
    binding, version, capability = policy["binding"], policy["calculation_version"], policy["capability_id"]
    _receipt_expiry(receipt, version, binding, capability)
    _, response = request_json(ORIGIN + "/api/v1/units/expressions/reference", version=version, body={
        "calculation_version": version, "inputs": {**echo, "from": source, "to": target, **context},
    })
    result = response.get("result")
    if (response.get("status") != "success" or response.get("capability_id") != capability
            or response.get("calculation_version") != version or response.get("coverage_sha256") != binding["coverage_sha256"]
            or not isinstance(result, dict) or result.get("syntax") != "uuce-expression-1"
            or result.get("snapshot") != {"version": binding["registry_version"], "content_digest": binding["definition_sha256"]}
            or result.get("input") != echo or any(result.get(k) != v for k, v in context.items())
            or any(not isinstance(result.get(k), dict) or result[k].get("expression") != v
                   for k, v in (("from", source), ("to", target)))):
        raise ProbeError("Reference conversion differs from the approved request or snapshot")
    exact = result.get("exact")
    if (not isinstance(exact, dict) or not isinstance(exact.get("numerator"), str)
            or not re.fullmatch(r"-?[0-9]+", exact["numerator"]) or not isinstance(exact.get("denominator"), str)
            or not re.fullmatch(r"[1-9][0-9]*", exact["denominator"]) or type(exact.get("pi_power")) is not int
            or not isinstance(result.get("decimal"), str)):
        raise ProbeError("Invalid exact reference result")
    number, status = result.get("binary64"), result.get("binary64_status")
    if not ((status == "finite" and type(number) in (float, int) and math.isfinite(number))
            or (number is None and status in ("underflow", "overflow"))):
        raise ProbeError("Invalid binary64 reference result")
    _receipt_expiry(receipt, version, binding, capability)
    return result


@lru_cache(maxsize=2)
def _factor_policy(filename):
    doc = _release(filename)
    unsigned = {key: item for key, item in doc.items() if key != "policy_sha256"}
    digest = hashlib.sha256(json.dumps(unsigned, separators=(",", ":")).encode()).hexdigest()
    if (doc["policy_sha256"] != digest or doc["runtime_scope_sha256"] !=
            _release("uuce-reference-policy-1.0.0.json")["binding"]["runtime_scope_sha256"]):
        raise ProbeError("Reference factor policy differs from the pinned scope")
    return doc, {uid: (ref, kind, n, d) for uid, ref, kind, n, d in doc["rows"]}


def _reference_plan(source, target, kind, role, scope, signed=False):
    if kind == "temperature":
        if source == target or role not in ("point", "interval"):
            return None
        route = "temperature_reference"
    elif role == "scalar":
        route = "checked_identity" if source == target else "common_reference"
    else:
        return None
    doc, rows = _factor_policy("uuce-common-reference-1.0.0.json" if route == "common_reference"
                               else "uuce-reference-extensions-1.2.0.json")
    if signed:
        if kind != "temperature" or not {source, target} <= set(doc["signed_temperatures"]):
            return None
    elif kind == "temperature":
        if "cx:K" in (source, target):
            return None
        for uid, other in ((source, target), (target, source)):
            if uid in doc["offsets"] and other not in doc["affine_partners"]:
                return None
    a, b = rows.get(source), rows.get(target)
    if not a or not b or a[:2] != b[:2] or a[1] != kind:
        return None
    if all(uid in scope and scope[uid][0] == a[0] and [kind, role] in scope[uid][1]
           for uid in (source, target, a[0])):
        return route, doc, a, b
    return None


def _derived_result(source, target, echo, plan, receipt, policy):
    """Only the reference checks are server executions. Project the local fraction once."""
    route, doc, a, b = plan
    legs = []
    ratio = Fraction(echo["value"])
    checks = [(source, a)] if route == "checked_identity" else [(source, a), (target, b)]
    for uid, (ref, _, n, d) in checks:
        scale = Fraction(int(n), int(d))
        shift = doc.get("offsets", {}).get(uid) if echo["role"] == "point" else None
        offset = Fraction(*map(int, shift)) if shift else Fraction()
        # A single sample cannot distinguish an offset from a different slope.
        for value in (() if uid == ref and route == "temperature_reference" else ("0", "1") if shift else ("1",)):
            leg = _reference_result(uid, ref, {**echo, "value": value}, {}, receipt, policy)
            expected = int(value) * scale + offset
            exact = {"numerator": str(expected.numerator), "denominator": str(expected.denominator), "pi_power": 0}
            if leg["exact"] != exact:
                raise ProbeError("Reference factor differs from the pinned linear scale or offset")
            legs.append({"from": uid, "to": ref, "value": value, "exact": exact})
        if route != "checked_identity":
            ratio = ratio * scale + offset if uid == source else (ratio - offset) / scale
    result = {
        "syntax": "uuce-expression-1", "snapshot": leg["snapshot"], "input": echo,
        "from": {"expression": source}, "to": {"expression": target},
        "exact": {"numerator": str(ratio.numerator), "denominator": str(ratio.denominator), "pi_power": 0},
        "decimal": decimal34(ratio), "binary64": float(ratio), "binary64_status": "finite",
    }
    return result, {
        "route": route, "verification_scope": "reference_legs_only",
        "reference_unit_id": a[0], "legs": legs, "policy_version": doc["policy_version"],
        "policy_sha256": doc["policy_sha256"], "runtime_scope_sha256": doc["runtime_scope_sha256"],
    }


def _convert_reference(inputs, *, allow_extensions=False):
    policy = _release("uuce-reference-policy-1.0.0.json")
    binding, version, capability = policy["binding"], policy["calculation_version"], policy["capability_id"]
    if inputs["snapshot"] != binding["registry_version"]:
        raise UuceError("Unsupported reference snapshot", code="SNAPSHOT_MISMATCH")
    kind, role, value = (inputs[k] for k in ("quantity_kind", "role", "value"))
    signed = value.startswith("-")
    if signed and allow_extensions and amount(value) == value:
        error = signed_error(value, inputs["from_unit_id"], inputs["to_unit_id"], kind, role)
        if error:
            raise UuceError("Signed temperature outside policy", decision="DENY", code=error)
    elif not VALUE.fullmatch(value) or Decimal(value) > 1000000:
        raise UuceError("Value outside automatic policy", decision="DENY", code="VALUE_OUTSIDE_POLICY")
    source, target = inputs["from_unit_id"], inputs["to_unit_id"]
    field = _reference_context(kind)
    if set(inputs) - INPUT_FIELDS - ({field} if field else set()):
        raise UuceError("Unexpected reference context", code="INVALID_INPUT")
    context = {}
    if field:
        ref = inputs.get(field, "")
        if not ref or ref.strip() != ref or len(ref.encode("utf-16le", errors="surrogatepass")) > 256 or any(
            unicodedata.category(c) in ("Cc", "Cs") for c in ref
        ):
            raise UuceError(f"Supply {field}", decision="NEED_CONTEXT", code="CONTEXT_REQUIRED")
        context[field] = ref
    echo = {"quantity_kind": kind, "role": role, "value": value}
    try:
        scope = _reference_scope()
        plan = _reference_plan(source, target, kind, role, scope, signed) if allow_extensions else None
        if signed and not plan:
            raise UuceError("No signed reference route", decision="DENY", code="OUTSIDE_COVERAGE")
        if not plan and not any(unit in scope and scope[unit][0] == reference and [kind, role] in scope[unit][1]
                   for unit, reference in ((source, target), (target, source))):
            reasons = policy.get("deferred_reasons", {})
            message = reasons.get(source) or reasons.get(target)
            if not message:
                message = "No direct reference conversion covers this pair, quantity kind and role."
                for unit in dict.fromkeys((source, target)):
                    if unit in scope and [kind, role] in scope[unit][1]:
                        message += f" The listed reference for {unit} is {scope[unit][0]}."
            raise UuceError(message, decision="DENY", code="OUTSIDE_COVERAGE")
        local = source in SCALES and target in SCALES
        if not plan:
            inverse = not (source in scope and scope[source][0] == target and [kind, role] in scope[source][1])
            row = transform(target if inverse else source, binding["runtime_scope_sha256"])
            if row is None:
                raise UuceError("Missing pinned reference transform", code="LOCAL_CHECK_UNAVAILABLE")
        _, receipt = request_json(ORIGIN + f"/api/v1/cvp/receipt?capability_id={capability}&calculation_version={version}")
        _receipt_expiry(receipt, version, binding, capability)
        if plan:
            result, audit = _derived_result(source, target, echo, plan, receipt, policy)
        else:
            result = _reference_result(source, target, echo, context, receipt, policy)
            try:
                check_direct(result, value, role, row, inverse)
            except (ArithmeticError, KeyError, TypeError, ValueError) as error:
                raise UuceError("Reference result differs from the pinned transform", code="RESULT_MISMATCH") from error
            audit = {"policy_version": "1.0.0", "policy_sha256": binding["runtime_scope_sha256"]}
        if plan and local:
            _verify_arithmetic(result, inputs)
        audit["arithmetic_check"] = "local_transforms" if local or not plan else "reference_factors"
        _receipt_expiry(receipt, version, binding, capability)
    except ProbeError as error:
        raise UuceError(str(error), code="RATE_LIMITED" if error.status == 429 else None,
                        status=error.status, retry_after=error.retry_after) from error
    return {"result": result, "production_preflight": {
        "decision": "ALLOW", "code": "IN_POLICY", "capability_id": capability, "calculation_version": version,
        **audit,
        "attestation_id": receipt["attestation_id"], "expires_at": receipt["expires_at"],
    }}


def convert_units(inputs: dict[str, str], *, use_case: str, binding=None, policy=None, require_local_check=False) -> dict:
    """Honor explicit pins, otherwise prefer a reviewed named pair, then its reference route."""
    if use_case != USE_CASE:
        raise UuceError("Confirm standalone_low_risk", decision="NEED_CONTEXT", code="CONTEXT_REQUIRED")
    if type(require_local_check) is not bool:
        raise UuceError("require_local_check must be boolean", code="INVALID_INPUT")
    inputs = dict(inputs)
    if inputs.get("quantity_kind") == "temperature" and inputs.get("role") in (None, ""):
        raise UuceError("Specify point for a temperature reading or interval for a difference",
                        decision="NEED_CONTEXT", code="CONTEXT_REQUIRED")
    required = INPUT_FIELDS - {"snapshot"}
    if not required <= inputs.keys() or any(not isinstance(v, str) or not v for v in inputs.values()):
        raise UuceError("Supply explicit unit IDs, decimal text, quantity kind and role", code="INVALID_INPUT")
    if binding is None and policy is None and "snapshot" not in inputs:
        value = amount(inputs["value"])
        if value is None:
            raise UuceError("Value outside automatic policy", decision="DENY", code="VALUE_OUTSIDE_POLICY")
        inputs["value"] = value
    named = _release("uuce-agent-policy-1.2.0.json")
    expression = _release("uuce-reference-policy-1.0.0.json")["binding"]
    if binding is not None or policy is not None:
        if binding == expression and policy is None:
            inputs.setdefault("snapshot", expression["registry_version"])
            return _convert_reference(inputs)
        selected = binding
        if selected is None and isinstance(policy, dict):
            selected = policy.get("binding")
        if not isinstance(selected, dict):
            raise UuceError("Supply a valid binding", code="INVALID_TRUST_PIN")
        inputs.setdefault("snapshot", selected.get("registry_version"))
        return _convert_named(inputs, binding=selected, use_case=use_case, policy=policy)
    units = named["groups"].get(inputs["quantity_kind"], ())
    named_pair = (not inputs["value"].startswith("-") and inputs["from_unit_id"] != inputs["to_unit_id"] and
                  all(inputs[k] in units for k in ("from_unit_id", "to_unit_id")) and
                  inputs["role"] in (("point", "interval") if inputs["quantity_kind"] == "temperature" else ("scalar",)))
    allow_extensions = "snapshot" not in inputs
    inputs.setdefault("snapshot", named["binding"]["registry_version"] if named_pair else expression["registry_version"])
    if inputs["snapshot"] == named["binding"]["registry_version"]:
        return _convert_named(inputs, binding=named["binding"], use_case=use_case)
    return _convert_reference(inputs, allow_extensions=allow_extensions)
