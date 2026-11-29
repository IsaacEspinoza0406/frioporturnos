"""Aplicación de exposición local, biblioteca estándar, sin red externa."""

import argparse
import json
import sys
import threading
import time
import uuid
from copy import deepcopy
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.error import HTTPError
from urllib.request import urlopen

from .climate import ClimateProfile
from .capitals import CAPITALS
from .climate_profiles import (ProfileError, download_profile, find_latest_complete_date,
                               inventory as capital_inventory, request_url)
from .custom_scenarios import (CUSTOM_LIMITS, WEB_CATALOG_VERSION, CustomInputError,
                               build_custom_context, custom_catalog, custom_options, repeat_request, round_view,
                               _load_climate)
from .evaluation import InputError, InvalidDesign
from .optimization import SearchParameters, compare_searches, run_search
from .optimize import load_context

ROOT = Path(__file__).resolve().parents[1]
CLIMATE_STORE = ROOT / ".local-data" / "climates"
STATIC = Path(__file__).resolve().parent / "web"
MAX_JOB_BODY = 128 * 1024
SCENARIOS = {
    "original": ("Ronda original · 3 pedidos", "examples/thermal.json"),
    "demo": ("Ronda de demostración · 6 pedidos", "examples/search_demo.json"),
    "no_valid": ("Prueba controlada sin soluciones · temperatura inicial fuera de rango", "examples/no_valid.json"),
}
CLIMATES = {
    "historical": ("Suchiapa · histórico ERA5 2025", "data/climate/suchiapa_2025.json"),
    "fresh": ("Ambiente fresco · SINTÉTICO 0 °C", "examples/climate_fresh_synthetic.json"),
    "warm": ("Ambiente cálido · SINTÉTICO 40 °C", "examples/climate_warm_synthetic.json"),
}
SAVED = {
    "initial": {"label": "A. Diseño inicial vs. diseño optimizado", "scenario": "original",
                "climate": "historical", "report": "search_original_historical.json",
                "reference": "search_reference_historical.json", "seed": 7},
    "three": {"label": "B. Tres diseños para una ronda", "scenario": "demo", "climate": "historical",
              "report": "search_compare_historical.json", "reference": "search_demo_reference_historical.json",
              "seed": 41},
    "random_wins": {"label": "Comparación cálida · la búsqueda aleatoria gana con semilla 7",
                    "scenario": "demo", "climate": "warm", "report": "search_compare_synthetic.json",
                    "reference": None, "seed": 7},
}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def available_options():
    climates = []
    for key, (label, path) in CLIMATES.items():
        profile = ClimateProfile.load(ROOT / path)
        climates.append({"id": key, "label": label, **profile.metadata})
    scenarios = []
    for key, (label, path) in SCENARIOS.items():
        data = read_json(ROOT / path)
        r = data["round"]
        compatible = []
        for profile in climates:
            if profile["locality"] == r["locality"]:
                compatible.append(profile["id"])
        scenarios.append({"id": key, "label": label, "locality": r["locality"],
                          "departure": r["departure"], "end": r["end"],
                          "package_count": len(r["packages"]), "climates": compatible})
    return {"scenarios": scenarios, "climates": climates,
            "custom_climates": custom_options(), "custom_limits": dict(CUSTOM_LIMITS),
            "custom_catalog_version": WEB_CATALOG_VERSION, "saved": [{"id": key, "label": v["label"]} for key, v in SAVED.items()],
            "limits": {"population": [2, 100], "budget": [1, 2000]}}


def make_view(report, scenario, climate, reference, origin, label, default_seed, elapsed=None, *, custom=None):
    # Las demos se vinculan al escenario original, incluidos los límites térmicos.
    round_ = (round_view(custom.context.round, custom.context.climate.metadata["timezone"]
                         if custom.context.climate.utc_basis else None)
              if custom else read_json(ROOT / SCENARIOS[scenario][1])["round"])
    reference_note = ("Diseño inicial guardado; no consume el presupuesto de búsqueda" if origin == "saved"
                      else "Diseño inicial reevaluado una vez, aparte del presupuesto por método")
    view = {"view_schema_version": 1, "origin": origin, "label": label,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "scenario_id": scenario, "climate_id": climate,
            "scenario": round_, "report": report, "reference": reference,
            "default_seed": default_seed, "default_method": "genetic",
            "elapsed_seconds": elapsed, "academic_model": True,
            "reference_note": None if custom else reference_note}
    if custom:
        view["inputs"] = custom.provenance()
    return view


