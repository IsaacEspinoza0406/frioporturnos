"""Arranca la aplicación, exporta las demostraciones y repite la búsqueda sin red."""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
from time import monotonic, sleep
from urllib.request import build_opener, ProxyHandler, Request

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                "connect-src 'self'; frame-ancestors 'none'; object-src 'none'")
CASES = ("clima-toluca", "clima-tuxtla", "horario-compatible", "horario-incompatible",
         "escala-80", "dos-paradas-dos-compartimentos")


def fetch(port, path, data=None):
    opener = build_opener(ProxyHandler({}))
    url = f"http://127.0.0.1:{port}{path}"
    req = Request(url, data=json.dumps(data).encode() if data is not None else None,
                  headers={"Content-Type": "application/json"} if data is not None else {})
    with opener.open(req, timeout=75) as response:
        return response.read(), response.headers


def assert_offline():
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=3):
            raise RuntimeError("El control externo se conectó; ejecute con la salida bloqueada.")
    except OSError as exc:
        if exc.errno not in (1, 13):
            raise RuntimeError("No se pudo demostrar que el sistema bloqueó la salida externa.") from exc
        return f"TCP 1.1.1.1:443: bloqueado por el sistema (errno {exc.errno})."


def run_case(port, request, output, name):
    t0 = monotonic()
    get = lambda path: json.loads(fetch(port, path)[0])
    job = json.loads(fetch(port, "/api/jobs", request)[0])
    while job["state"] == "running":
        if monotonic() - t0 > 180:
            raise RuntimeError(f"Tiempo agotado en {name}")
        sleep(0.03)
        job = get(f"/api/jobs/{job['id']}")
    assert job["state"] in ("completed", "no_solutions"), job
    view = get(f"/api/jobs/{job['id']}/result")
    raw, headers = fetch(port, view["download_url"])
    assert headers.get("Content-Disposition", "").startswith("attachment;")
    report_path = output / f"{name}.json"
    report_path.write_bytes(raw)
    replay_path = output / f"{name}.replay.json"
    subprocess.run([sys.executable, "-m", "frioporturnos.verify_search", str(report_path), "--replay",
                    "--export", str(replay_path)], cwd=ROOT, check=True)
    doc = json.loads(raw)
    assert doc["origin"] == "new"
    out = doc["report"]
    assert out["evaluations_performed"] == request["budget"]
    finals = []
    for item in out["finalists"]:
        ev = item["evaluation"]
        rem = ev["unloading"]["removals"]
        assert ev["unloading"]["valid"] and len(rem) == ev["loaded_count"]
        assert all(row["aperture_clear"] and row["sweep_clear"] and row["support"]["valid"] for row in rem)
        assert [(row["stop_id"], row["door"], row["package_id"]) for row in rem] == [
            (row["stop_id"], row["compartment"], row["package_id"])
            for row in ev["events"] if row["type"] == "delivery"]
        temperatures = [p for p in ev["package_results"] if p["thermal_checked"]]
        ambient = [point["ambient_c"] for point in ev["compartment_series"][0]]
        finals.append({"rank": item["rank"], "design_id": item["design_id"], "loaded": ev["loaded_count"],
                       "delivered": ev["completed_count"], "requested": ev["requested_count"],
                       "weighted_pct": ev["thermal_weighted_completeness_pct"],
                       "cost_mxn": ev["accounting"]["cost_mxn"], "mass_kg": ev["loaded_mass_kg"],
                       "fitness": item["fitness"], "thermal_margin_c": ev["thermal_margin_c"],
                       "temperatures_c": {"packages_min": min(p["min_observed_c"] for p in temperatures),
                                          "packages_max": max(p["max_observed_c"] for p in temperatures),
                                          "ambient_min_observed": min(ambient), "ambient_max_observed": max(ambient)},
                       "pending_reasons": dict(Counter(p["reason"] for p in ev["pending"])),
                       "pending_ids": {p["id"]: p["reason"] for p in ev["pending"]},
                       "openings": [{"stop_id": x["stop_id"], "door": x["compartment"]} for x in ev["events"]
                                    if x["type"] == "opening"],
                       "removals_checked": len(rem), "trace": ev["trace"],
                       "coolant_energy": ev["coolant_energy"], "heat_balance": ev["heat_balance"]})
    replay = json.loads(replay_path.read_bytes())
    assert replay["evolution_replayed"] and replay["verification_evaluations"] == len(finals)
    return doc, {"file": report_path.name, "replay": replay_path.name, "json_bytes": len(raw),
                 "sha256": sha256(raw).hexdigest(), "elapsed_server_s": job["elapsed_seconds"],
                 "search_calls": out["evaluations_performed"], "trace_calls": out["trace_reevaluations"],
                 "verification_calls": replay["verification_evaluations"],
                 "replay_search_calls": replay["replay_search_evaluations"],
                 "replay_trace_calls": replay["replay_trace_reevaluations"], "valid": out["valid_evaluations"],
                 "duplicates": out["duplicate_genome_evaluations"], "not_evaluated": out["not_evaluated"],
                 "best_observed_fitness": out["best_observed_fitness"], "finalists": finals}


