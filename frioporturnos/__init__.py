"""Núcleo público de FríoPorTurnos, sin dependencias externas."""

from .models import Candidate, Package, Round, Size, Stop, Vehicle, Coolant
from .evaluation import evaluate, validate_geometry, InvalidDesign, InputError

__all__ = ["Candidate", "Package", "Round", "Size", "Stop", "Vehicle",
           "Coolant", "evaluate", "validate_geometry", "InvalidDesign", "InputError"]
