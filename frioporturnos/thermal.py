"""Modelo térmico académico de dos nodos de aire y un nodo por paquete."""

from dataclasses import asdict, dataclass
from datetime import timedelta
from math import exp, isfinite

from .catalogs import find, load_catalog, prepare_candidate, value_of
from .evaluation import InputError, evaluate, positive

from .unloading import require_unloading

MAX_TRACE_POINTS_PER_DESIGN = 200_000
MAX_INTEGRATION_STEPS = 200_000
NEAR_LIMIT_C = 0.1


class IntegrationError(RuntimeError):
    """El integrador no pudo evaluar el candidato; no prueba inviabilidad."""



@dataclass(frozen=True)
class ThermalSettings:
    refrigerant_id: str = "ACADEMIC_PCM_M18"
    component_id: str = "ACADEMIC_SHELL"
    initial_compartment_c: tuple[float, float] = (-18, -18)
    max_step_seconds: float = 60
    compartment_capacity_j_k: float = 8000
    package_specific_heat_j_kg_k: float = 2000
    package_h_w_m2_k: float = 3
    opening_h_w_m2_k: float = 8
    capacity_model: str = "fixed"

    def validate(self):
        if len(self.initial_compartment_c) != 2:
            raise InputError("Se requieren dos temperaturas iniciales de compartimento")
        for t in self.initial_compartment_c:
            if isinstance(t, bool) or not isinstance(t, (int, float)):
                raise InputError("Temperatura inicial de compartimento inválida")
            positive([abs(t) + 1], "Temperatura inicial de compartimento")
        for key in ("max_step_seconds", "compartment_capacity_j_k", "package_specific_heat_j_kg_k",
                    "package_h_w_m2_k", "opening_h_w_m2_k"):
            positive([getattr(self, key)], key)
        if not 1 <= self.max_step_seconds <= 60:
            raise InputError("El paso máximo debe estar entre 1 y 60 segundos")
        if self.capacity_model not in ("fixed", "dynamic"):
            raise InputError("capacity_model debe ser 'fixed' o 'dynamic'")


