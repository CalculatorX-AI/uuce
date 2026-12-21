"""Shared public application contract. No live calls."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from uuce_agent import convert_measurement, lookup_unit, prepare_conversion, UuceError
from uuce_agent.verification import SCALES
import test_agent

USE = "standalone_low_risk"
CASES = json.loads(Path(__file__).with_name("measurement-cases.json").read_bytes())


class Measurement(unittest.TestCase):
    def test_chinese_and_provenance(self):
        for field in ("pc","秒差距","parsec"):
            result = prepare_conversion({"value":"1","from":field,"to":"m"})
            self.assertEqual(result["reason"],"UNIT_CONVENTION")
            self.assertEqual(set(result["choices"]), {"cx:pc_iau","cx:pc_ucum","cx:parsec_pint","cx:length_parsec_gnu"})
        for term, uid, basis in [("秒差距（IAU）","cx:pc_iau","defined_exact"),
                                 ("pc (UCUM)","cx:pc_ucum","rounded"), ("公升","cx:L","defined_exact")]:
            row, = lookup_unit(term)
            self.assertEqual((row["unit_id"],row["coefficient_basis"]), (uid,basis))
        self.assertEqual({r["unit_id"] for r in lookup_unit("升")},{"cx:L","cx:sho_jp"})
        self.assertEqual(len(lookup_unit("斤")),5)
        self.assertEqual(lookup_unit("PC")[0]["unit_id"],"cx:PC")

    def test_reviewed_scales_and_barrels(self):
        for uid in "mL MPa mPa cm2 km_h mdegC degF kWh mAh g0 bar eV".split():
            self.assertEqual(lookup_unit("cx:"+uid)[0]["coefficient_basis"], "defined_exact", uid)
        self.assertEqual(lookup_unit("cx:TEU")[0]["coefficient_basis"], "nominal")
        self.assertEqual(lookup_unit("cx:bbl_us")[0]["coefficient_basis"], "unclassified")
        for word in ("bbl","barrel","barrels"):
            for source,target in ((word,"L"),("L",word)):
                plan = prepare_conversion({"value":"1","from":source,"to":target})
                self.assertEqual(plan["reason"], "UNIT_CONVENTION")
                self.assertEqual(len(set(plan["choices"])), 7)

    def test_catalog_semantics(self):
        self.assertEqual(lookup_unit("ANGSTROM")[0]["unit_id"], "cx:angstrom")
        self.assertEqual(lookup_unit("cx:TEU")[0]["reference_unit_id"], None)
        self.assertEqual(lookup_unit("cx:does_not_exist"), [])
        self.assertEqual(lookup_unit("cx:Pa", quantity_kind="a_weighted_sound_pressure"), [])
        req = {"from":"Pa", "to":"kPa", "value":"1"}
        self.assertEqual(prepare_conversion(req)["inputs"]["from_unit_id"], "cx:Pa")
        req["quantity_kind"] = "a_weighted_sound_pressure"
        self.assertEqual(prepare_conversion(req)["inputs"]["from_unit_id"], "cx:Pa_sound_A")
        req["from"] = "cx:Pa"
        self.assertNotEqual(prepare_conversion(req)["decision"], "READY")
        for a,b in (("stokes","m²/s"), ("m²/s","stokes")):
            args = prepare_conversion({"value":"1","from":a,"to":b})["inputs"]
            self.assertEqual(args["quantity_kind"], "kinematic_viscosity")
        for a,b in (("phot","lx"), ("m²/s","m²/s"), ("cup","L"), ("bbl","L"), ("barrels","L")):
            question = prepare_conversion({"value":"1","from":a,"to":b})
            self.assertEqual(question["reason"], "UNIT_CONVENTION")

    def test_catalog_stops_before_execution(self):
        with patch("uuce_agent.measurement.convert_units") as execute:
            for a,b,reason in [("mil","m","UNIT_CONVENTION"), ("cx:TEU","cx:TEU","OUTSIDE_COVERAGE"),
                               ("cx:IU_d","cx:IU_s","CONTEXT_REQUIRED"), ("cx:N_m","J","DIFFERENT_KINDS")]:
                answer = convert_measurement({"value":"2","from":a,"to":b}, use_case=USE)
                self.assertEqual(answer["reason"], reason)
            for context in (" ", "ref\nid", "a"*129, "😀"*65):
                bad = {"value":"2","from":"cx:IU_d","to":"cx:IU_s","iu_reference":context}
                self.assertEqual(prepare_conversion(bad)["reason"], "INVALID_INPUT")
            execute.assert_not_called()

    def test_cases(self):
        with patch("uuce_agent.measurement.convert_units") as call:
            for obj, expected in CASES:
                with self.subTest(obj=obj):
                    plan = prepare_conversion(obj)
                    if isinstance(expected, list):
                        source, target, kind, role = expected
                        self.assertEqual(plan["decision"], "READY")
                        self.assertEqual(plan["inputs"], dict(value=obj["value"], from_unit_id=source,
                                         to_unit_id=target, quantity_kind=kind, role=role))
                        self.assertEqual(plan["next_action"], "execute")
                    else:
                        self.assertEqual(convert_measurement(obj, use_case=USE), plan)
                        self.assertEqual(plan["reason"], expected)
                        self.assertNotIn("inputs", plan)
                        if plan["decision"] != "REFUSE":
                            self.assertTrue(plan["question"])
                            self.assertEqual(plan["next_action"], "ask_user")
                        else:
                            self.assertEqual(plan["next_action"], "stop")
            self.assertEqual(convert_measurement(CASES[0][0], use_case="other")["decision"], "REFUSE")
            call.assert_not_called()
        self.assertEqual(prepare_conversion(dict(value="3", **{"from":"加仑","to":"升"}))["choices"],
                         ["cx:gal_us", "cx:gal_imp"])
        vocab = json.loads((Path(__file__).parents[1] / "uuce_agent/phrases.json").read_bytes())["units"]
        groups = json.loads((Path(__file__).parents[1] / "uuce_agent/uuce-agent-policy-1.2.0.json").read_bytes())["groups"]
        self.assertTrue(all(uid in SCALES for units in groups.values() for uid in units))
        for uid in ("cx:" + name for units in vocab.values() for name, *_ in units if name):
            self.assertIn(uid, SCALES)
            row = prepare_conversion({"value":"2", "from":uid, "to":uid})
            self.assertIn(row.get("reason", row["decision"]), ("READY", "TEMPERATURE_ROLE"), uid)

    def test_delivery_and_failure(self):
        request = {"value": "2", "from": "international feet", "to": "米"}
        with patch("uuce_agent.measurement.convert_units", side_effect=UuceError("slow", code="RATE_LIMITED", retry_after="7")):
            self.assertEqual(convert_measurement(request, use_case=USE), dict(decision="REFUSE", reason="RATE_LIMITED",
                             next_action="stop", retry_after="7"))
        _, receipt, _ = test_agent.AgentTest().production_fixture()
        plan = prepare_conversion(request)["inputs"]
        answer = dict(production_preflight=dict(decision="ALLOW", code="IN_POLICY", **receipt), result=dict(
            input=dict(quantity_kind="length", role="scalar", value="2"), to=dict(unit_id="cx:m"),
            exact=dict(numerator="381", denominator="625", pi_power=0), decimal="0.6096",
            binary64=0.6096, binary64_status="finite", **{"from":dict(unit_id="cx:ft_i")}))
        with patch("uuce_agent.measurement.convert_units", return_value=answer) as call:
            output = convert_measurement(request, use_case=USE)
            self.assertEqual(output["decision"], "COMPLETE")
            self.assertEqual(output["result"]["exact"]["numerator"], "381")
            call.assert_called_once_with(plan, use_case=USE)
            answer["result"].update(decimal="42", binary64=42, exact=dict(numerator="42", denominator="1", pi_power=0))
            failed = convert_measurement(request, use_case=USE)
            self.assertEqual(failed["decision"], "REFUSE")
            self.assertNotIn("result", failed)

    def test_identity_checked(self):
        with patch("uuce_agent.measurement.convert_units", side_effect=TimeoutError) as call:
            result = convert_measurement({"value": "3", "from": "m", "to": "米"}, use_case=USE)
            call.assert_called_once()
            self.assertEqual(result["reason"], "UNVERIFIED")
            self.assertNotIn("result", result)