def saved_view(key):
    if key not in SAVED:
        raise InputError("Resultado guardado desconocido")
    item = SAVED[key]
    report = read_json(ROOT / "results" / item["report"])
    context = load_context(ROOT / SCENARIOS[item["scenario"]][1], ROOT / CLIMATES[item["climate"]][1])
    if report["context_fingerprint"] != context.fingerprint:
        raise InputError("Los insumos cambiaron: el informe guardado no corresponde al escenario actual")
    reference = read_json(ROOT / "results" / item["reference"]) if item["reference"] else None
    view = make_view(report, item["scenario"], item["climate"], reference, "saved", item["label"], item["seed"])
    view["saved_file"] = item["report"]
    return view


def validate_request(data):
    if not isinstance(data, dict):
        raise InputError("Se requiere un objeto JSON con los parámetros de corrida")
    if set(data) - {"scenario", "climate", "seed", "population", "budget", "action"}:
        raise InputError("Parámetro de corrida desconocido")
    if (not isinstance(data.get("scenario"), str) or not isinstance(data.get("climate"), str) or
            data["scenario"] not in SCENARIOS or data["climate"] not in CLIMATES):
        raise InputError("Elija un escenario y un perfil climático disponibles")
    if data.get("action") not in ("genetic", "compare"):
        raise InputError("Acción inválida: elija algoritmo genético o comparación")
    for key, minimum, maximum in (("seed", 0, 4294967295), ("population", 2, 100), ("budget", 1, 2000)):
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise InputError(f"{key}: indique un entero entre {minimum} y {maximum}")
    return SearchParameters(seed=data["seed"], population_size=data["population"], budget=data["budget"],
                            elite_count=min(2, data["population"] - 1))


class BusyError(ValueError):
    pass


