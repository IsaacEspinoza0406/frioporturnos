"""AG y búsqueda aleatoria con un evaluador y un presupuesto de llamadas común."""

import hashlib
import json
import random
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from statistics import fmean

from .catalogs import find, load_catalog
from .evaluation import InputError, InvalidDesign, finite_number, positive, validate_round
from .search_space import SearchSpace, crossover, mutate
from .thermal import ThermalSettings, evaluate_complete


def digest(value):
    def canonical(item):
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            return 0.0 if item == 0 else float(item)
        if isinstance(item, dict):
            return {k: canonical(v) for k, v in item.items()}
        if isinstance(item, (tuple, list)):
            return [canonical(v) for v in item]
        return item

    return hashlib.sha256(json.dumps(canonical(value), sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(",", ":")).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class FitnessSettings:
    cost_reference_mxn: float = 10000
    mass_reference_kg: float = 100
    completeness_weight: float = 1
    cost_weight: float = 0.2
    mass_weight: float = 0.2

    def validate(self):
        positive(list(asdict(self).values()), "Pesos y referencias de aptitud")
        if not all(finite_number(value) for value in (
                100 * self.completeness_weight, 1 / self.cost_reference_mxn, 1 / self.mass_reference_kg,
                self.cost_weight / self.cost_reference_mxn, self.mass_weight / self.mass_reference_kg)):
            raise InputError("Pesos o referencias fuera del rango numérico de aptitud")

    def score(self, result):
        """Solo válida para diseños aceptados por el evaluador completo."""
        self.validate()
        if not result["design_valid"]:
            raise InputError("Un diseño inválido no tiene aptitud comparable")
        try:
            score = (self.completeness_weight * result["thermal_weighted_completeness_pct"] / 100 -
                     self.cost_weight * result["accounting"]["cost_mxn"] / self.cost_reference_mxn -
                     self.mass_weight * result["loaded_mass_kg"] / self.mass_reference_kg)
        except OverflowError as exc:
            raise InputError("La aptitud supera el rango numérico; revise los pesos y referencias") from exc
        if not finite_number(score):
            raise InputError("La aptitud supera el rango numérico; revise los pesos y referencias")
        return score


@dataclass(frozen=True)
class SearchParameters:
    seed: int = 7
    population_size: int = 20
    budget: int = 120
    elite_count: int = 2
    tournament_size: int = 3
    crossover_probability: float = 0.9
    mutation_probability: float = 0.2
    mutation_scale: float = 0.1

    def validate(self):
        for key in ("seed", "population_size", "budget", "elite_count", "tournament_size"):
            if isinstance(getattr(self, key), bool) or not isinstance(getattr(self, key), int):
                raise InputError(f"{key} debe ser entero")
        if self.population_size < 2 or self.budget < 1 or self.tournament_size < 1:
            raise InputError("Se requiere población >= 2, presupuesto >= 1 y torneo >= 1")
        if not 0 <= self.elite_count < self.population_size:
            raise InputError("Elitismo debe estar entre cero y población menos uno")
        for p in (self.crossover_probability, self.mutation_probability):
            positive([p], "Probabilidad", allow_zero=True)
            if p > 1:
                raise InputError("Probabilidad fuera de [0,1]")
        positive([self.mutation_scale], "Escala de mutación")


class SearchContext:
    """Copia fija del escenario, catálogo y perfil; las búsquedas no modifican entradas."""
    def __init__(self, round_, template, climate, catalog=None, thermal=None, fitness=None):
        self.round = deepcopy(round_)
        self.template = deepcopy(template)
        self.climate = deepcopy(climate)
        self.catalog = deepcopy(load_catalog() if catalog is None else load_catalog(catalog))
        self.thermal = deepcopy(thermal or ThermalSettings())
        self.fitness = fitness or FitnessSettings(mass_reference_kg=round_.vehicle.max_loaded_mass_kg)
        validate_round(self.round)
        self.thermal.validate()
        self.fitness.validate()
        find(self.catalog, "refrigerants", self.thermal.refrigerant_id)
        find(self.catalog, "components", self.thermal.component_id)
        self.climate.require_interval(self.round.departure, self.round.end, self.round.locality)
        self.space = SearchSpace(self.round, self.template, self.catalog)
        self.fingerprint = self._fingerprint()

    def _fingerprint(self):
        # datetimes se serializan como ISO, sin convertir ni desplazar la ronda.
        data = {"round": asdict(self.round), "template": asdict(self.template),
                "catalog": self.catalog, "thermal": asdict(self.thermal), "fitness": asdict(self.fitness),
                "climate_metadata": self.climate.metadata,
                "climate_values": [(t.isoformat(), v) for t, v in sorted(self.climate.values.items())]}
        return hashlib.sha256(json.dumps(data, sort_keys=True, default=lambda t: t.isoformat(),
                                         ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()

    def evaluate_candidate(self, candidate):
        return evaluate_complete(self.round, candidate, self.climate, self.catalog, self.thermal)


def design_identity(result):
    """Identidad física exacta y posiciones evaluadas; omite claves de preferencia."""
    configuration = {k: v for k, v in result["candidate"].items() if k != "preferences"}
    layout = sorted(result["loaded"], key=lambda p: p["id"])
    return digest({"configuration": configuration, "layout": layout})


@dataclass
class Trial:
    genome: object
    evaluation: int
    fitness: float | None
    result: dict | None
    constraints: list
    identity: str | None

    def rank(self):
        return (self.fitness is not None, self.fitness if self.fitness is not None else 0)


class FinalistArchive:
    def __init__(self):
        self.items = []

    def offer(self, trial):
        if trial.fitness is None or any(t.identity == trial.identity for t in self.items):
            return
        self.items.append(trial)
        self.items.sort(key=lambda t: (-t.fitness, t.evaluation))
        self.items = self.items[:3]


def evaluate_genome(context, genome, evaluation):
    candidate = context.space.decode(genome)
    try:
        result = context.evaluate_candidate(candidate)
    except InvalidDesign as exc:
        return Trial(genome, evaluation, None, None, [{"type": "physical_design", "message": str(exc)}], None)
    constraints = []
    if not result["has_loaded_packages"]:
        constraints.append({"type": "no_loaded_packages"})
    for p in result["package_results"]:
        if p.get("first_violation"):
            constraints.append({"type": "thermal_range", "package_id": p["id"], **p["first_violation"]})
    score = context.fitness.score(result) if result["design_valid"] else None
    return Trial(genome, evaluation, score, result, constraints,
                 design_identity(result) if score is not None else None)


def tournament(population, rng, size):
    return max((rng.choice(population) for _ in range(size)), key=lambda t: t.rank())


def mean_fitness(scores):
    if not scores:
        return None
    try:
        return fmean(scores)
    except OverflowError:
        # La media de valores finitos es finita aunque su suma intermedia no lo sea.
        scale = max(abs(score) for score in scores)
        return fmean(score / scale for score in scores) * scale


class SearchCancelled(Exception):
    """Cancelación solicitada entre evaluaciones, sin informe parcial."""


def run_search(context, method="genetic", parameters=None, *, progress=None, cancelled=None):
    parameters = parameters or SearchParameters()
    parameters.validate()
    if method not in ("genetic", "random"):
        raise InputError("Método de búsqueda desconocido")
    rng = random.Random(parameters.seed)
    archive = FinalistArchive()
    log, history = [], []
    seen_genomes, seen_valid = set(), set()
    reasons = Counter()
    valid_count = duplicates = 0

    def evaluate_one(genome):
        nonlocal valid_count, duplicates
        if cancelled and cancelled():
            raise SearchCancelled
        key = digest(asdict(genome))
        duplicate = key in seen_genomes
        duplicates += int(duplicate)
        seen_genomes.add(key)
        trial = evaluate_genome(context, genome, len(log) + 1)
        if trial.fitness is not None:
            valid_count += 1
            seen_valid.add(trial.identity)
            archive.offer(trial)
        reasons.update(c["type"] for c in trial.constraints)
        result = trial.result
        log.append({"evaluation": trial.evaluation, "genome": asdict(genome),
                    "generation": generation,
                    "duplicate_genome": duplicate, "valid": trial.fitness is not None,
                    "fitness": trial.fitness, "design_id": trial.identity, "constraints": trial.constraints,
                    "evaluated_configuration": result["candidate"] if result else None,
                    "cost_mxn": result["accounting"]["cost_mxn"] if result else None,
                    "loaded_mass_kg": result["loaded_mass_kg"] if result else None,
                    "thermal_completeness_pct": result["thermal_weighted_completeness_pct"] if result else None})
        if progress:
            progress(method, len(log))
        # Solo el archivo de finalistas necesita las series térmicas completas.
        # Una entrada en la población no prolonga la vida de un diseño expulsado del archivo.
        return replace(trial, result=None)

    population = []
    generation = 0
    while len(log) < parameters.budget:
        before = len(log)
        if method == "random" or not population:
            population = [evaluate_one(context.space.sample(rng)) for _ in
                          range(min(parameters.population_size, parameters.budget - len(log)))]
        else:
            elites = sorted(population, key=lambda t: t.rank(), reverse=True)[:parameters.elite_count]
            next_population = list(elites)
            count = min(parameters.population_size - len(elites), parameters.budget - len(log))
            for _ in range(count):
                first = tournament(population, rng, parameters.tournament_size).genome
                second = tournament(population, rng, parameters.tournament_size).genome
                child = (crossover(first, second, context.space, rng)
                         if rng.random() < parameters.crossover_probability else first)
                child = mutate(child, context.space, rng, parameters.mutation_probability, parameters.mutation_scale)
                next_population.append(evaluate_one(child))
            population = next_population
        scores = [t.fitness for t in population if t.fitness is not None]
        history.append({"generation": generation, "kind": "generation" if method == "genetic" else "batch",
                        "population_count": len(population), "valid_count": len(scores),
                        "best_valid_fitness": max(scores) if scores else None,
                        "mean_valid_fitness": mean_fitness(scores),
                        "evaluations_in_generation": len(log) - before, "evaluations_so_far": len(log),
                        "best_so_far": archive.items[0].fitness if archive.items else None,
                        "valid_evaluations_so_far": valid_count, "distinct_valid_so_far": len(seen_valid)})
        generation += 1
    finalists = [{"rank": i + 1, "design_id": t.identity, "found_at_evaluation": t.evaluation,
                  "fitness": t.fitness, "genome": asdict(t.genome), "evaluation": t.result}
                 for i, t in enumerate(archive.items)]
    return {"schema_version": 1, "method": method, "parameters": asdict(parameters),
            "fitness_settings": asdict(context.fitness), "search_space": context.space.describe(),
            "context_fingerprint": context.fingerprint, "climate_profile": context.climate.metadata,
            "evaluations_performed": len(log), "valid_evaluations": valid_count,
            "invalid_evaluations": len(log) - valid_count, "duplicate_genome_evaluations": duplicates,
            "distinct_valid_designs": len(seen_valid), "constraint_counts": dict(reasons),
            "evaluation_log": log, "history": history, "finalists": finalists,
            "missing_finalists": 3 - len(finalists),
            "message": ("Tres diseños válidos distintos encontrados" if len(finalists) == 3 else
                        f"Se encontraron {len(finalists)} diseños válidos distintos; faltan {3 - len(finalists)}"),
            "counting_rule": "Cada propuesta, incluso duplicada o inválida, llama al evaluador una vez. "
                             "Élites conservados no consumen llamadas; no hay caché ni evaluaciones ocultas."}


def compare_searches(context, seeds=(7, 19, 41), parameters=None, *, progress=None, cancelled=None):
    parameters = parameters or SearchParameters()
    if not seeds or len(set(seeds)) != len(seeds):
        raise InputError("Indique semillas distintas y no vacías")
    runs, summary = [], []
    for seed in seeds:
        params = replace(parameters, seed=seed)
        pair = []
        for method in ("genetic", "random"):
            offset = len(runs) * params.budget
            def on_progress(current_method, count):
                progress(current_method, offset + count)
            report = run_search(context, method, params,
                                progress=on_progress if progress else None, cancelled=cancelled)
            runs.append(report)
            best = report["finalists"][0] if report["finalists"] else None
            summary.append({"seed": seed, "method": method,
                            "evaluations": report["evaluations_performed"],
                            "valid_evaluations": report["valid_evaluations"],
                            "distinct_valid_designs": report["distinct_valid_designs"],
                            "best_fitness": best["fitness"] if best else None,
                            "best_cost_mxn": best["evaluation"]["accounting"]["cost_mxn"] if best else None,
                            "best_mass_kg": best["evaluation"]["loaded_mass_kg"] if best else None,
                            "best_completeness_pct": best["evaluation"]["thermal_weighted_completeness_pct"] if best else None})
            pair.append(report)
        assert pair[0]["evaluations_performed"] == pair[1]["evaluations_performed"] == params.budget
    return {"schema_version": 1, "context_fingerprint": context.fingerprint,
            "seeds": list(seeds), "budget_per_method_per_seed": parameters.budget,
            "summary": summary, "runs": runs}
