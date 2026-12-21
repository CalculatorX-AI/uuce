import unittest
import numpy as np

from unit_arrays import convert_array, resolve_unit

PINT = "pint-0.26.2"
CONVERT = "convert-units-2.3.4"


class Imports(unittest.TestCase):
    def test_pint_astronomical_distances(self):
        values = np.array([[1., 0.], [2., 3.]])
        for spelling, uid, factor in (("pc","parsec_pint",3.0856775814671916e16),
                                      ("parsec","parsec_pint",3.0856775814671916e16),
                                      ("au","au",149597870700.), ("astronomical_unit","au",149597870700.),
                                      ("ly","ly",9460730472580800.), ("light_year","ly",9460730472580800.)):
            result, audit = convert_array(values,spelling,"cx:m",profile=PINT)
            self.assertEqual(audit["source"],"cx:"+uid)
            np.testing.assert_allclose(result,values*factor,rtol=1e-14)
        with self.assertRaises(ValueError):
            resolve_unit(PINT,"PC")
        with self.assertRaises(ValueError):
            resolve_unit("mathjs-15.3.0","pc")

    def test_registry_collision(self):
        values = np.array([[1., 0.], [2., 3.]])
        for spelling, target, factors in (
            ("m/h", "cx:km_h", (0.001, 1.609344)),
            ("t", "cx:kg", (1000, 907.18474)),
        ):
            for profile, factor in zip((PINT, CONVERT), factors):
                out = np.empty_like(values)
                actual, audit = convert_array(values, spelling, target, profile=profile, out=out)
                self.assertIs(actual, out)
                self.assertEqual(audit["profile"], profile)
                self.assertEqual(audit["verification_scope"], "offline_only")
                self.assertEqual(audit["spelling"], spelling)
                self.assertTrue(all(audit[k] for k in ("snapshot", "calculation_version", "sdk_version")))
                np.testing.assert_allclose(actual, values*factor, rtol=1e-14)
        self.assertEqual(resolve_unit(PINT, "F").quantity_kind, "capacitance")
        self.assertEqual(resolve_unit(CONVERT, "F").role, "point")
        self.assertEqual(resolve_unit(PINT, "delta_degF").role, "interval")
        with self.assertRaises(ValueError):
            resolve_unit("pint-latest", "kg")
        with self.assertRaises(ValueError):
            resolve_unit("unyt-3.2.0", "m/h")

    def test_explicit_scientific_routes(self):
        for spelling,target,params,model,x,y in [
            ("nm","cx:THz",{},"vacuum_spectral",500,599.584916),
            ("kg","cx:L",{"density_kg_per_L":"0.8"},"constant_density",4,5),
            ("W","cx:Wh",{"duration_h":"0.5"},"constant_power",8,4),
        ]:
            values = np.array([[x]], dtype=np.float64)
            result, record = convert_array(values,spelling,target,profile=PINT,model=model,parameters=params)
            self.assertEqual(record["verification_scope"], "offline_model_only")
            self.assertEqual(record["parameters"], params)
            self.assertEqual(record["model"], model)
            self.assertNotIn("snapshot", record)
            self.assertEqual(result.shape,values.shape)
            self.assertAlmostEqual(result[0,0],y)
            inverse,_ = convert_array(result,target[3:],"cx:"+spelling,profile=PINT,model=model,parameters=params)
            np.testing.assert_allclose(inverse,values,rtol=1e-14)

    def test_no_fallback_or_partial_write(self):
        out = np.full(3,-1.)
        for unit, target, kw in (
            ("kg","cx:L",{}), ("kg","cx:L",dict(model="constant_density")),
            ("nm","cx:THz",dict(model="vacuum_spectral")),
            ("nm","cx:THz",dict(model="constant_density")),
            ("kg","cx:g",dict(parameters={"duration_h":"2"})),
            ("m","cm",{}), ("m/h","cx:m_s",dict(model="constant_power")),
            ("F","cx:degC",{}), ("degC","cx:degF",{}),
            ("kg","cx:L",dict(model="constant_density",parameters={"density_kg_per_L":"1","out":"1"})),
            ("W","cx:J",dict(model="constant_power",parameters={"duration_h":"-1"})),
        ):
            with self.subTest(unit=unit,target=target), self.assertRaises(ValueError):
                convert_array(np.array([1.,0.,3.]),unit,target,profile=PINT,out=out,**kw)
            np.testing.assert_array_equal(out,-1.)
