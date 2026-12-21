"""Pinned HTTPS requests and validation of UUCE execution responses."""

import hashlib
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .pack import PackError, parse_json

MAX_RESPONSE_BYTES = 256 * 1024


class ProbeError(RuntimeError):
    """A response could not be obtained or interpreted."""

    def __init__(self, message, *, status=None, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, *, body=None, statuses=(200,), version=None, sha256=None):
    limit = 4 * 1024 * 1024 if sha256 else MAX_RESPONSE_BYTES
    headers = {"Accept": "application/json", "User-Agent": "uuce-agent/0.9.0"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if version is not None:
        headers["CalculatorX-Spec-Version"] = version
    request = Request(
        url, data=None if body is None else json.dumps(body, allow_nan=False).encode("utf-8"),
        headers={**headers, "Cache-Control": "no-cache"},
    )
    try:
        try:
            handle = build_opener(NoRedirect()).open(request, timeout=10)
        except HTTPError as error:
            handle = error
        with handle:
            status = handle.getcode()
            if status not in statuses:
                raise ProbeError(f"Unexpected HTTP {status}", status=status, retry_after=handle.headers.get("Retry-After"))
            raw = handle.read(limit + 1)
    except (URLError, OSError, TimeoutError) as error:
        raise ProbeError(f"HTTPS probe failed: {error}") from error
    if len(raw) > limit:
        raise ProbeError("HTTPS response exceeds its size limit")
    if sha256 and hashlib.sha256(raw).hexdigest() != sha256:
        raise ProbeError("Pinned response digest differs")
    try:
        response = parse_json(raw, "HTTPS response")
    except PackError as error:
        raise ProbeError(str(error)) from error
    if not isinstance(response, dict):
        raise ProbeError("HTTPS response must be a JSON object")
    return status, response


def check_uuce_result(response, version, binding, inputs):
    verification = response.get("verification")
    if (response.get("status") != "success" or response.get("capability_id") != "units.convert"
            or response.get("calculation_version") != version or not isinstance(verification, dict)
            or verification.get("cvp") != "verified" or verification.get("calculation_version") != version
            or verification.get("verification_revision") != binding["verification_revision"]
            or verification.get("evidence_digest") != binding["cvp_core_sha256"]
            or verification.get("execution_projection_sha256") != binding["execution_projection_sha256"]):
        raise ProbeError("Live UUCE CVP binding differs from the approved request")
    result = response.get("result")
    snapshot = {
        "version": binding["registry_version"], "content_digest": binding["definition_sha256"],
        "execution_projection_sha256": binding["execution_projection_sha256"],
        "integrity_manifest_sha256": binding["integrity_manifest_sha256"],
    }
    if (not isinstance(result, dict) or result.get("snapshot") != snapshot
            or result.get("numerical_policy") != binding["numerical_policy"]
            or result.get("input") != {key: inputs[key] for key in ("value", "quantity_kind", "role")}
            or any(not isinstance(result.get(side), dict) or result[side].get("unit_id") != inputs[side + "_unit_id"]
                   for side in ("from", "to"))):
        raise ProbeError("Live UUCE input, units, snapshot or numerical policy differs from the approved request")
    exact = result.get("exact")
    powers = (-1, 0, 1) if inputs["quantity_kind"] in ("plane_angle", "angular_velocity") else (0,)
    numerator = r"-?[0-9]+" if inputs["role"] == "point" and inputs["quantity_kind"] == "temperature" else r"[0-9]+"
    if (not isinstance(exact, dict) or type(exact.get("pi_power")) is not int or exact["pi_power"] not in powers
            or not isinstance(exact.get("numerator"), str) or not re.fullmatch(numerator, exact["numerator"])
            or not isinstance(exact.get("denominator"), str) or not re.fullmatch(r"[1-9][0-9]*", exact["denominator"])
            or not isinstance(result.get("decimal"), str)
            or type(result.get("binary64")) not in (int, float) or result.get("binary64_status") != "finite"):
        raise ProbeError("Invalid UUCE result for the approved scalar conversion")
    return result
