import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from uuce_agent.live import ProbeError, request_json
from uuce_agent.uuce import UuceError, _reference_scope, _release, convert_units


class ReferenceRoutingTest(unittest.TestCase):
    def setUp(self):
        _reference_scope.cache_clear()
        self.addCleanup(_reference_scope.cache_clear)
        self.policy = _release("uuce-reference-policy-1.0.0.json")
        self.pins = self.policy["binding"]
        self.options = {"use_case": "standalone_low_risk"}
        self.input = {"value": "1", "quantity_kind": "length", "role": "scalar",
                      "from_unit_id": "cx:ly", "to_unit_id": "cx:m"}
        now = datetime.now(timezone.utc) - timedelta(minutes=1)
        stamp = lambda dt: dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        self.receipt = {
            "contract": "calculatorx-cvp-production-receipt-v1", "issuer": "https://www.calculatorx.com",
            **self.policy, "checked_at": stamp(now), "expires_at": stamp(now + timedelta(days=7)),
            "verification_status": "VERIFIED", "production_freshness": "CURRENT", "attestation_id": "a" * 64,
        }
        self.scope = {"coverage_sha256": self.pins["coverage_sha256"],
                      "units": {"cx:ly": ["cx:m", [["length", "scalar"]]]}}
        self.result = {
            "syntax": "uuce-expression-1", "input": {"value": "1", "quantity_kind": "length", "role": "scalar"},
            "snapshot": {"version": self.pins["registry_version"], "content_digest": self.pins["definition_sha256"]},
            "from": {"expression": "cx:ly"}, "to": {"expression": "cx:m"},
            "decimal": "9.4607304725808e15", "binary64": 9460730472580800, "binary64_status": "finite",
            "exact": {"numerator": "9460730472580800", "denominator": "1", "pi_power": 0},
        }

    def dispatch(self, url, **options):
        if url.endswith("expression-reference-scope-v1.json"):
            self.assertEqual(options["sha256"], self.pins["runtime_scope_sha256"])
            return 200, self.scope
        if "/cvp/receipt?" in url:
            self.assertIn("capability_id=units.expressions", url)
            return 200, self.receipt
        self.assertTrue(url.endswith("/units/expressions/reference"))
        self.assertEqual(options["body"]["inputs"]["from"], "cx:ly")
        return 200, {"capability_id": "units.expressions", "calculation_version": "0.1.1", "status": "success",
                     "coverage_sha256": self.pins["coverage_sha256"], "result": self.result}

    def test_default_selection_and_fail_closed(self):
        with patch("uuce_agent.uuce.request_json", side_effect=self.dispatch) as network:
            for _ in range(2):
                response = convert_units(self.input, **self.options)
                self.assertEqual(response["result"]["exact"], self.result["exact"])
                self.assertEqual(response["production_preflight"]["capability_id"], "units.expressions")
            self.assertEqual(network.call_count, 5)
            for edit, code in (
                ({"to_unit_id": "cx:km"}, "OUTSIDE_COVERAGE"),
                ({"quantity_kind": "mass"}, "OUTSIDE_COVERAGE"),
                ({"quantity_kind": "arbitrary_unit"}, "CONTEXT_REQUIRED"),
                ({"snapshot": "unknown"}, "SNAPSHOT_MISMATCH"),
                ({"value": "1000000.000000000001"}, "VALUE_OUTSIDE_POLICY"),
            ):
                with self.assertRaises(UuceError) as failure:
                    convert_units({**self.input, **edit}, **self.options)
                self.assertEqual(failure.exception.code, code)
            with self.assertRaisesRegex(UuceError, "reference for cx:ly is cx:m"):
                convert_units({**self.input, "to_unit_id": "cx:km"}, **self.options)
            self.assertEqual(network.call_count, 5)
            self.result["from"]["expression"] = "cx:kg"
            with self.assertRaisesRegex(UuceError, "approved request"):
                convert_units(self.input, **self.options)
            self.receipt["capability_id"] = "units.convert"
            with self.assertRaisesRegex(UuceError, "receipt"):
                convert_units(self.input, **self.options)
            self.assertEqual(network.call_count, 8)

    def test_direct_checks_and_strict_mode(self):
        with patch("uuce_agent.uuce.request_json", side_effect=self.dispatch) as network:
            self.result.update(decimal="1", binary64=1, exact=dict(numerator="1", denominator="1", pi_power=0))
            with self.assertRaises(UuceError) as error:
                convert_units(self.input, **self.options)
            self.assertEqual(error.exception.code, "RESULT_MISMATCH")
            self.scope["units"]["cx:unknown"] = self.scope["units"]["cx:ly"]
            network.reset_mock()
            with self.assertRaises(UuceError) as error:
                convert_units(dict(self.input, from_unit_id="cx:unknown"), require_local_check=True, **self.options)
            self.assertEqual(error.exception.code, "LOCAL_CHECK_UNAVAILABLE")
            network.assert_not_called()
            del self.receipt["verification_status"]
            with self.assertRaisesRegex(UuceError, "receipt"):
                convert_units(self.input, **self.options)

    def test_two_reference_legs(self):
        self.scope["units"].update({key: ["cx:m", [["length", "scalar"]]] for key in ("cx:km", "cx:m")})
        request = {**self.input, "value": "2", "to_unit_id": "cx:km"}
        tamper = False

        def dispatch(url, **options):
            if url.endswith("/reference"):
                step = options["body"]["inputs"]
                self.assertEqual((step["value"], step["to"]), ("1", "cx:m"))
                if step["from"] == "cx:km":
                    return 200, {"status": "success", "capability_id": "units.expressions",
                                 "calculation_version": "0.1.1", "coverage_sha256": self.pins["coverage_sha256"],
                                 "result": {**self.result, "from": {"expression": "cx:km"},
                                            "decimal": "1e3", "binary64": 1000,
                                            "exact": {"numerator": "999" if tamper else "1000",
                                                      "denominator": "1", "pi_power": 0}}}
            return self.dispatch(url, **options)

        with patch("uuce_agent.uuce.request_json", side_effect=dispatch) as network:
            answer = convert_units(request, **self.options)
            self.assertEqual(answer["result"]["exact"], {"numerator": "94607304725808", "denominator": "5", "pi_power": 0})
            self.assertEqual(answer["result"]["decimal"], "1.89214609451616e13")
            self.assertEqual(answer["production_preflight"]["verification_scope"], "reference_legs_only")
            self.assertEqual(network.call_count, 4)
            for extra in ({"binding": self.pins}, {"snapshot": self.pins["registry_version"]}):
                with self.assertRaisesRegex(UuceError, "No direct reference"):
                    if "snapshot" in extra:
                        convert_units({**request, **extra}, **self.options)
                    else:
                        convert_units(request, **extra, **self.options)
            self.assertEqual(network.call_count, 4)
            tamper = True
            with self.assertRaisesRegex(UuceError, "pinned linear scale"):
                convert_units(request, **self.options)

    def test_checked_identity_and_zero_offset_temperature(self):
        for uid in ("cx:km", "cx:m"):
            self.scope["units"][uid] = ["cx:m", [["length", "scalar"]]]
        for uid in ("cx:K", "cx:mK", "cx:degR", "cx:degC"):
            self.scope["units"][uid] = ["cx:K", [["temperature", "point"], ["temperature", "interval"]]]
        factors = {"cx:degC": ("1", "1"), "cx:km": ("1000", "1"), "cx:mK": ("1", "1000"), "cx:degR": ("5", "9")}

        def dispatch(url, **options):
            if not url.endswith("/reference"):
                return self.dispatch(url, **options)
            step = dict(options["body"]["inputs"])
            unit, target = step.pop("from"), step.pop("to")
            if unit == "cx:degC" and step["role"] == "point":
                n, d = ("5463" if step["value"] == "0" else "5483"), "20"
            else:
                self.assertEqual(step["value"], "1")
                n, d = factors[unit]
            result = {**self.result, "input": step, "from": {"expression": unit}, "to": {"expression": target},
                      "exact": {"numerator": n, "denominator": d, "pi_power": 0}}
            return 200, {"status": "success", "capability_id": "units.expressions", "calculation_version": "0.1.1",
                         "coverage_sha256": self.pins["coverage_sha256"], "result": result}

        same = {**self.input, "value": "12.50", "from_unit_id": "cx:km", "to_unit_id": "cx:km"}
        temp = {**self.input, "quantity_kind": "temperature", "from_unit_id": "cx:degR",
                "to_unit_id": "cx:mK", "role": "point"}
        with patch("uuce_agent.uuce.request_json", side_effect=dispatch) as network:
            for request, route, checks, n, d in [
                (same, "checked_identity", 1, "25", "2"),
                ({**same, "value": "0"}, "checked_identity", 1, "0", "1"),
                (temp, "temperature_reference", 2, "5000", "9"),
                (dict(temp, from_unit_id="cx:degC"), "temperature_reference", 3, "274150", "1"),
                (dict(temp, from_unit_id="cx:degC", role="interval"), "temperature_reference", 2, "1000", "1"),
                (dict(temp, from_unit_id="cx:mK", to_unit_id="cx:degC"), "temperature_reference", 3, "-273149", "1000"),
                ({**temp, "role": "interval"}, "temperature_reference", 2, "5000", "9"),
            ]:
                response = convert_units(request, **self.options)
                self.assertEqual(response["result"]["exact"], {"numerator": n, "denominator": d, "pi_power": 0})
                audit = response["production_preflight"]
                self.assertEqual((audit["route"], len(audit["legs"])), (route, checks))
                self.assertEqual(audit["verification_scope"], "reference_legs_only")
            calls = network.call_count
            for request in [dict(same, snapshot=self.pins["registry_version"]), dict(same, value="-1"),
                            dict(same, quantity_kind="mass"), dict(self.input, to_unit_id="cx:ly"),
                            dict(temp, role="scalar"), dict(temp, from_unit_id="cx:degC", to_unit_id="cx:qK"),
                            dict(temp, to_unit_id="cx:degR")]:
                with self.assertRaises(UuceError) as failure:
                    convert_units(request, **self.options)
                self.assertEqual(failure.exception.decision, "DENY")
            self.assertEqual(network.call_count, calls)
            for request in [same, temp]:
                with self.assertRaises(UuceError):
                    convert_units(request, binding=self.pins, **self.options)
            self.assertEqual(network.call_count, calls)
            for key, request in [("cx:km", same), ("cx:mK", temp)]:
                factors[key] = ("999", "1")
                with self.assertRaisesRegex(UuceError, "pinned linear scale"):
                    convert_units(request, **self.options)
            self.receipt["production_freshness"] = "STALE"
            for request in [same, temp]:
                with self.assertRaisesRegex(UuceError, "receipt"):
                    convert_units(request, **self.options)

    def test_quickstart_decisions(self):
        deferred = {**self.input, "from_unit_id": "cx:statoersted_chertov_nominal",
                    "to_unit_id": "cx:A_m", "quantity_kind": "magnetic_field_strength"}
        temperature = {"value": "20", "from_unit_id": "cx:degC", "to_unit_id": "cx:degF",
                       "quantity_kind": "temperature"}
        with patch("uuce_agent.uuce.request_json", side_effect=self.dispatch) as network:
            with self.assertRaisesRegex(UuceError, "point.*interval") as missing:
                convert_units(temperature, **self.options)
            self.assertEqual((missing.exception.decision, missing.exception.code), ("NEED_CONTEXT", "CONTEXT_REQUIRED"))
            network.assert_not_called()
            with self.assertRaisesRegex(UuceError, "4π") as outside:
                convert_units(deferred, **self.options)
            self.assertEqual((outside.exception.decision, outside.exception.code), ("DENY", "OUTSIDE_COVERAGE"))
            self.assertEqual(network.call_count, 1)

    def test_download_checks_raw_scope_digest(self):
        raw = json.dumps(self.scope).encode()
        handle = MagicMock()
        handle.getcode.return_value = 200
        handle.read.return_value = raw
        with patch("uuce_agent.live.build_opener") as opener:
            opener.return_value.open.return_value = handle
            url = "https://www.calculatorx.com/example-scope"
            self.assertEqual(request_json(url, sha256=hashlib.sha256(raw).hexdigest())[1], self.scope)
            with self.assertRaisesRegex(ProbeError, "digest differs"):
                request_json(url, sha256="0" * 64)
