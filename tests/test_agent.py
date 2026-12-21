import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from uuce_agent.live import ProbeError
from uuce_agent.preflight import ORIGIN, PREFLIGHT_CONTRACT, RECEIPT_CONTRACT
from uuce_agent import UuceError, convert_units

ROOT = Path(__file__).resolve().parents[1]


class AgentTest(unittest.TestCase):
    def production_fixture(self):
        default_policy = json.loads((ROOT / "uuce_agent/uuce-agent-policy-1.2.0.json").read_bytes())
        binding = default_policy["binding"]
        case = {"inputs": {"from_unit_id": "cx:m", "to_unit_id": "cx:ft_i", "value": "2",
                           "quantity_kind": "length", "role": "scalar", "snapshot": binding["registry_version"]}}
        now = datetime.now(timezone.utc).replace(microsecond=0)
        stamp = lambda time: time.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        receipt = {
            "contract": RECEIPT_CONTRACT, "issuer": ORIGIN, "capability_id": "units.convert",
            "calculation_version": "0.1.1", "verification_status": "VERIFIED", "production_freshness": "CURRENT", "binding": binding,
            "attestation_id": "b" * 64, "checked_at": stamp(now - timedelta(hours=1)),
            "expires_at": stamp(now + timedelta(days=7, hours=-1)),
        }
        reply = {
            "contract": PREFLIGHT_CONTRACT, "policy_version": "1.2.0",
            "policy_sha256": default_policy["policy_sha256"], "decision": "ALLOW", "code": "IN_POLICY",
            "receipt": receipt, "execute": {"method": "POST", "path": "/api/v1/units/convert",
                                            "body": {"calculation_version": "0.1.1", "inputs": case["inputs"]}},
        }
        return case, receipt, reply

    def test_sdk_requires_context_and_preserves_rate_limit_details(self):
        case, receipt, reply = self.production_fixture()
        pins = receipt["binding"]
        with patch("uuce_agent.uuce.approve") as approve:
            with self.assertRaises(UuceError) as error:
                convert_units(case["inputs"], binding=pins, use_case="")
            self.assertEqual(error.exception.decision, "NEED_CONTEXT")
            approve.assert_not_called()
        with patch("uuce_agent.preflight.request_json", side_effect=[(200, receipt), (200, reply)]), \
                patch("uuce_agent.uuce.request_json", side_effect=ProbeError("rate limited", status=429, retry_after="7")):
            with self.assertRaises(UuceError) as error:
                convert_units(case["inputs"], binding=pins, use_case="standalone_low_risk")
        self.assertEqual((error.exception.code, error.exception.retry_after), ("RATE_LIMITED", "7"))

    def test_sdk_propagates_denial_without_converting(self):
        case, receipt, reply = self.production_fixture()
        denied = {**reply, "decision": "DENY", "code": "CONVERSION_OUTSIDE_POLICY"}
        with patch("uuce_agent.preflight.request_json", side_effect=[(200, receipt), (200, denied)]), \
                patch("uuce_agent.uuce.request_json") as execute:
            with self.assertRaises(UuceError) as error:
                convert_units(case["inputs"], binding=receipt["binding"], use_case="standalone_low_risk")
            execute.assert_not_called()
        self.assertEqual((error.exception.decision, error.exception.code), ("DENY", "CONVERSION_OUTSIDE_POLICY"))

    def test_default_sdk_checks_new_quantity_roles_and_exact_results(self):
        case, receipt, approval = self.production_fixture()
        binding = receipt["binding"]
        for kind, role, source, target, numerator, denominator, power, value in (
            ("mass", "scalar", "cx:kg", "cx:g", "2000", "1", 0, 2000),
            ("temperature", "point", "cx:K", "cx:degC", "-5423", "20", 0, -271.15),
            ("temperature", "interval", "cx:K", "cx:degC", "2", "1", 0, 2),
            ("angular_velocity", "scalar", "cx:rpm", "cx:rad_s", "1", "15", 1, 0.20943951023931956),
        ):
            inputs = {
                **case["inputs"], "value": "2", "quantity_kind": kind, "role": role,
                "from_unit_id": source, "to_unit_id": target,
            }
            envelope = {"calculation_version": "0.1.1", "inputs": inputs}
            gate = {**approval, "execute": {**approval["execute"], "body": envelope}}
            exact = {"numerator": numerator, "denominator": denominator, "pi_power": power}
            response = {
                "status": "success", "capability_id": "units.convert", "calculation_version": "0.1.1",
                "verification": {
                    "cvp": "verified", "calculation_version": "0.1.1",
                    "verification_revision": binding["verification_revision"],
                    "evidence_digest": binding["cvp_core_sha256"],
                    "execution_projection_sha256": binding["execution_projection_sha256"],
                },
                "result": {
                    "exact": exact, "decimal": "0.2094395102393195492308428922186335" if power else str(value), "binary64": value, "binary64_status": "finite",
                    "numerical_policy": binding["numerical_policy"],
                    "input": {"value": "2", "quantity_kind": kind, "role": role},
                    "from": {"unit_id": source}, "to": {"unit_id": target},
                    "snapshot": {
                        "version": binding["registry_version"], "content_digest": binding["definition_sha256"],
                        "execution_projection_sha256": binding["execution_projection_sha256"],
                        "integrity_manifest_sha256": binding["integrity_manifest_sha256"],
                    },
                },
            }
            preflight = patch("uuce_agent.preflight.request_json", side_effect=[(200, receipt), (200, gate)])
            execute = patch("uuce_agent.uuce.request_json", return_value=(200, response))
            with self.subTest(kind=kind, role=role), preflight as request, execute:
                converted = convert_units(inputs, binding=binding, use_case="standalone_low_risk")
                self.assertEqual(request.call_args.kwargs["body"]["policy_version"], "1.2.0")
                self.assertEqual(converted["result"]["exact"], exact)
                self.assertEqual(converted["production_preflight"]["arithmetic_check"], "local_transforms")
            for mutation in (dict(decimal="42"), dict(binary64=42),
                             dict(exact=dict(exact, pi_power=-power) if power else dict(exact, numerator="42")),
                             dict(decimal="42", binary64=42, exact=dict(numerator="42", denominator="1", pi_power=0))):
                with self.subTest(kind=kind, mutation=mutation), patch(
                        "uuce_agent.preflight.request_json", side_effect=[(200, receipt), (200, gate)]), patch(
                        "uuce_agent.uuce.request_json", return_value=(200, dict(response, result={**response["result"], **mutation}))):
                    with self.assertRaises(UuceError) as error:
                        convert_units(inputs, use_case="standalone_low_risk")
                    self.assertEqual(error.exception.code, "RESULT_MISMATCH")

    def test_expires_during_execution(self):
        case, receipt, reply = self.production_fixture()
        with patch("uuce_agent.preflight.request_json", side_effect=[(200, receipt), (200, reply)]), patch(
                "uuce_agent.uuce.request_json", return_value=(200, {})), patch(
                "uuce_agent.uuce.check_uuce_result", return_value={
                    "decimal": "6.561679790026246719160104986876640",
                    "binary64": 2500/381, "binary64_status": "finite",
                    "exact": {"numerator": "2500", "denominator": "381", "pi_power": 0}}), patch(
                "uuce_agent.preflight.datetime", wraps=datetime) as clock:
            now = datetime.now(timezone.utc)
            clock.now.side_effect = [now, now, now + timedelta(days=7)]
            with self.assertRaisesRegex(UuceError, "expired"):
                convert_units(case["inputs"], use_case="standalone_low_risk")

    def test_explicit_receipt_status_required(self):
        for key in ("verification_status", "production_freshness"):
            for value in (None, "", "FAILED", "missing"):
                case, receipt, reply = self.production_fixture()
                if value == "missing":
                    del receipt[key]
                else:
                    receipt[key] = value
                with patch("uuce_agent.preflight.request_json", return_value=(200, receipt)) as preflight, patch(
                        "uuce_agent.uuce.request_json") as execute:
                    with self.assertRaisesRegex(UuceError, "receipt"):
                        convert_units(case["inputs"], use_case="standalone_low_risk")
                    preflight.assert_called_once()
                    execute.assert_not_called()

    def test_explicit_legacy_policy_keeps_the_original_contract(self):
        case, receipt, reply = self.production_fixture()
        legacy = json.loads((ROOT / "releases/uuce-agent-policy-1.0.0.json").read_bytes())
        reply.pop("policy_sha256")
        reply.update(policy_version="1.0.0", decision="DENY", code="CONVERSION_OUTSIDE_POLICY")
        preflight = patch("uuce_agent.preflight.request_json", side_effect=[(200, receipt), (200, reply)])
        mass = {**case["inputs"], "from_unit_id": "cx:kg", "to_unit_id": "cx:g", "quantity_kind": "mass"}
        with preflight as request, patch("uuce_agent.uuce.request_json") as execute:
            with self.assertRaises(UuceError) as error:
                convert_units(mass, binding=receipt["binding"], use_case="standalone_low_risk", policy=legacy)
        self.assertEqual(error.exception.code, "CONVERSION_OUTSIDE_POLICY")
        self.assertEqual(request.call_args.kwargs["body"]["policy_version"], "1.0.0")
        self.assertNotIn("policy_sha256", request.call_args.kwargs["body"])
        execute.assert_not_called()

    def test_expanded_policy_pins_gate_sdk(self):
        case, receipt, reply = self.production_fixture()
        policy = json.loads((ROOT / "releases/uuce-agent-policy-1.1.0.json").read_bytes())
        policy["binding"] = receipt["binding"]
        digest = policy["policy_sha256"]
        expanded_reply = {**reply, "policy_version": "1.1.0", "policy_sha256": digest}
        mass = {**case["inputs"], "from_unit_id": "cx:kg", "to_unit_id": "cx:g", "quantity_kind": "mass"}
        approved_mass = {**expanded_reply, "execute": {
            **expanded_reply["execute"], "body": {"calculation_version": "0.1.1", "inputs": mass},
        }}
        sdk = {"binding": receipt["binding"], "use_case": "standalone_low_risk", "policy": policy}
        with patch("uuce_agent.preflight.request_json", side_effect=[(200, receipt), (200, approved_mass)]), \
                patch("uuce_agent.uuce.request_json", return_value=(200, {})) as execute, \
                patch("uuce_agent.uuce.check_uuce_result", return_value={
                    "decimal": "2e3", "binary64": 2000, "binary64_status": "finite",
                    "exact": {"numerator": "2000", "denominator": "1", "pi_power": 0}}):
            converted = convert_units(mass, **sdk)
        execute.assert_called_once()
        self.assertEqual(converted["production_preflight"]["policy_version"], "1.1.0")
        for bad_policy, bad_reply, message in (
            ({**policy, "groups": {"mass": ["cx:kg", "cx:g"]}}, approved_mass, "scope does not match"),
            (policy, {**approved_mass, "policy_sha256": "0" * 64}, "policy pins differ"),
        ):
            with patch("uuce_agent.preflight.request_json", side_effect=[(200, receipt), (200, bad_reply)]), \
                    patch("uuce_agent.uuce.request_json") as execute:
                with self.assertRaisesRegex(UuceError, message):
                    convert_units(mass, **{**sdk, "policy": bad_policy})
                execute.assert_not_called()
