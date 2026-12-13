import unittest
from fractions import Fraction

from benchmark import exact_equal, prepare, score
from tasks import task


class Scorer(unittest.TestCase):
    def test_independent_values(self):
        for a, b, value, expected in [
            ("degC", "degF", "20", 68), ("ch_i", "fur_i", "1", Fraction(1, 10)),
            ("ly", "km", "2", Fraction(94607304725808, 5)), ("gal_us", "floz_us", "1", 128),
            ("daN", "dyn", "1", 1000000), ("Hz", "rpm", "1", "DENY")
        ]:
            self.assertEqual(task("x", value, a, b)[1], expected)

    def test_split_by_requested_ids_independent_of_route_label(self):
        rows, predictions = [], []
        for target in ("km", "m"):
            request, truth = task(target, "1", "km", target)
            rows.append((request, truth, "si"))
            predictions.append(dict(id=target, decision="ALLOW", calls=1, executions=1, timed_out=False,
                                    exact=dict(numerator=str(truth.numerator), denominator="1", pi_power=0)))
        stats = score(rows, predictions)["external"]
        self.assertEqual(stats["correct_conversion"], 2)
        self.assertEqual((stats["identity_tasks"], stats["identity_correct"]), (1, 1))
        self.assertEqual((stats["distinct_convertible"], stats["distinct_correct"]), (1, 1))

    def test_malformed_and_symbolic(self):
        rational = dict(numerator="1", denominator="2", pi_power=0)
        self.assertTrue(exact_equal(rational, Fraction(1, 2)))
        for update in (dict(denominator="0"), dict(pi_power=True), dict(pi_power=1), dict(square_root=True)):
            self.assertFalse(exact_equal({**rational, **update}, Fraction(1, 2)))

    def test_never_reward_blind_approval_or_missing_ids(self):
        tasks = prepare(None, False, True)
        outputs = [dict(id=r["id"], decision="ALLOW", calls=1, executions=1, timed_out=False,
                        exact=dict(numerator="99", denominator="1", pi_power=0)) for r, _, _ in tasks]
        result = score(tasks, outputs)["controls"]
        self.assertEqual((result["false_allow"], result["wrong_value"]), (21, 64))
        for incomplete in [outputs[:-1], outputs + outputs[:1]]:
            with self.assertRaises(ValueError):
                score(tasks, incomplete)
