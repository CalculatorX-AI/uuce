"""Explicit, offline model decisions. Expected controls from Astropy 7.1.1."""
from fractions import Fraction
import math
import unittest

from uuce_agent import physical_conversion, prepare_conversion


class OfflineModels(unittest.TestCase):
    def compute(self, x, source, target, model, **params):
        answer = physical_conversion(x, source, target, model=model, **params)
        self.assertEqual(answer["verification_scope"], "offline_model_only")
        self.assertEqual((answer["model"], answer["model_version"]), (model, "1"))
        self.assertEqual(answer["parameters"], params)
        self.assertNotIn("receipt", answer)
        exact = answer["exact"]
        return Fraction(int(exact["numerator"]), int(exact["denominator"]))

    def test_spectral(self):
        self.assertEqual(self.compute("500", "nm", "Hz", "vacuum_spectral"), 599584916000000)
        self.assertEqual(self.compute("5e2", "nm", "THz", "vacuum_spectral"), Fraction("599.584916"))
        self.assertEqual(self.compute("599.584916", "THz", "nm", "vacuum_spectral"), 500)

    def test_doppler(self):
        for mode, control in (("radio", 2997.9245800000026), ("optical", 3028.206646464666),
                              ("relativistic", 3012.913445886575)):
            def speed(x):
                return self.compute(x, "GHz", "km/s", "doppler_" + mode, rest_GHz="100")
            self.assertTrue(math.isclose(speed("99"), control, rel_tol=1e-13))
            self.assertEqual(speed("100"), 0)
            self.assertLess(speed("101"), 0)

    def test_context_is_explicit_and_reversible(self):
        for a,b,model,params,y in (
            ("kg", "L", "constant_density", dict(density_kg_per_L="0.8"), 5),
            ("W", "Wh", "constant_power", dict(duration_h="0.5"), 2),
        ):
            self.assertEqual(prepare_conversion({"from":a,"to":b,"value":"4"})["decision"], "NEEDS_CONTEXT")
            self.assertEqual(self.compute("4", a, b, model, **params), y)
            self.assertEqual(self.compute(str(y), b, a, model, **params), 4)
            for wrong in ({}, dict(params, other="1"), {next(iter(params)): "0"}):
                with self.assertRaises(ValueError):
                    self.compute("4", a, b, model, **wrong)

    def test_fail_closed(self):
        for x in ("NaN", "0", "-1", "1e-99", 1):
            with self.assertRaises(ValueError):
                self.compute(x, "nm", "Hz", "vacuum_spectral")
        for args in [("GHz", "km/s", "doppler_radio"), ("m", "nm", "vacuum_spectral"),
                     ("nm", "Hz", "air"), ("nm", "THz", "doppler_optical")]:
            with self.assertRaises(ValueError):
                self.compute("1", *args)
