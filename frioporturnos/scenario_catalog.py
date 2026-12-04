"""Escenarios de demostración editables, con entradas completas y sin resultados simulados.

Las parejas controlan sus entradas salvo la variable descrita. La disponibilidad
y el resultado dependen del perfil local y del presupuesto de búsqueda.
"""
from copy import deepcopy


def _base(count=4):
    day = "2025-04-15"
    return {
        "round": {
            "departure": f"{day}T10:00",
            "end": f"{day}T12:00",
            "vehicle": {"space": {"length": 200, "width": 120, "height": 140},
                        "max_loaded_mass_kg": 110, "coolant_available_kg": 10},
            "stops": [{"id": "Centro", "arrival": f"{day}T11:00", "opening_seconds": 60}],
            "packages": [
                {"id": f"Pedido-{i+1:02}", "size": {"length": 18 + i % 4 * 3, "width": 20, "height": 20},
                 "mass_kg": 3 + i % 3, "priority": 1, "stop_id": "Centro",
                 "window_start": f"{day}T10:30", "window_end": f"{day}T11:30",
                 "initial_c": -20, "min_c": -30, "max_c": -10}
                for i in range(count)
            ],
        },
        "climate": "mx-01", "refrigerant": "ACADEMIC_PCM_M18",
        "fitness": {"completeness_weight": 1, "cost_weight": 0.3, "mass_weight": 0.2,
                    "cost_reference_mxn": 10000, "mass_reference_kg": 110},
        "seed": 41, "population": 20, "budget": 120, "action": "genetic",
    }


def _scenario(key, pair, title, objective, change, observe, request, category="simulation"):
    return {"id": key, "pair": pair, "title": title, "objective": objective,
            "change": change, "observe": observe, "category": category, "request": request}


