"""Núcleo público de FríoPorTurnos, sin dependencias externas."""

from .models import Candidate, Package, Round, Size, Stop, Vehicle, Coolant
from .evaluation import evaluate, validate_geometry, InvalidDesign, InputError
from .thermal import evaluate_complete, ThermalSettings
from .climate import ClimateProfile, ClimateError

__all__ = ["Candidate", "Package", "Round", "Size", "Stop", "Vehicle",
           "Coolant", "evaluate", "validate_geometry", "InvalidDesign", "InputError",
           "evaluate_complete", "ThermalSettings", "ClimateProfile", "ClimateError"]
