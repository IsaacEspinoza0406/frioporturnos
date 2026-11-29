"""Datos inmutables: cm, mm, kg, °C y marcas temporales ISO 8601.

Los perfiles heredados usan hora local ingenua; las nuevas rondas de capital
se normalizan a instantes UTC antes de evaluar el modelo térmico.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Size:
    length: float
    width: float
    height: float

    def axes(self):
        return (self.length, self.width, self.height)


@dataclass(frozen=True)
class Stop:
    id: str
    arrival: datetime
    opening_seconds: float = 60


@dataclass(frozen=True)
class Package:
    id: str
    size: Size
    mass_kg: float
    priority: float
    stop_id: str
    window_start: datetime
    window_end: datetime
    initial_c: float
    min_c: float
    max_c: float


@dataclass(frozen=True)
class Vehicle:
    space: Size
    max_loaded_mass_kg: float
    coolant_available_kg: float


@dataclass(frozen=True)
class Round:
    departure: datetime
    end: datetime
    stops: tuple[Stop, ...]
    packages: tuple[Package, ...]
    vehicle: Vehicle
    locality: str = "Suchiapa"
    historical_profile: str = "2025 (pendiente de incorporar)"


@dataclass(frozen=True)
class Coolant:
    """Un bloque rectangular fijo en el origen local de su compartimento."""
    mass_kg: float
    size: Size


@dataclass(frozen=True)
class Candidate:
    exterior: Size
    divider_fraction: float
    body_mm: float
    door1_mm: float
    door2_mm: float
    divider_mm: float
    body_material: str
    door1_material: str
    door2_material: str
    container_mass_kg: float
    coolant: tuple[Coolant, Coolant]
    preferences: dict[str, float]
