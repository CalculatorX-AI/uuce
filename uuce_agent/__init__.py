"""Standalone CalculatorX UUCE Agent client."""

from .uuce import UuceError, binding_from_release, convert_units

from .physics import physical_conversion
from .measurement import convert_measurement, prepare_conversion
from .catalog import lookup_unit

__all__ = ["lookup_unit", "physical_conversion", "convert_measurement", "prepare_conversion", "UuceError", "binding_from_release", "convert_units"]
__version__ = "0.18.5"
