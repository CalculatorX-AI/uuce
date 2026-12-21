"""Offline import of labeled quantities from specific library versions.

Resolve the source spelling before choosing arithmetic. The target is always a UUCE
ID. No network, model inference, unit expression evaluation or production receipt.
"""
from dataclasses import dataclass
from importlib.metadata import version
from typing import Optional

# Only reviewed identifiers. Do not treat an unrecognized registry as SI.
_COMMON = "m km cm mm kg g mg min ms s bar kPa Pa W kW Hz kHz MHz GHz THz J"
_METRIC = {token: token for token in _COMMON.split()}
_METRIC.update({"m/s": "m_s"})
_SCIENCE = dict(_METRIC, L="L", mL="mL", nm="nm", angstrom="angstrom",
                F="F", uF="uF", t="t")
_HOURS = {"h":"h", "m/h":"m_h", "km/h":"km_h"}
_ENERGY = {"Wh":"Wh", "kWh":"kWh"}
_TEMPERATURE = {"degC":"degC", "degF":"degF"}
_DELTA = {"delta_degC":"degC", "delta_degF":"degF"}
_SOURCES = {
    "pint-0.26.2": {
        **_SCIENCE, **_HOURS, **_ENERGY, **_TEMPERATURE, **_DELTA,
        "pc":"parsec_pint", "parsec":"parsec_pint", "ly":"ly", "light_year":"ly",
        "au":"au", "astronomical_unit":"au",
        "gallon":"gal_us", "imperial_gallon":"gal_imp", "tonne":"t", "ton":"ton_us",
    },
    "astropy-8.0.3": {
        **_SCIENCE, **_HOURS, "W h":"Wh", "kW h":"kWh", "gallon":"gal_us",
        "deg_C":"degC", "deg_F":"degF",
    },
    "unyt-3.2.0": {
        **_SCIENCE, **_ENERGY, **_TEMPERATURE, **_DELTA,
        "hr":"h", "km/hr":"km_h", "gal_US":"gal_us", "gal_UK":"gal_imp",
    },
    "mathjs-15.3.0": {
        **_SCIENCE, **_HOURS, **_ENERGY, **_TEMPERATURE, "gal":"gal_us",
    },
    "convert-units-2.3.4": {
        **_METRIC, **_ENERGY, "h":"h", "m/h":"mph", "km/h":"km_h",
        "l":"L", "ml":"mL", "gal":"gal_us", "C":"degC", "F":"degF",
        "mt":"t", "t":"ton_us",
    },
}
_KINDS = {
    "length":"m km cm mm nm angstrom au ly parsec_pint", "duration":"h min s ms", "mass":"mg g kg t ton_us",
    "speed":"m_s km_h m_h mph", "energy":"J Wh kWh", "power":"W kW",
    "volume":"mL L gal_us gal_imp", "temperature":"degC degF", "capacitance":"uF F",
    "pressure":"bar Pa kPa", "frequency":"Hz kHz MHz GHz THz",
}
_KIND = {"cx:"+uid:kind for kind, ids in _KINDS.items() for uid in ids.split()}
# These model unit names have the same definitions in the two SDKs.
_PHYSICS = {
    "vacuum_spectral": ("m km cm mm nm angstrom", "Hz kHz MHz GHz THz", set()),
    "constant_density": ("mL L", "mg g kg", {"density_kg_per_L"}),
    "constant_power": ("W kW", "J Wh kWh", {"duration_h"}),
}


@dataclass(frozen=True)
class Binding:
    profile: str
    spelling: str
    unit_id: str
    quantity_kind: str
    role: str


def resolve_unit(profile: str, spelling: str) -> Binding:
    """Map one exact token, including the point/interval distinction."""
    try:
        uid = "cx:" + _SOURCES[profile][spelling]
    except KeyError as exc:
        raise ValueError("Unrecognized source profile or unit spelling") from exc
    kind = _KIND[uid]
    role = "scalar"
    if kind == "temperature":
        role = "interval" if spelling in _DELTA else "point"
    return Binding(profile, spelling, uid, kind, role)


def convert_array(values, spelling: str, target_id: str, *, profile: str, model: Optional[str] = None,
                  parameters=None, out=None):
    """Convert a float64 array and return the result with its import and execution record."""
    source = resolve_unit(profile, spelling)
    if target_id not in _KIND:
        raise ValueError("Expected a supported UUCE target ID")
    if parameters is None:
        parameters = {}
    if type(parameters) is not dict or not all(type(v) is str for v in parameters.values()):
        raise TypeError("Provide model parameters as decimal strings")
    record = dict(profile=profile, spelling=spelling, source=source.unit_id, target=target_id,
                  source_kind=source.quantity_kind, target_kind=_KIND[target_id], role=source.role,
                  arithmetic="binary64", verification_scope="offline_only")
    if model is None:
        if parameters or source.quantity_kind != _KIND[target_id]:
            raise ValueError("A cross-quantity conversion requires an explicit physical model")
        import uuce_native as native
        spec = {"snapshot":native.FULL_SNAPSHOT, "from":source.unit_id, "to":target_id,
                "quantity_kind":source.quantity_kind, "role":source.role}
        record.update(snapshot=native.FULL_SNAPSHOT, calculation_version=native.CALCULATION_VERSION,
                      sdk_version=version("uuce-native"))
        result = native.convert_array(spec, values, out=out)
    else:
        if model not in _PHYSICS:
            raise ValueError("Unsupported physical model")
        a, b = source.unit_id[3:], target_id[3:]
        left_ids, right_ids, required = _PHYSICS[model]
        if parameters.keys() != required:
            raise ValueError("Incorrect parameters for the specified physical model")
        left, right = left_ids.split(), right_ids.split()
        if not ((a in left and b in right) or (b in left and a in right)):
            raise ValueError("The specified physical model does not cover this pair")
        import uuce_physics as physics
        record.update(model=model, parameters=parameters.copy(), sdk_version=physics.__version__,
                      verification_scope="offline_model_only")
        result = physics.physical_array(values, a, b, model=model, out=out, **record["parameters"])
    return result, record