def _build():
    rows = []
    a = _base()
    for package in a["round"]["packages"][1:]:
        package["window_end"] = "2025-04-15T12:00"
    b = deepcopy(a)
    b["round"]["stops"][0]["arrival"] = "2025-04-15T11:45"
    rows.extend([
        _scenario("horario-compatible", "01 · Horario", "Ventana compatible", "Observar un pedido dentro del horario de recepción.", "Llegada de referencia a las 11:00; todos reciben.", "Compara los pedidos pendientes por horario.", a),
        _scenario("horario-incompatible", "01 · Horario", "Ventana incompatible", "Identificar un pedido pendiente por horario.", "Solo cambia la llegada a las 11:45; Pedido-01 recibe hasta las 11:30.", "Compara los pedidos pendientes por horario.", b),
    ])
    a = _base(8)
    b = deepcopy(a); b["round"]["vehicle"]["max_loaded_mass_kg"] = 40
    rows.extend([
        _scenario("capacidad-amplia", "02 · Capacidad", "Mayor capacidad de masa", "Observar la carga posible con un límite más amplio.", "Masa máxima de 110 kg.", "Compara masa y pedidos pendientes; no se garantiza que entren todos.", a),
        _scenario("capacidad-limitada", "02 · Capacidad", "Capacidad de masa limitada", "Observar el efecto de un límite menor.", "Masa máxima de 40 kg.", "Compara masa y motivos de pedidos pendientes.", b),
    ])
    a = _base(8); a["round"]["vehicle"]["max_loaded_mass_kg"] = 40
    b = deepcopy(a); b["round"]["packages"][-1]["priority"] = 5
    rows.extend([
        _scenario("prioridad-uniforme", "03 · Prioridad", "Prioridades iguales", "Establecer una referencia de carga con igual urgencia.", "Todos los pedidos tienen prioridad 1.", "Compara cumplimiento ponderado y pedidos cargados.", a),
        _scenario("prioridad-alta", "03 · Prioridad", "Un pedido prioritario", "Explorar el efecto de la prioridad sobre el resultado.", "Pedido-08 tiene prioridad 5.", "Compara cumplimiento ponderado y selección; puede no cambiar el conjunto cargado.", b),
    ])
    a = _base(); a["climate"] = "mx-15"
    b = deepcopy(a); b["climate"] = "mx-26"
    warm = deepcopy(a); warm["climate"] = "mx-05"
    rows.extend([
        _scenario("clima-toluca", "04 · Clima", "Referencia en Toluca", "Comparar dos perfiles históricos de capitales.", "Toluca, 15 de abril de 2025.", "Consulta el perfil y compara resultados sin afirmar un cambio garantizado.", a),
        _scenario("clima-tuxtla", "04 · Clima", "Referencia cálida en Tuxtla Gutiérrez",
                  "Comparar con Toluca sin cambiar los horarios locales ni UTC.",
                  "Misma fecha y zona America/Mexico_City; cambia la serie ERA5.",
                  "Compara temperaturas, costo, masa y completitud, aunque se entreguen los mismos pedidos.", warm),
        _scenario("clima-hermosillo", "04 · Clima", "Referencia en Hermosillo", "Comparar dos perfiles históricos de capitales.", "Alternativa con otra zona horaria: conserva el reloj local, no el UTC.", "Consulta el perfil y compara resultados sin afirmar un cambio garantizado.", b),
    ])
    a = _base()
    b = deepcopy(a)
    for p in b["round"]["packages"]: p["initial_c"] = -35
    rows.extend([
        _scenario("temperatura-compatible", "05 · Temperatura", "Temperatura inicial compatible", "Observar una entrada dentro del rango térmico.", "Los pedidos parten a −20 °C.", "Revisa las curvas y límites de temperatura.", a),
        _scenario("temperatura-incompatible", "05 · Temperatura", "Temperatura inicial fuera de rango", "Observar una búsqueda sin finalistas térmicamente válidos.", "Todos parten a −35 °C, por debajo del mínimo de −30 °C.", "Revisa el diagnóstico; no implica un fallo de la aplicación.", b),
    ])
    a = _base(4)
    b = _base(80)
    for i, package in enumerate(b["round"]["packages"]):
        package["priority"] = (1, 3, 5)[i % 3]
    rows.extend([
        _scenario("escala-pequena", "06 · Escala", "Ronda de 4 pedidos", "Establecer una referencia de una ronda corta.", "4 pedidos con tamaños y masas variados.", "Compara carga, pendientes y tiempo de ejecución.", a),
        _scenario("escala-80", "06 · Escala", "Ronda de 80 pedidos", "Explorar una ronda grande bajo las mismas restricciones.", "80 pedidos con tamaños, masas y prioridades variadas.", "Filtra pedidos y compara carga, pendientes y tiempo de ejecución.", b),
    ])
    doors = _base(2)
    # Parámetros fijados tras una corrida real local que produjo ambos compartimentos.
    doors.update(seed=5, population=30, budget=300)
    doors["round"]["vehicle"] = {"space": {"length": 220, "width": 140, "height": 160},
                                  "max_loaded_mass_kg": 110, "coolant_available_kg": 10}
    doors["round"]["stops"] = [
        {"id": "Parada-A", "arrival": "2025-04-15T10:40", "opening_seconds": 60},
        {"id": "Parada-B", "arrival": "2025-04-15T11:20", "opening_seconds": 60},
    ]
    for index, package in enumerate(doors["round"]["packages"]):
        package.update(size={"length": 90, "width": 100, "height": 100},
                       stop_id=f"Parada-{chr(65 + index)}", initial_c=-20, min_c=-35, max_c=35,
                       window_start="2025-04-15T10:00", window_end="2025-04-15T12:00")
    rows.append(_scenario("dos-paradas-dos-compartimentos", "07 · Acomodo y puertas",
                          "Dos paradas · dos compartimentos",
                          "Demostrar aperturas asociadas a dos paradas y carga distribuida entre compartimentos.",
                          "Dos paquetes voluminosos en paradas distintas; el cromosoma decide dimensiones y divisor.",
                          "En la tabla de finalistas busca «C1 y C2» en Compartimentos con pedidos y abre ese diseño. Comprueba los eventos de Parada-A y Parada-B; no todos los finalistas necesariamente ocupan ambos compartimentos.",
                          doors))
    invalid = _base(); invalid["round"]["end"] = "2025-04-15T09:00"
    rows.append(_scenario("entrada-invalida", "Validación", "Fin anterior a la salida",
                          "Comprobar la validación antes de simular.",
                          "La ronda termina antes de la salida.",
                          "La aplicación debe indicar el error, no ejecutar una búsqueda.", invalid, "validation"))
    rows.extend(_performance_cases(b))
    return rows