def evaluate_complete(round_, candidate, climate, catalog=None, settings=None, *,
                      collect_trace=True, trace_sink=None):
    """Reutiliza evaluate() con masa y reserva derivadas. Sin solicitudes de red."""
    catalog = load_catalog() if catalog is None else load_catalog(catalog)
    settings = ThermalSettings() if settings is None else settings
    settings.validate()
    prepared, accounting = prepare_candidate(round_, candidate, catalog,
                                               settings.refrigerant_id, settings.component_id)
    result = evaluate(round_, prepared)
    climate.require_interval(round_.departure, round_.end, round_.locality)
    result["unloading"] = require_unloading(round_, result)
    unload_by_door = {}
    for removal in result["unloading"]["removals"]:
        unload_by_door.setdefault((removal["stop_id"], removal["door"]), []).append(removal["package_id"])
    materials = [find(catalog, "materials", name) for name in
                 (prepared.body_material, prepared.door1_material, prepared.door2_material)]
    refrigerant = find(catalog, "refrigerants", settings.refrigerant_id)
    setpoint = value_of(refrigerant, "setpoint")
    l, w, h = (v / 100 for v in prepared.exterior.axes())
    fractions = (prepared.divider_fraction, 1 - prepared.divider_fraction)
    door_area = w * h
    body_area = 2 * l * (w + h)
    conductances = [value_of(materials[0], "conductivity") * body_area * fractions[i] /
                    (prepared.body_mm / 1000) +
                    value_of(materials[i + 1], "conductivity") * door_area /
                    ((prepared.door1_mm, prepared.door2_mm)[i] / 1000) for i in range(2)]
    interior = result["interiors_cm"][0]
    divider_g = (value_of(materials[0], "conductivity") * interior["width"] * interior["height"] /
                 10000 / (prepared.divider_mm / 1000))
    all_packages = {p.id: p for p in round_.packages}
    compartments = {p["id"]: p["compartment"] - 1 for p in result["loaded"]}
    active = set(compartments)
    temps = list(settings.initial_compartment_c)
    package_temps = {key: all_packages[key].initial_c for key in compartments}
    capacities = {key: all_packages[key].mass_kg * settings.package_specific_heat_j_kg_k
                  for key in compartments}
    areas = {}
    for key in compartments:
        a, b, c = (v / 100 for v in all_packages[key].size.axes())
        areas[key] = 2 * (a * b + a * c + b * c)
    package_g = {key: areas[key] * settings.package_h_w_m2_k for key in compartments}
    if any(not isfinite(v) or v <= 0 for v in (*package_g.values(), *capacities.values(), *conductances, divider_g)):
        raise IntegrationError("Coeficiente térmico fuera del intervalo numérico")
    initial_energy = [r.mass_kg * value_of(refrigerant, "capacity") for r in prepared.coolant]
    remaining = initial_energy.copy()
    exhausted_at = [None, None]
    series = {key: [] for key in compartments}
    compartment_series = [[], []]
    violations = {}
    minimum = package_temps.copy()
    maximum = package_temps.copy()
    heat_balance = {"exterior_j": 0.0, "openings_j": 0.0, "coolant_extracted_j": 0.0,
                    "max_step_residual_j": 0.0, "max_opening_residual_j": 0.0, "net_residual_j": 0.0}
    events = []
    delivered = set()
    if getattr(settings, "capacity_model", "fixed") == "dynamic":
        node_capacities = []
        for i in range(2):
            interior_i = result["interiors_cm"][i]
            l_m = interior_i["length"] / 100.0
            w_m = interior_i["width"] / 100.0
            h_m = interior_i["height"] / 100.0
            v_m3 = l_m * w_m * h_m
            c_air = 1.25 * 1005.0 * v_m3
            area_m2 = 2.0 * (l_m * w_m + l_m * h_m + w_m * h_m)
            rho_body = value_of(materials[0], "density")
            t_eff_m = min(0.015, (prepared.body_mm / 1000.0) / 3.0)
            c_wall = area_m2 * t_eff_m * rho_body * 1400.0
            node_capacities.append(max(100.0, c_air + c_wall))
    else:
        node_capacities = [settings.compartment_capacity_j_k, settings.compartment_capacity_j_k]
    trace_points = dropped_points = 0

    def append_trace(kind, target, key, time, phase, **values):
        nonlocal trace_points, dropped_points
        # Los eventos se guardan aun si se agota el cupo de pasos ordinarios.
        keep = collect_trace and (phase != "step" or trace_points < MAX_TRACE_POINTS_PER_DESIGN)
        if keep or trace_sink is not None:
            row = {"time": time.isoformat(), "phase": phase, **values}
            if trace_sink is not None:
                trace_sink({"kind": kind, "id": key, **row})
            if keep:
                target.append(row)
                trace_points += 1
        if collect_trace and not keep:
            dropped_points += 1

    def record_package(key, time, phase, previous=None, start=None):
        temperature = package_temps[key]
        if not isfinite(temperature):
            raise IntegrationError("Temperatura de paquete no finita")
        if temperature < minimum[key]:
            minimum[key] = temperature
        if temperature > maximum[key]:
            maximum[key] = temperature
        if collect_trace or trace_sink is not None:
            append_trace("package", series[key], key, time, phase, temperature_c=temperature)
        p = all_packages[key]
        if key not in violations and not p.min_c <= temperature <= p.max_c:
            reason = "frio" if temperature < p.min_c else "calor"
            crossing = time
            if previous is not None and start is not None and p.min_c <= previous <= p.max_c:
                limit = p.min_c if reason == "frio" else p.max_c
                fraction = (limit - previous) / (temperature - previous)
                crossing = start + (time - start) * fraction
            violations[key] = {"reason": reason, "time": crossing.isoformat(),
                               "detected_at": time.isoformat(), "temperature_c": temperature,
                               "min_c": p.min_c, "max_c": p.max_c,
                               "time_method": "linear_step_crossing" if crossing != time else "sample_or_event"}

    def cool(i, time):
        if not isfinite(temps[i]):
            raise IntegrationError("Temperatura de compartimento no finita")
        extraction = min(remaining[i], max(0, (temps[i] - setpoint) * node_capacities[i]))
        heat_balance["coolant_extracted_j"] += extraction
        temps[i] -= extraction / node_capacities[i]
        remaining[i] = max(0, remaining[i] - extraction)
        if remaining[i] == 0 and exhausted_at[i] is None and initial_energy[i] > 0:
            exhausted_at[i] = time.isoformat()

    def record_compartments(time, phase):
        if not collect_trace and trace_sink is None:
            return
        ambient = climate.temperature_at(time)
        for i in range(2):
            append_trace("compartment", compartment_series[i], i + 1, time, phase,
                         temperature_c=temps[i], ambient_c=ambient, coolant_remaining_j=remaining[i],
                         coolant_consumed_j=initial_energy[i] - remaining[i])

    def handle_stops(time):
        for stop in round_.stops:
            if stop.arrival != time:
                continue
            for i in range(2):
                unloading = unload_by_door.get((stop.id, i + 1), ())
                if not unloading:
                    continue
                ambient = climate.temperature_at(time)
                # Apertura como pulso en la hora prevista: no altera el reloj de la ruta.
                factor = 1 - exp(-settings.opening_h_w_m2_k * door_area * stop.opening_seconds / node_capacities[i])
                old_air = temps[i]
                old_coolant = heat_balance["coolant_extracted_j"]
                delta = factor * (ambient - temps[i])
                injected = delta * node_capacities[i]
                package_change = 0.0
                temps[i] += delta
                for key in sorted(active):
                    if compartments[key] == i:
                        factor_p = 1 - exp(-settings.opening_h_w_m2_k * areas[key] *
                                           stop.opening_seconds / capacities[key])
                        old_package = package_temps[key]
                        delta = factor_p * (ambient - old_package)
                        injected += delta * capacities[key]
                        package_temps[key] += delta
                        package_change += (package_temps[key] - old_package) * capacities[key]
                        record_package(key, time, "opening")
                cool(i, time)
                heat_balance["openings_j"] += injected
                residual = ((temps[i] - old_air) * node_capacities[i] + package_change - injected +
                            (heat_balance["coolant_extracted_j"] - old_coolant))
                if not isfinite(residual):
                    raise IntegrationError("Balance de apertura no finito")
                heat_balance["net_residual_j"] += residual
                heat_balance["max_opening_residual_j"] = max(heat_balance["max_opening_residual_j"], abs(residual))
                events.append({"type": "opening", "time": time.isoformat(), "stop_id": stop.id,
                               "compartment": i + 1, "duration_seconds": stop.opening_seconds,
                               "package_ids": unloading})
                for key in unloading:
                    record_package(key, time, "delivery")
                    events.append({"type": "delivery", "time": time.isoformat(),
                                   "stop_id": stop.id, "compartment": i + 1, "package_id": key})
                    active.remove(key)
                    delivered.add(key)
                record_compartments(time, "opening")

    time = round_.departure
    for key in sorted(active):
        record_package(key, time, "initial")
    record_compartments(time, "initial")
    handle_stops(time)
    steps = 0
    while time < round_.end:
        steps += 1
        if steps > MAX_INTEGRATION_STEPS:
            raise IntegrationError("El integrador agotó su límite de pasos")
        next_event = min([s.arrival for s in round_.stops if s.arrival > time] + [round_.end])
        step = min(settings.max_step_seconds, (next_event - time).total_seconds())
        for i in range(2):
            total_g = conductances[i] + divider_g + sum(package_g[k] for k in sorted(active) if compartments[k] == i)
            step = min(step, 0.2 * node_capacities[i] / total_g)
        for key in active:
            step = min(step, 0.2 * capacities[key] / package_g[key])
        if step < 0.000001:
            raise IntegrationError("Paso térmico menor a un microsegundo")
        end = min(next_event, time + timedelta(seconds=step))
        step = (end - time).total_seconds()
        ambient = climate.temperature_at(time + (end - time) / 2)
        energy = [conductances[i] * (ambient - temps[i]) * step for i in range(2)]
        exterior_j = sum(energy)
        heat_balance["exterior_j"] += exterior_j
        old_temps = tuple(temps)
        old_coolant = heat_balance["coolant_extracted_j"]
        exchange = divider_g * (temps[1] - temps[0]) * step
        energy[0] += exchange
        energy[1] -= exchange
        previous = package_temps.copy()
        for key in sorted(active):
            i = compartments[key]
            heat = package_g[key] * (temps[i] - previous[key]) * step
            package_temps[key] += heat / capacities[key]
            energy[i] -= heat
        for i in range(2):
            temps[i] += energy[i] / node_capacities[i]
            cool(i, end)
        internal_change = sum((temps[i] - old_temps[i]) * node_capacities[i] for i in range(2))
        for key in sorted(active):
            record_package(key, end, "step", previous[key], time)
            internal_change += (package_temps[key] - previous[key]) * capacities[key]
        residual = internal_change - exterior_j + (heat_balance["coolant_extracted_j"] - old_coolant)
        if not isfinite(residual):
            raise IntegrationError("Balance de energía no finito")
        heat_balance["net_residual_j"] += residual
        heat_balance["max_step_residual_j"] = max(heat_balance["max_step_residual_j"], abs(residual))
        record_compartments(end, "step")
        time = end
        handle_stops(time)

    outcomes = []
    pending = {p["id"]: p["reason"] for p in result["pending"]}
    for p in round_.packages:
        if p.id in pending:
            outcomes.append({"id": p.id, "priority": p.priority, "status": "pendiente",
                             "reason": pending[p.id], "thermal_checked": False})
        else:
            margin = min(minimum[p.id] - p.min_c, p.max_c - maximum[p.id])
            outcomes.append({"id": p.id, "priority": p.priority, "compartment": compartments[p.id] + 1,
                "status": "incumple_rango_termico" if p.id in violations else "entregado_en_rango",
                "thermal_checked": True, "first_violation": violations.get(p.id),
                "delivery_time": next(s.arrival.isoformat() for s in round_.stops if s.id == p.stop_id),
                "min_observed_c": minimum[p.id], "max_observed_c": maximum[p.id],
                "thermal_margin_c": margin, "near_limit": abs(margin) <= NEAR_LIMIT_C})
    successful = delivered - violations.keys()
    thermal_settings_dict = asdict(settings)
    if getattr(settings, "capacity_model", "fixed") == "fixed":
        thermal_settings_dict.pop("capacity_model", None)
    updates = {
        "status": "evaluacion_termica_completa", "thermal_checked": True,
        "thermal_valid": not violations, "design_valid": bool(compartments) and not violations,
        "completed_count": len(successful),
        "thermal_weighted_completeness_pct": 100 * sum(all_packages[k].priority for k in sorted(successful)) /
                                             result["requested_priority"],
        "climate_profile": climate.metadata, "accounting": accounting,
        "candidate": asdict(prepared),
        "round_reference": {"departure": round_.departure.isoformat(), "end": round_.end.isoformat(),
                            "locality": round_.locality,
                            "stops": [{"id": s.id, "arrival": s.arrival.isoformat(),
                                       "opening_seconds": s.opening_seconds} for s in round_.stops]},
        "thermal_settings": thermal_settings_dict, "package_results": outcomes,
        "temperature_series": series, "compartment_series": compartment_series,
        "trace": {"mode": ("capped" if dropped_points else "complete") if collect_trace else "none",
                  "stored_points": trace_points, "omitted_step_points": dropped_points},
        "integration_steps": steps, "heat_balance": heat_balance,
        "thermal_margin_c": min((p["thermal_margin_c"] for p in outcomes if p["thermal_checked"]),
                                default=None),
        "thermal_margin_policy": {"bounds_inclusive": True, "warning_threshold_c": NEAR_LIMIT_C},
        "events": events,
        "coolant_energy": [{"compartment": i + 1, "initial_j": initial_energy[i],
                            "remaining_j": remaining[i], "consumed_j": initial_energy[i] - remaining[i],
                            "exhausted_at": exhausted_at[i]} for i in range(2)],
        "conductances_w_k": {"exterior": conductances, "divider": divider_g},
    }
    if getattr(settings, "capacity_model", "fixed") == "dynamic":
        updates["compartment_capacities_j_k"] = [round(c, 2) for c in node_capacities]
    result.update(updates)
    return result