class ClimateUpdateService:
    """Descargas explícitas en segundo plano; simulaciones nunca acceden a red."""
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}
        self.active = None

    def start(self, climate_id):
        if climate_id == "all":
            keys = [item["key"] for item in CAPITALS]
            label = "las 32 capitales"
        else:
            if not isinstance(climate_id, str) or not climate_id.startswith("mx-"):
                raise InputError("Selecciona una capital del catálogo")
            key = climate_id.removeprefix("mx-")
            city = next((item for item in CAPITALS if item["key"] == key), None)
            if city is None:
                raise InputError("Capital desconocida")
            keys = [key]
            label = city["name"]
        with self.lock:
            if self.active:
                raise BusyError("Ya hay una actualización climática en curso")
            job_id = uuid.uuid4().hex
            self.active = job_id
            self.jobs[job_id] = {"id": job_id, "capital_id": climate_id, "capital": label,
                                 "state": "running", "message": "Consultando cobertura ERA5 disponible",
                                 "completed": 0, "total": len(keys), "results": []}
        thread = threading.Thread(target=self._run, args=(job_id, keys), daemon=True)
        try:
            thread.start()
        except RuntimeError:
            with self.lock:
                self.jobs.pop(job_id, None)
                self.active = None
            raise
        return self.status(job_id)

    def _update_one(self, key):
        city = next(item for item in CAPITALS if item["key"] == key)
        def probe(capital_key, day):
            try:
                with urlopen(request_url(capital_key, day, day), timeout=90) as response:
                    return json.loads(response.read())
            except HTTPError as exc:
                if exc.code in (400, 404):
                    return {}  # fecha aún no disponible; la validación la descarta
                raise
        # Start from today and scan backward; provider's typical delay is not a
        # cutoff. Each date must return all 24 UTC samples before it is accepted.
        latest = find_latest_complete_date(key, datetime.now(timezone.utc).date(), probe,
                                           max_lookback_days=14)
        if latest is None:
            raise ProfileError("No se encontró un día UTC completo dentro de los últimos 15 días")
        end = datetime.fromisoformat(latest["metadata"]["coverage_end_utc"].replace("Z", "+00:00")).date()
        profile = download_profile(key, date(2020, 1, 1), end, CLIMATE_STORE)
        # A prior snapshot may be cached by an earlier simulation in this process.
        _load_climate.cache_clear()
        return {"key": key, "capital": city["name"], "state": "completed",
                "coverage_start_utc": profile["metadata"]["coverage_start_utc"],
                "coverage_end_utc": profile["metadata"]["coverage_end_utc"],
                "sha256": profile["metadata"]["content_sha256"]}

    def _run(self, job_id, keys):
        results = []
        try:
            for index, key in enumerate(keys, 1):
                city = next(item for item in CAPITALS if item["key"] == key)
                with self.lock:
                    self.jobs[job_id].update(current_capital=city["name"],
                        message=f"({index}/{len(keys)}) Buscando el último día completo y validando {city['name']}")
                try:
                    result = self._update_one(key)
                except Exception as exc:
                    result = {"key": key, "capital": city["name"], "state": "error", "error": str(exc)}
                results.append(result)
                with self.lock:
                    self.jobs[job_id].update(completed=index, results=list(results))
            errors = sum(item["state"] == "error" for item in results)
            with self.lock:
                self.jobs[job_id].update(state="partial" if errors else "completed",
                    message=(f"Actualización terminada: {len(results) - errors}/{len(results)} perfiles validados"),
                    error_count=errors, current_capital=None)
        finally:
            with self.lock:
                self.active = None

    def status(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise KeyError("Actualización no encontrada")
            return dict(job)


def _comparison_baseline(job_id, view):
    report, round_ = view["report"], view["scenario"]
    runs = []
    for run in report.get("runs", [report]):
        finalist = run["finalists"][0] if run["finalists"] else None
        evaluation = finalist["evaluation"] if finalist else None
        runs.append({
            "method": run["method"],
            "seed": run["parameters"]["seed"],
            "evaluations": run["evaluations_performed"],
            "valid_evaluations": run["valid_evaluations"],
            "best_fitness": finalist["fitness"] if finalist else None,
            "best_cost_mxn": evaluation["accounting"]["cost_mxn"] if evaluation else None,
            "best_mass_kg": evaluation["loaded_mass_kg"] if evaluation else None,
            "best_completeness_pct": evaluation["thermal_weighted_completeness_pct"] if evaluation else None,
            "best_completed_count": evaluation["completed_count"] if evaluation else None,
        })
    return {"base_job_id": job_id,
            "base": {"locality": round_["locality"], "departure": round_["departure"], "end": round_["end"],
                     "climate_id": view["climate_id"], "context_fingerprint": report["context_fingerprint"],
                     "runs": runs}}


class JobService:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}
        self.views = {}
        self.job_download_handles = {}
        self.active = None

    def _repeat(self, data):
        job_id = data["repeat_of"]
        if not isinstance(job_id, str) or len(job_id) != 32:
            raise CustomInputError("repeat_of", "Identificador de corrida base inválido")
        base = self.jobs.get(job_id)
        if not base or not base.get("catalog") or not base.get("view"):
            raise CustomInputError("repeat_of", "La corrida personalizada base ya no está disponible")
        view = base["view"]
        try:
            run = build_custom_context(repeat_request(view["requested_parameters"], data), catalog=base["catalog"])
        except CustomInputError as exc:
            if exc.field in ("round.departure", "round.end"):
                raise CustomInputError("date", str(exc)) from exc
            raise
        return run, _comparison_baseline(job_id, view)

    def start(self, data):
        custom, climate_comparison = None, None
        if not isinstance(data, dict):
            validate_request(data)
        with self.lock:
            if self.active:
                raise BusyError("Ya hay una corrida en curso. Espere a que termine")
            if "repeat_of" in data:
                custom, climate_comparison = self._repeat(data)
            elif "round" in data:
                custom = build_custom_context(data)

            if custom:
                data, params, context = custom.request, custom.parameters, custom.context
                progress_parameters = {k: data[k] for k in ("climate", "action", "seed", "population", "budget")}
                progress_parameters.update(scenario="custom", package_count=len(context.round.packages))
            else:
                params = validate_request(data)
                context = load_context(ROOT / SCENARIOS[data["scenario"]][1], ROOT / CLIMATES[data["climate"]][1])
                progress_parameters = deepcopy(data)

            key = uuid.uuid4().hex
            self.active = key
            if len(self.jobs) >= 8:
                self.jobs.pop(next(iter(self.jobs)))
            self.jobs[key] = {"id": key, "state": "running", "started": time.monotonic(),
                              "parameters": progress_parameters, "catalog": context.catalog if custom else None,
                              "message": "Evaluando diseños en segundo plano"}
        thread = threading.Thread(target=self._run,
                                  args=(key, data.copy(), params, context, custom, climate_comparison), daemon=True)
        try:
            thread.start()
        except RuntimeError:
            with self.lock:
                self.jobs.pop(key, None)
                self.active = None
            raise
        return self.status(key)

    def _run(self, key, data, params, context, custom, climate_comparison):
        update = {"state": "error", "message": "La corrida se interrumpió"}
        try:
            if data["action"] == "compare":
                report = compare_searches(context, (params.seed,), params)
                runs = report["runs"]
            else:
                report = run_search(context, "genetic", params)
                runs = [report]
            reference = None if custom else context.evaluate_candidate(context.template)
            elapsed = time.monotonic() - self.jobs[key]["started"]
            label = "Nueva ejecución · ronda personalizada" if custom else "Nueva ejecución · parámetros seleccionados"
            view = make_view(report, "custom" if custom else data["scenario"], data["climate"], reference, "new",
                             label, params.seed, elapsed, custom=custom)
            view.update(job_id=key, requested_parameters=data)
            if climate_comparison:
                view["climate_comparison"] = climate_comparison
            no_solutions = not any(run["finalists"] for run in runs)
            update = {"state": "no_solutions" if no_solutions else "completed", "view": view,
                      "elapsed_seconds": elapsed,
                      "message": "Corrida terminada sin diseños válidos" if no_solutions else "Corrida completada"}
        except Exception as exc:
            # El error queda separado de un resultado sin soluciones.
            update.update(error_type=type(exc).__name__, message=f"No se pudo completar la corrida: {exc}")
        finally:
            with self.lock:
                self.jobs[key].update(update)
                self.active = None

    def status(self, key):
        with self.lock:
            job = self.jobs.get(key)
            if job is None:
                raise KeyError("Corrida no encontrada o expirada; descargue el JSON para conservarla")
            return {**{k: v for k, v in job.items() if k not in ("view", "started", "catalog")},
                    "elapsed_seconds": job.get("elapsed_seconds", time.monotonic() - job["started"])}

    def result(self, key):
        with self.lock:
            if key not in self.jobs:
                raise KeyError("Corrida no encontrada")
            if "view" not in self.jobs[key]:
                raise BusyError("El resultado todavía no está disponible")
            return self.jobs[key]["view"]

    def downloadable(self, view):
        """La descarga refleja esta vista; renueva enlaces desalojados de corridas retenidas."""
        with self.lock:
            job_id = view.get("job_id")
            key = self.job_download_handles.get(job_id)
            if key in self.views:
                return self.views[key]
            if len(self.views) >= 16:
                expired = next(iter(self.views))
                expired_view = self.views.pop(expired)
                expired_job = expired_view.get("job_id")
                if self.job_download_handles.get(expired_job) == expired:
                    self.job_download_handles.pop(expired_job)
            key = uuid.uuid4().hex
            shared = {**view, "download_url": f"/api/download/{key}"}
            self.views[key] = shared
            if job_id:
                self.job_download_handles[job_id] = key
            return shared

    def download(self, key, query):
        with self.lock:
            if key not in self.views:
                raise KeyError("Resultado expirado; vuelva a abrirlo para descargarlo")
            view = self.views[key]
        fields = {k: v[-1] for k, v in parse_qs(query, keep_blank_values=True).items()}
        if set(fields) - {"run_index", "design", "package_id", "base_z_layer"}:
            raise InputError("Selección de descarga inválida")
        try:
            index = int(fields.get("run_index", 0))
            runs = view["report"].get("runs", [view["report"]])
            if not 0 <= index < len(runs):
                raise ValueError()
        except ValueError as exc:
            raise InputError("Corrida seleccionada no disponible") from exc
        fields["run_index"] = index
        return {**view, "displayed_selection": fields}


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=8000, service=None):
        self.service = service or JobService()
        self.climate_updates = ClimateUpdateService()
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format_, *args):
        pass

    def send_bytes(self, payload, content_type, status=200, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def json(self, data, status=200):
        self.send_bytes(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                        "application/json; charset=utf-8", status)

    def local_request(self):
        port = self.server.server_port
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        if self.headers.get("Host") not in hosts:
            raise InputError("Utilice la dirección local de la aplicación")
        origin = self.headers.get("Origin")
        if origin and origin not in tuple(f"http://{host}" for host in hosts):
            raise InputError("Origen de solicitud incompatible con la aplicación local")

    def do_GET(self):
        try:
            self.local_request()
            path = urlsplit(self.path).path
            static_files = {"/": ("index.html", "text/html; charset=utf-8"),
                            "/app.js": ("app.js", "application/javascript; charset=utf-8"),
                            "/editor.js": ("editor.js", "application/javascript; charset=utf-8"),
                            "/app.css": ("app.css", "text/css; charset=utf-8")}
            if path in static_files:
                name, mime = static_files[path]
                return self.send_bytes((STATIC / name).read_bytes(), mime)
            if path == "/api/options":
                return self.json(available_options())
            if path == "/api/catalog":
                return self.json(custom_catalog())
            if path == "/api/climates":
                return self.json({"profiles": capital_inventory(CLIMATE_STORE)})
            if path.startswith("/api/climates/update/"):
                return self.json(self.server.climate_updates.status(path.rsplit("/", 1)[1]))
            if path.startswith("/api/saved/"):
                return self.json(self.server.service.downloadable(saved_view(path.rsplit("/", 1)[1])))
            if path.startswith("/api/download/"):
                view = self.server.service.download(path.rsplit("/", 1)[1], urlsplit(self.path).query)
                payload = json.dumps(view, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")
                return self.send_bytes(payload, "application/json; charset=utf-8",
                                       filename=f"frioporturnos-{view['origin']}-{view['scenario_id']}.json")
            parts = path.strip("/").split("/")
            if parts[:2] == ["api", "jobs"] and len(parts) in (3, 4):
                if len(parts) == 4 and parts[3] == "result":
                    view = self.server.service.result(parts[2])
                    return self.json(self.server.service.downloadable(view))
                if len(parts) == 3:
                    return self.json(self.server.service.status(parts[2]))
            self.json({"error": "Recurso no encontrado"}, 404)
        except (InputError, InvalidDesign) as exc:
            self.json({"error": str(exc)}, 400)
        except BusyError as exc:
            self.json({"error": str(exc)}, 409)
        except KeyError as exc:
            self.json({"error": str(exc)}, 404)
        except (OSError, ValueError) as exc:
            self.json({"error": f"No se pudo leer el recurso local: {exc}"}, 500)

    def do_POST(self):
        try:
            self.local_request()
            if self.path == "/api/climates/update":
                length = int(self.headers.get("Content-Length", 0))
                if length <= 0 or length > 4096:
                    raise InputError("Solicitud de actualización vacía o demasiado grande")
                if self.headers.get_content_type() != "application/json":
                    raise InputError("Envíe el identificador de capital como application/json")
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(data, dict) or set(data) != {"climate"}:
                    raise InputError("La solicitud solo puede incluir la capital elegida; no se envían datos de pedidos")
                return self.json(self.server.climate_updates.start(data["climate"]), 202)
            if self.path != "/api/jobs":
                return self.json({"error": "Recurso no encontrado"}, 404)
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_JOB_BODY:
                return self.json({"error": "Solicitud demasiado grande; el máximo es 128 KiB"}, 413)
            if length <= 0:
                raise InputError("Solicitud vacía")
            if self.headers.get_content_type() != "application/json":
                raise InputError("Envíe los parámetros como application/json")
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            return self.json(self.server.service.start(data), 202)
        except CustomInputError as exc:
            self.json({"error": str(exc), "field": exc.field}, 400)
        except RecursionError:
            self.json({"error": "La solicitud JSON contiene demasiados niveles"}, 400)
        except (InputError, InvalidDesign, ValueError, UnicodeError) as exc:
            self.json({"error": str(exc)}, 409 if isinstance(exc, BusyError) else 400)
        except OSError as exc:
            self.json({"error": f"No se pudo cargar un archivo local: {exc}"}, 500)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="FríoPorTurnos · interfaz local sin internet")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("El puerto debe estar entre 1 y 65535")
    try:
        server = LocalServer(args.port)
    except OSError as exc:
        parser.exit(2, f"No se pudo abrir el puerto {args.port}: {exc}. Pruebe --port 8001\n")
    print(f"FríoPorTurnos: http://127.0.0.1:{args.port} · Ctrl+C para detener", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
