"""Acceptance cases shared by the released host and the MCP routing tests."""
import unittest
from unittest.mock import Mock, patch
from uuce_guard import inspect_request, request_conversion, submit_conversion, UuceError
from test_guard import USE, response

ROWS = [
    ('长度', 'length', '2 km 转 m'), ('压力', 'pressure', '2 kPa 转 Pa'),
    ('面积', 'area', '2 m² 转 cm²'), ('时速', 'speed', '2 km/h 转 m/s'),
    ('温差', 'temperature', '2 °C 转 °F'),
    ('length: ', 'length', '2 km to m'), ('pressure: ', 'pressure', '2 kPa to Pa'),
    ('temperature difference: ', 'temperature', '2 °C to °F'),
    ('a timer ran for ', 'duration', '2 h to min')]


class Readiness(unittest.TestCase):
    def test_constraints(self):
        chat = Mock()
        with patch("uuce_guard.convert_units") as sdk:
            for prefix, declared, _ in ROWS:
                for other, kind, pair in ROWS:
                    if prefix.isascii() != other.isascii():
                        continue
                    with self.subTest(text=prefix+pair):
                        if declared == kind:
                            self.assertEqual(inspect_request(prefix+pair).quantity[3], kind)
                        else:
                            out = request_conversion(prefix+pair, chat=chat, use_case=USE)
                            self.assertEqual(out.final["decision"], "CLARIFY")
                            self.assertIsNone(out.execution)
            for text in ["2 kg 转 g 单位不变", "keep the same unit 2 kg to g", "2 kg to g of change"]:
                self.assertNotEqual(inspect_request(text).status, "READY")
            sdk.assert_not_called()
            chat.assert_not_called()

    def test_resume(self):
        from uuce_guard import clarify_request
        for text, reply, expected in [
            ("2 ft to m","US survey","cx:ft_us"), ("2 斤转克","台斤","cx:jin_600g_tw"),
            ("3 gallons to L","imperial","cx:gal_imp"), ("2 m to ft","international","cx:ft_i"),
            ("2 °C 转 °F","温差","interval"), ("2 °C to °F","reading","point"),
            ("1 N*m to J","work","energy")]:
            with self.subTest(text=text):
                resolved = inspect_request(clarify_request(text, reply))
                self.assertIn(expected, resolved.quantity)
        for text, reply in [("2 ft to m","yes"), ("2 ft to m","台斤"), ("2 ft to m","US survey 42"),
                            ("2 °C 转 °F","true"), ("2 ft to ft","international"),
                            ("2 kg to g","US survey"), ("2 °C 转 °F", True)]:
            with self.assertRaises(ValueError):
                clarify_request(text, reply)

    def test_result_check(self):
        for numerator, decimal, binary, expected in [
            ("2000","2000",2000,"COMPLETE"), ("2001","2000",2000,"REFUSE"),
            ("2001","2001",2001,"REFUSE"), ("2000","2001",2000,"REFUSE"),
            ("2000","2000",2001,"REFUSE")]:
            args = inspect_request("2 kg to g").arguments()
            obj = response(args, USE)
            obj["result"].update(exact=dict(numerator=numerator,denominator="1",pi_power=0),
                                 decimal=decimal,binary64=binary)
            with patch("uuce_guard.convert_units",return_value=obj):
                self.assertEqual(submit_conversion("2 kg to g",use_case=USE).final["decision"],expected)

    def test_symbolic(self):
        for text, n, d, power, decimal, expected in [
            ("60 rpm to rad/s","2","1",1,"6.283185307179586476925286766559006","2π"),
            ("1 rad/s to rpm","30","1",-1,"9.549296585513720146133025802350862","30/π")]:
            obj = response(inspect_request(text).arguments(), USE)
            obj["result"].update(exact=dict(numerator=n,denominator=d,pi_power=power),
                                 decimal=decimal,binary64=float(decimal))
            with patch("uuce_guard.convert_units",return_value=obj):
                out = submit_conversion(text,use_case=USE)
                self.assertEqual(out.final["value"],expected)
                self.assertEqual(out.execution["result"]["exact"]["pi_power"],power)

    def test_derived_proof_and_errors(self):
        text = "2 km to km"
        obj = response(inspect_request(text).arguments(), USE)
        obj["result"].update(exact=dict(numerator="2", denominator="1", pi_power=0),
                            decimal="2", binary64=2, **{"from": {"expression": "cx:km"},
                                                       "to": {"expression": "cx:km"}})
        gate = obj["production_preflight"]
        gate.update(capability_id="units.expressions", route="checked_identity",
                    verification_scope="reference_legs_only", reference_unit_id="cx:m",
                    policy_version="1.1.0", policy_sha256="a"*64, runtime_scope_sha256="b"*64,
                    legs=[{"from":"cx:km","to":"cx:m","value":"1","exact":{
                        "numerator":"1000","denominator":"1","pi_power":0}}])
        with patch("uuce_guard.convert_units",return_value=obj):
            out = submit_conversion(text,use_case=USE)
            self.assertEqual(out.execution["result"]["preflight"],gate)
            gate["legs"].clear()
            self.assertEqual(len(out.execution["result"]["preflight"]["legs"]),1)
            self.assertNotIn("value",submit_conversion(text,use_case=USE).final)
        error = UuceError("limited", decision="ALLOW", code="RATE_LIMITED", status=429, retry_after="7")
        with patch("uuce_guard.convert_units",side_effect=error):
            out = submit_conversion(text,use_case=USE)
            self.assertEqual(out.execution["result"]["decision"],"ERROR")
            self.assertEqual(out.execution["result"]["retry_after"],"7")
            self.assertNotIn("value",out.final)