def _performance_cases(scale_80_request):
    """Build three curated scenarios evidencing algorithmic optimization performance."""
    summer_day = "2025-07-15"
    thermal_recovery = {
        "round": {
            "departure": f"{summer_day}T13:00",
            "end": f"{summer_day}T17:00",
            "vehicle": {"space": {"length": 200, "width": 120, "height": 130},
                        "max_loaded_mass_kg": 100, "coolant_available_kg": 3.5},
            "stops": [
                {"id": "Hospital-Norte", "arrival": f"{summer_day}T14:30", "opening_seconds": 90},
                {"id": "Clinica-Sur", "arrival": f"{summer_day}T16:00", "opening_seconds": 90},
            ],
            "packages": [
                {"id": f"Bio-{i + 1:02}", "size": {"length": 30, "width": 25, "height": 25},
                 "mass_kg": 4.0, "priority": 5 - (i % 3),
                 "stop_id": "Hospital-Norte" if i < 4 else "Clinica-Sur",
                 "window_start": f"{summer_day}T14:00", "window_end": f"{summer_day}T16:30",
                 "initial_c": -19.0, "min_c": -25.0, "max_c": -14.0}
                for i in range(8)
            ],
        },
        "climate": "mx-26", "refrigerant": "ACADEMIC_PCM_M18",
        "fitness": {"completeness_weight": 1, "cost_weight": 0.2, "mass_weight": 0.2,
                    "cost_reference_mxn": 10000, "mass_reference_kg": 100},
        "algorithm_variant": "enhanced", "packing_policy": "preference_genes",
        "capacity_model": "fixed", "seed": 7, "population": 20, "budget": 300, "action": "genetic",
    }

    scale_bilevel = deepcopy(scale_80_request)
    scale_bilevel.update(algorithm_variant="enhanced", packing_policy="bilevel",
                         capacity_model="fixed", seed=41, population=20, budget=500)

    pareto_day = "2025-05-15"
    pareto_packages = [
        ("Vacuna-A", (30, 25, 25), 4.0, 5, "Zona-Centro", "12:30", "14:30", -20.0, -25.0, -14.0),
        ("Reactivo-B", (35, 30, 25), 5.0, 4, "Zona-Norte", "14:00", "16:00", -20.0, -25.0, -14.0),
        ("Plasma-C", (70, 55, 50), 16.0, 3, "Zona-Centro", "12:30", "14:30", -19.0, -24.0, -13.0),
        ("Muestra-D", (75, 55, 50), 18.0, 3, "Zona-Norte", "14:00", "16:00", -19.0, -24.0, -13.0),
        ("Suero-E", (65, 50, 45), 15.0, 2, "Zona-Norte", "14:00", "16:00", -19.0, -24.0, -13.0),
        ("Lote-F", (65, 50, 45), 15.0, 1, "Zona-Norte", "14:00", "16:00", -19.0, -24.0, -13.0),
    ]
    pareto_nsga2 = {
        "round": {
            "departure": f"{pareto_day}T12:00",
            "end": f"{pareto_day}T16:30",
            "vehicle": {"space": {"length": 220, "width": 130, "height": 150},
                        "max_loaded_mass_kg": 120, "coolant_available_kg": 10},
            "stops": [
                {"id": "Zona-Centro", "arrival": f"{pareto_day}T13:30", "opening_seconds": 60},
                {"id": "Zona-Norte", "arrival": f"{pareto_day}T15:00", "opening_seconds": 60},
            ],
            "packages": [
                {"id": pid, "size": {"length": l, "width": w, "height": h},
                 "mass_kg": mass, "priority": prio, "stop_id": stop_id,
                 "window_start": f"{pareto_day}T{w_start}", "window_end": f"{pareto_day}T{w_end}",
                 "initial_c": init_c, "min_c": min_c, "max_c": max_c}
                for pid, (l, w, h), mass, prio, stop_id, w_start, w_end, init_c, min_c, max_c in pareto_packages
            ],
        },
        "climate": "mx-26", "refrigerant": "ACADEMIC_PCM_M18",
        "fitness": {"completeness_weight": 1, "cost_weight": 0.3, "mass_weight": 0.2,
                    "cost_reference_mxn": 10000, "mass_reference_kg": 120},
        "algorithm_variant": "nsga2", "packing_policy": "bilevel",
        "capacity_model": "fixed", "seed": 7, "population": 30, "budget": 500, "action": "genetic",
    }

    pair = "08 · Rendimiento algorítmico"
    return [
        _scenario(
            "rendimiento-recuperacion-termica", pair,
            "01 · Recuperación desde 0 % válidos (Hermosillo verano)",
            "Evidenciar el gradiente de factibilidad de AG Mejorado cuando la generación inicial carece de válidos.",
            "Hermosillo en verano (15 jul 2025, 13:00–17:00), 8 pedidos, aperturas de 90 s, 3.5 kg de refrigerante y AG Mejorado (semilla 7, 300 evaluaciones).",
            "Compara la proporción de diseños válidos y el cumplimiento frente a búsqueda aleatoria o la variante Clásico; el resultado depende de los datos y no está garantizado.",
            thermal_recovery,
        ),
        _scenario(
            "rendimiento-alta-escala-bilevel", pair,
            "02 · Alta escala y bi-nivel (80 pedidos)",
            "Demostrar calidad de aptitud en 80 pedidos al desacoplar las claves de empaque con política bi-nivel.",
            "Ronda de 80 pedidos configurada con AG Mejorado, política Bi-nivel voraz y 500 evaluaciones (semilla 41).",
            "Compara aptitud, completitud ponderada y costo frente a búsqueda aleatoria con el mismo presupuesto; ningún método tiene la victoria garantizada.",
            scale_bilevel,
        ),
        _scenario(
            "rendimiento-pareto-nsga2", pair,
            "03 · Frente de Pareto NSGA-II (completitud, costo y masa)",
            "Mostrar compromisos no dominados entre completitud térmica, costo y masa sin depender de un solo escalar.",
            "Hermosillo (15 may 2025, 12:00–16:30), 6 pedidos heterogéneos, NSGA-II con política Bi-nivel voraz y 500 evaluaciones (semilla 7).",
            "Si hay finalistas, compara sus compromisos entre completitud, costo y masa; su cantidad y valores dependen de la búsqueda.",
            pareto_nsga2,
        ),
    ]


def scenario_list():
    """Devuelve copias aisladas: la edición de una ronda no modifica el catálogo."""
    return deepcopy(_build())


def get_scenario(key):
    for item in scenario_list():
        if item["id"] == key:
            return item
    raise KeyError("Escenario desconocido")
