"""Run with python -IB against an installed uuce-native wheel and NumPy."""
from fractions import Fraction
import math
import unittest

import numpy as np
from uuce_native import FULL_SNAPSHOT, convert_array, convert_batch, convert_exact, prepare_array


def pair(a="m", b="cm", kind="length", role="scalar"):
    return {"from":"cx:"+a, "to":"cx:"+b, "quantity_kind":kind, "role":role, "snapshot":FULL_SNAPSHOT}


class Arrays(unittest.TestCase):
    def test_matches_scalar_and_legacy(self):
        rng = np.random.default_rng(9061)
        x = rng.integers(-1_000_000, 1_000_000, size=(7, 11, 3)).astype(np.float64)
        for template in (pair(), pair("m", "ft_i"), pair("cm","m"), pair("kg","mg","mass"),
                         pair("m_s","km_h","speed"), pair("ms","h","duration")):
            with self.subTest(template=template):
                y = convert_array(template, x)
                self.assertIs(type(y), np.ndarray)
                self.assertEqual(y.shape, x.shape)
                self.assertEqual(y.dtype, np.float64)
                self.assertTrue(y.flags.c_contiguous)
                self.assertFalse(np.shares_memory(x, y))
                old = convert_batch(template, x.ravel().tolist(), mode="binary64")
                self.assertIs(type(old), list)
                np.testing.assert_array_equal(y.ravel(), old)
                for v, actual in zip(x.ravel(), y.ravel()):
                    row = convert_exact(dict(template, value=str(int(v))))["result"]["exact"]
                    expected = Fraction(int(row["numerator"]), int(row["denominator"]))
                    self.assertTrue(math.isclose(actual, float(expected), rel_tol=1e-15))

    def test_prepared_snapshot_and_reused_output(self):
        template = pair()
        plan = prepare_array(template)
        template["to"] = "cx:mm"
        x = np.arange(1_000_003, dtype=np.float64)
        y = np.empty_like(x)
        self.assertIs(plan(x, out=y), y)
        np.testing.assert_array_equal(y, x * 100)
        self.assertIs(convert_array(template, x, out=y), y)
        np.testing.assert_array_equal(y, x * 1000)
        self.assertIs(plan(x, out=x), x)
        np.testing.assert_array_equal(x, 100 * np.arange(x.size, dtype=np.float64))

    def test_layout_and_read_only(self):
        a = np.arange(36, dtype=np.float64).reshape(6, 6)
        unaligned = np.ndarray((20,), dtype=np.float64, buffer=bytearray(161), offset=1)
        unaligned[:] = np.arange(20)
        plan = prepare_array(pair())
        for x in (a, a.T, a[::-2,1::2], a[:,0:0], np.empty((0,2,3)), unaligned,
                  np.broadcast_to(a[0], (3,6)), np.array(-0.0)):
            with self.subTest(shape=x.shape):
                x.flags.writeable = False
                y = plan(x)
                self.assertEqual(y.shape, x.shape)
                np.testing.assert_array_equal(y, x*100.)
                self.assertFalse(np.shares_memory(x,y))
                with self.assertRaises(ValueError):
                    plan(x, out=x)
        x = np.array([0., -0., 3., -3.])
        np.testing.assert_array_equal(np.signbit(plan(x)), np.signbit(x))

    def test_input_output_contract(self):
        plan = prepare_array(pair())
        a = np.arange(16, dtype=np.float64)
        for bad in ([1.], np.arange(16), a.astype(np.float32), a.astype(object),
                    a.astype(a.dtype.newbyteorder()), np.ma.masked_array(a)):
            with self.assertRaises(TypeError):
                plan(bad)
            with self.assertRaises(TypeError):
                plan(a,out=bad)
        for bad in (np.empty((4,4)), a[::-1], np.empty(32)[::2],
                    np.ndarray((16,), dtype=np.float64, buffer=bytearray(129), offset=1)):
            with self.assertRaises(ValueError):
                plan(a, out=bad)
        for left,right in ((a[:-1], a[1:]), (a[1:], a[:-1]), (a, a.view()), (a[::-1],a)):
            with self.assertRaisesRegex(ValueError, "Overlapping"):
                plan(left, out=right)
        np.testing.assert_array_equal(a, np.arange(16))
        plan(a[:8], out=a[8:])
        np.testing.assert_array_equal(a[8:], np.arange(8)*100.)

    def test_compatibility_and_cache_keys(self):
        spec = pair()
        values = np.arange(5, dtype=np.float64)
        a = convert_batch(spec, values, mode="binary64")
        self.assertIs(type(a), list)
        self.assertEqual(a, [0., 100., 200., 300., 400.])
        spec["to"] = "cx:mm"
        np.testing.assert_array_equal(convert_array(spec, values), values * 1000)
        spec["snapshot"] = "unexpected"
        with self.assertRaisesRegex(ValueError, "SNAPSHOT_MISMATCH"):
            convert_array(spec, values)
        for number in (np.inf, -np.inf, np.nan):
            with self.assertRaisesRegex(ValueError, "at index 1$"):
                convert_batch(pair("cm","m"), np.array([1., number]), mode="binary64")

    def test_strided_error_index_and_flat_output(self):
        x = np.arange(12, dtype=np.float64).reshape(3,4)
        x[0,3] = np.inf
        out = np.zeros(x.T.shape)
        with self.assertRaisesRegex(ValueError, "at index 9$"):
            convert_array(pair(), x.T, out=out)
        self.assertFalse(out.any())
        with self.assertRaisesRegex(ValueError, "Output shape"):
            convert_array(pair(), np.ones((3,4)), out=out.ravel())

    def test_invalid_values_are_atomic(self):
        for spec, bad in ((pair(), np.inf), (pair(), -np.inf), (pair(), np.nan),
                          (pair(), 1e308), (pair("cm","m"), -5e-324)):
            plan = prepare_array(spec)
            for index in (0, 31, 32, 65536, 65538):
                x = np.arange(65539, dtype=np.float64)
                x[index] = bad
                x[-1] = bad
                x = x.reshape(1,-1)
                for dest in (None, np.full_like(x, -72), x):
                    before = None if dest is None else dest.tobytes()
                    with self.assertRaisesRegex(ValueError, f"NUMERICAL_RANGE_ERROR at index {index}$"):
                        plan(x,out=dest)
                    if dest is not None:
                        self.assertEqual(before, dest.tobytes())
        # Subnormals that remain nonzero must survive.
        self.assertGreater(convert_array(pair(), np.array([5e-324]))[0], 0.)

    def test_template_checks_even_on_empty_arrays(self):
        for spec, reason in ((dict(pair(), value="3"),"without value"),
                             (dict(pair(), snapshot="untrusted"),"SNAPSHOT_MISMATCH"),
                             (dict(pair(), extra="2"),"unknown field"),
                             (pair("m","s"),"QUANTITY_KIND_MISMATCH"),
                             (pair("deg","rad","plane_angle"),"EXACT_REQUIRED"),
                             (pair("degC","degF","temperature","point"),"EXACT_REQUIRED"),
                             (pair("degC","degF","temperature","interval"),"EXACT_REQUIRED")):
            with self.assertRaisesRegex(ValueError, reason):
                convert_array(spec, np.empty(0))


if __name__ == "__main__":
    unittest.main()
