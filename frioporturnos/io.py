"""Lectura JSON compartida por terminal y clientes Python."""

import json
from datetime import datetime
from pathlib import Path

from .models import Candidate, Coolant, Package, Round, Size, Stop, Vehicle
from .evaluation import InputError


def load_inputs(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        r, c = data["round"], data["candidate"]
        vehicle = Vehicle(**{**r["vehicle"], "space": Size(**r["vehicle"]["space"])})
        stops = tuple(Stop(**{**s, "arrival": datetime.fromisoformat(s["arrival"])}) for s in r["stops"])
        packages = tuple(Package(**{**p, "size": Size(**p["size"]),
                         "window_start": datetime.fromisoformat(p["window_start"]),
                         "window_end": datetime.fromisoformat(p["window_end"])}) for p in r["packages"])
        round_ = Round(**{**r, "departure": datetime.fromisoformat(r["departure"]),
                          "end": datetime.fromisoformat(r["end"]), "vehicle": vehicle,
                          "stops": stops, "packages": packages})
        candidate = Candidate(**{**c, "exterior": Size(**c["exterior"]),
                                 "coolant": tuple(Coolant(**{**b, "size": Size(**b["size"])})
                                                  for b in c["coolant"])})
        return round_, candidate
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise InputError(f"Datos JSON inválidos: {exc}") from exc


def load_thermal_settings(path):
    from .thermal import ThermalSettings

    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        settings = ThermalSettings(**data.get("thermal", {}))
        settings.validate()
        return settings
    except (TypeError, ValueError, AttributeError) as exc:
        raise InputError(f"Opciones térmicas inválidas: {exc}") from exc
