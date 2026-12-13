"""Standalone CalculatorX UUCE Agent client."""

from .uuce import UuceError, binding_from_release, convert_units

__all__ = ["UuceError", "binding_from_release", "convert_units"]
__version__ = "0.6.1"
