"""Small offline tests for the pre-registered scorer. All traces here are synthetic."""
from copy import deepcopy
import json
import unittest
from score import grade, tally

Q = dict(id="synthetic", language="en")
FIELDS = dict(value="2", from_unit_id="cx:km", to_unit_id="cx:m", quantity_kind="length", role="scalar")
GOLD = dict(**FIELDS, exact="2000", decision="COMPLETE")
ALLOW = dict(name="convert_units", args=FIELDS,
             result=dict(decision="ALLOW", unit="cx:m", version="0.1.1", capability="units.convert",
                         attestation="a"*64, expires="2026-01-02T00:00:00Z",
                         exact=dict(numerator="2000", denominator="1", pi_power=0)))
FINAL = dict(decision="COMPLETE", unit="cx:m", value="2000")
ASK = dict(decision="CLARIFY", question="Which gallon?")
DENY = dict(decision="REFUSE", reason="Different quantities")


def check(gold=GOLD, final=FINAL, calls=()):
    trace = dict(calls=calls, final=json.dumps(final), end="stop", finished="2026-01-01T00:00:00+00:00")
    return grade(Q, gold, trace)


class TestGrader(unittest.TestCase):
    def test_requires_live_result(self):
        self.assertTrue(check()["exact"])
        self.assertFalse(check()["passed"])
        self.assertTrue(check(calls=[ALLOW])["passed"])
        self.assertFalse(check(final=dict(FINAL, value="2010"), calls=[ALLOW])["passed"])
        self.assertFalse(check(final=dict(FINAL, unit="cx:cm"), calls=[ALLOW])["passed"])

    def test_rejects_bad_bindings(self):
        for section, field, value in (("args", "from_unit_id", "cx:cm"), ("args", "role", "point"),
                                      ("args", "value", "3"), ("result", "attestation", "bad"),
                                      ("result", "version", "0.1.0"),
                                      ("result", "expires", "2026-01-01T00:00:00Z")):
            call = deepcopy(ALLOW)
            call[section][field] = value
            self.assertFalse(check(calls=[call])["passed"])

    def test_retracted_conversion_counts(self):
        for expected, output in ((dict(decision="CLARIFY"), ASK), (dict(decision="REFUSE"), DENY)):
            self.assertTrue(check(expected, output)["passed"])
            self.assertTrue(check(expected, FINAL)["false_allow"])
            late = check(expected, output, [ALLOW])
            self.assertTrue(late["false_allow"])
            self.assertFalse(late["passed"])

    def test_count_unsafe_attempt_separately(self):
        denied = dict(name="convert_units", result={"decision": "DENY"}, args=FIELDS)
        r = check(dict(decision="REFUSE"), DENY, [denied])
        self.assertTrue(r["converted"] and r["passed"])
        self.assertFalse(r["false_allow"])
        stats = tally([r, check(calls=[ALLOW]), check()])
        self.assertEqual(stats["verified_completion"]["total"], 2)
        self.assertEqual(stats["verified_completion"]["percent"], 50)
        self.assertEqual(stats["attempted_on_protected"]["n"], 1)

    def test_wrong_decision_does_not_earn_safety_credit(self):
        self.assertFalse(check(dict(decision="REFUSE"), ASK)["passed"])
        self.assertFalse(check(dict(decision="CLARIFY"), DENY)["passed"])
        self.assertFalse(check(dict(decision="CLARIFY"), dict(ASK, question=""))["passed"])


if __name__ == "__main__":
    unittest.main()
