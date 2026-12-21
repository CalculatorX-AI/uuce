"""Explicit offline physical models. No automatic inference, preflight or receipt."""
from fractions import Fraction
from .numbers import amount

_LIGHT = Fraction(299792458)
_SPECTRAL = {"m":1, "nm":Fraction(1, 10**9), "Hz":1, "THz":10**12}


def _positive(value):
    plain = amount(value)
    if plain is None or Fraction(plain) <= 0:
        raise ValueError("Supply a positive supported decimal")
    return Fraction(plain)


def physical_conversion(value, source, target, *, model, **parameters):
    """Compute with an explicit model and named SI parameters, using exact fractions."""
    x = _positive(value)
    if model == "vacuum_spectral" and not parameters:
        if not ((source in ("m", "nm") and target in ("Hz", "THz"))
                or (target in ("m", "nm") and source in ("Hz", "THz"))):
            raise ValueError("Use wavelength and frequency in vacuum")
        result = _LIGHT / (x * _SPECTRAL[source] * _SPECTRAL[target])
    elif model == "constant_density" and set(parameters) == {"density_kg_per_L"} and {source,target} == {"kg","L"}:
        density = _positive(parameters["density_kg_per_L"])
        result = x / density if source == "kg" else x * density
    elif model == "constant_power" and set(parameters) == {"duration_h"} and {source,target} == {"W","Wh"}:
        duration = _positive(parameters["duration_h"])
        result = x * duration if source == "W" else x / duration
    elif (model in ("doppler_radio", "doppler_optical", "doppler_relativistic")
          and set(parameters) == {"rest_GHz"} and (source, target) == ("GHz", "km/s")):
        rest = _positive(parameters["rest_GHz"])
        if model == "doppler_radio":
            ratio = (rest - x) / rest
        elif model == "doppler_optical":
            ratio = (rest - x) / x
        else:
            ratio = (rest**2 - x**2) / (rest**2 + x**2)
        result = _LIGHT * ratio / 1000
    else:
        raise ValueError("Unsupported model, unit pair or parameter set")
    return dict(model=model, model_version="1", parameters=parameters, input=value, source=source,
                target=target, exact=dict(numerator=str(result.numerator), denominator=str(result.denominator)),
                verification_scope="offline_model_only")