def long_stress_request(base):
    request = deepcopy(base)
    request.update(seed=41, population=4, budget=4)
    r = request["round"]
    day = "2025-04-15"
    r.update(departure=f"{day}T08:00", end=f"{day}T20:00",
             stops=[{"id": "Centro", "arrival": f"{day}T20:00", "opening_seconds": 60}])
    r["vehicle"]["space"] = {"length": 220, "width": 130, "height": 150}
    for pkg in r["packages"]:
        pkg.update(size={"length": 16, "width": 16, "height": 16}, mass_kg=.01,
                   window_start=f"{day}T19:30", window_end=f"{day}T20:00", min_c=-40, max_c=40)
    return request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=18791, type=int)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--estres-ligero", action="store_true",
                        help="También ejecuta y reproduce una búsqueda de 80 cajas ligeras con traza superior al cupo")
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    assert not (ROOT / ".local-data").exists(), "Para esta prueba se requiere una copia sin .local-data"
    probe = assert_offline()
    print(probe, flush=True)
    with (args.out / "servidor.log").open("w", encoding="utf-8") as log:
        with subprocess.Popen([sys.executable, "-m", "frioporturnos.webapp", "--port", str(args.port)],
                              stdout=log, stderr=subprocess.STDOUT, cwd=ROOT) as server:
            try:
                for _ in range(100):
                    if server.poll() is not None:
                        raise RuntimeError("El servidor no arrancó; ver servidor.log")
                    try:
                        html, hdr = fetch(args.port, "/")
                        break
                    except OSError:
                        sleep(.05)
                else:
                    raise RuntimeError("El servidor no responde en loopback")
                assert hdr.get("Content-Security-Policy") == EXPECTED_CSP
                scripts = re.findall(r'<script src="([^"]+)"', html.decode())
                assert all(re.fullmatch(r"/[a-zA-Z0-9/._-]+", path) for path in scripts)
                assert "/vendor/three.min.js" in scripts and "/vendor/OrbitControls.js" in scripts
                assets = {}
                for path in scripts + ["/app.css"]:
                    data, headers = fetch(args.port, path)
                    assert headers.get("Content-Security-Policy") == EXPECTED_CSP
                    assets[path] = {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
                options = json.loads(fetch(args.port, "/api/options")[0])
                presets = {i["id"]: i["request"] for i in options["prepared_scenarios"]}
                provided = {m["id"] for m in options["custom_climates"] if m["source_kind"] == "bundled"}
                assert {r["climate"] for r in presets.values()} <= provided
                documents, report = {}, {}
                for name in CASES:
                    documents[name], report[name] = run_case(args.port, presets[name], args.out, name)
                a, b = (deepcopy(documents[name]["requested_parameters"]) for name in CASES[:2])
                assert a.pop("climate") != b.pop("climate") and a == b
                a, b = (documents[name]["report"]["finalists"][0]["evaluation"] for name in CASES[:2])
                assert a["round_reference"].keys() == b["round_reference"].keys()
                assert all(a["round_reference"][key] == b["round_reference"][key]
                           for key in ("departure", "end", "stops"))
                assert a["climate_profile"]["timezone"] == b["climate_profile"]["timezone"]
                weather = [r["finalists"][0]["temperatures_c"] for r in (report[CASES[0]], report[CASES[1]])]
                assert weather[0]["ambient_max_observed"] < weather[1]["ambient_min_observed"]
                a, b = (deepcopy(documents[name]["requested_parameters"]) for name in CASES[2:4])
                assert a["round"]["stops"][0].pop("arrival") != b["round"]["stops"][0].pop("arrival") and a == b
                before, after = (report[name]["finalists"][0] for name in CASES[2:4])
                assert "Pedido-01" not in before["pending_ids"] and after["pending_ids"]["Pedido-01"] == "horario"
                stress = report["escala-80"]["finalists"][0]
                assert stress["requested"] == 80 and stress["mass_kg"] <= 110 and stress["pending_reasons"]
                assert any(row["openings"] == [{"stop_id": "Parada-A", "door": 1}, {"stop_id": "Parada-B", "door": 2}]
                           for row in report[CASES[-1]]["finalists"])
                if args.estres_ligero:
                    _, row = run_case(args.port, long_stress_request(presets["escala-80"]), args.out,
                                      "estres-ligero-80")
                    assert any(f["loaded"] == f["delivered"] == f["removals_checked"] == 80 and
                               f["trace"]["mode"] == "capped" for f in row["finalists"]), row
                    report["estres-ligero-80"] = row
                (args.out / "resumen-offline.json").write_text(json.dumps(
                    {"control": probe, "loopback": True, "csp": EXPECTED_CSP, "assets": assets, "reports": report},
                    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            finally:
                server.terminate()
    print(f"Exportación y replay de {len(CASES)+int(args.estres_ligero)} informes: {args.out.resolve()}")


if __name__ == "__main__":
    main()
