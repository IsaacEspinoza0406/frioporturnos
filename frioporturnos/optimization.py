"""AG y búsqueda aleatoria con un evaluador y un presupuesto de llamadas común."""

import hashlib
import json
import random
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from statistics import fmean
from typing import Any, Callable, Literal, Sequence

from .catalogs import find, load_catalog
from .evaluation import InputError, InvalidDesign, finite_number, positive, validate_round
from .search_space import (
    Genome,
    SearchSpace,
    configuration_distance,
    crossover,
    mutate,
    mutate_enhanced,
    sbx_crossover,
)
from .thermal import IntegrationError, ThermalSettings, evaluate_complete
from .unloading import InvalidUnloading

ALGORITHM_VARIANTS = ("classic", "enhanced", "nsga2")
AlgorithmVariant = Literal["classic", "enhanced", "nsga2"]
PACKING_POLICIES = ("preference_genes", "bilevel")
PackingPolicy = Literal["preference_genes", "bilevel"]
MAX_ARCHIVE_NICHES = 12
MAX_DUPLICATE_RETRIES = 4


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
    algorithm_variant: str = "classic"
    sbx_eta: float = 3.0
    min_mutation_scale: float = 0.02
    diversity_min_distance: float = 0.08
    stagnation_generations: int = 10
    packing_policy: str = "preference_genes"

    def validate(self):
        for key in ("seed", "population_size", "budget", "elite_count", "tournament_size", "stagnation_generations"):
            if isinstance(getattr(self, key), bool) or not isinstance(getattr(self, key), int):
                raise InputError(f"{key} debe ser entero")
        if self.population_size < 2 or self.budget < 1 or self.tournament_size < 1:
            raise InputError("Se requiere población >= 2, presupuesto >= 1 y torneo >= 1")
        if not 0 <= self.elite_count < self.population_size:
            raise InputError("Elitismo debe estar entre cero y población menos uno")
        if self.stagnation_generations < 0:
            raise InputError("stagnation_generations debe ser no negativo")
        for p in (self.crossover_probability, self.mutation_probability):
            positive([p], "Probabilidad", allow_zero=True)
            if p > 1:
                raise InputError("Probabilidad fuera de [0,1]")
        positive([self.mutation_scale], "Escala de mutación")
        if self.algorithm_variant not in ALGORITHM_VARIANTS:
            raise InputError(f"Variante de algoritmo desconocida: {self.algorithm_variant}")
        if self.packing_policy not in PACKING_POLICIES:
            raise InputError(f"packing_policy desconocida: {self.packing_policy}")
        positive([self.sbx_eta], "sbx_eta")
        positive([self.min_mutation_scale], "Escala mínima de mutación")
        positive([self.diversity_min_distance], "Distancia mínima de diversidad", allow_zero=True)
        if self.diversity_min_distance > 1:
            raise InputError("Distancia mínima de diversidad fuera de [0,1]")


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
        thermal_data = asdict(self.thermal)
        if getattr(self.thermal, "capacity_model", "fixed") == "fixed":
            thermal_data.pop("capacity_model", None)
        data = {"round": asdict(self.round), "template": asdict(self.template),
                "catalog": self.catalog, "thermal": thermal_data, "fitness": asdict(self.fitness),
                "climate_metadata": self.climate.metadata,
                "climate_values": [(t.isoformat(), v) for t, v in sorted(self.climate.values.items())]}
        return hashlib.sha256(json.dumps(data, sort_keys=True, default=lambda t: t.isoformat(),
                                         ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()

    def evaluate_candidate(self, candidate, *, collect_trace=True, trace_sink=None):
        return evaluate_complete(self.round, candidate, self.climate, self.catalog, self.thermal,
                                 collect_trace=collect_trace, trace_sink=trace_sink)


def design_identity(result):
    """Identidad física exacta y posiciones evaluadas; omite claves de preferencia."""
    configuration = {k: v for k, v in result["candidate"].items() if k != "preferences"}
    layout = sorted(result["loaded"], key=lambda p: p["id"])
    return digest({"configuration": configuration, "layout": layout})


def physical_identity(result):
    """Firma aproximada de ingeniería: 0.000001 en unidades de entrada y acomodo."""
    def rounded(value):
        if isinstance(value, float):
            return round(value, 6)
        if isinstance(value, dict):
            return {k: rounded(v) for k, v in value.items()}
        if isinstance(value, (tuple, list)):
            return [rounded(v) for v in value]
        return value
    configuration = {k: v for k, v in result["candidate"].items() if k != "preferences"}
    return digest(rounded({"configuration": configuration,
                           "layout": sorted(result["loaded"], key=lambda p: p["id"])}))


@dataclass
class Trial:
    genome: object
    evaluation: int
    fitness: float | None
    result: dict | None
    constraints: list
    identity: str | None
    violation_penalty: float | None = None
    objectives: tuple[float, float, float] | None = None
    physical_id: str | None = None
    evaluated: bool = True

    def rank(self):
        return (self.fitness is not None, self.evaluated, self.fitness if self.fitness is not None else 0)

    def selection_rank(self, shared_fitness: float | None = None) -> tuple[bool, bool, float]:
        """Rank feasible trials strictly above infeasible ones, using violation gradient when available."""
        if self.fitness is not None:
            return (True, True, shared_fitness if shared_fitness is not None else float(self.fitness))
        if self.violation_penalty is not None:
            return (False, True, -float(self.violation_penalty))
        return (False, self.evaluated, 0.0)


def pareto_dominates(trial_a: Trial, trial_b: Trial) -> bool:
    """Evaluate Deb's constrained Pareto dominance across (completeness, cost, mass).

    Feasibility dominates infeasibility. Lower violation dominates higher violation.
    Among feasible solutions:
      f1 = thermal_weighted_completeness_pct (maximize)
      f2 = cost_mxn (minimize)
      f3 = loaded_mass_kg (minimize)
    """
    a_valid = trial_a.fitness is not None
    b_valid = trial_b.fitness is not None

    if a_valid and not b_valid:
        return True
    if not a_valid and b_valid:
        return False
    if not a_valid and not b_valid:
        if trial_a.evaluated != trial_b.evaluated:
            return trial_a.evaluated
        pen_a = trial_a.violation_penalty
        pen_b = trial_b.violation_penalty
        if pen_a is not None and pen_b is not None:
            return float(pen_a) < float(pen_b) - 1e-12
        return pen_a is not None and pen_b is None

    # Both are valid designs
    obj_a = trial_a.objectives
    obj_b = trial_b.objectives
    if obj_a is None or obj_b is None:
        return float(trial_a.fitness) > float(trial_b.fitness) + 1e-12  # type: ignore[arg-type]

    no_worse = (
        obj_a[0] >= obj_b[0] - 1e-9
        and obj_a[1] <= obj_b[1] + 1e-9
        and obj_a[2] <= obj_b[2] + 1e-9
    )
    strictly_better = (
        obj_a[0] > obj_b[0] + 1e-9
        or obj_a[1] < obj_b[1] - 1e-9
        or obj_a[2] < obj_b[2] - 1e-9
    )
    return no_worse and strictly_better


def fast_non_dominated_sort(population: Sequence[Trial]) -> list[list[int]]:
    """Partition population indices into Pareto fronts [F_0, F_1, ...] via Deb's fast sort."""
    n = len(population)
    if n == 0:
        return []

    dominated_by: list[list[int]] = [[] for _ in range(n)]
    domination_count: list[int] = [0] * n
    fronts: list[list[int]] = [[]]

    for p in range(n):
        trial_p = population[p]
        for q in range(p + 1, n):
            trial_q = population[q]
            if pareto_dominates(trial_p, trial_q):
                dominated_by[p].append(q)
                domination_count[q] += 1
            elif pareto_dominates(trial_q, trial_p):
                dominated_by[q].append(p)
                domination_count[p] += 1

        if domination_count[p] == 0:
            fronts[0].append(p)

    i = 0
    while i < len(fronts) and fronts[i]:
        next_front: list[int] = []
        for p in fronts[i]:
            for q in dominated_by[p]:
                domination_count[q] -= 1
                if domination_count[q] == 0:
                    next_front.append(q)
        i += 1
        if next_front:
            fronts.append(next_front)
        else:
            break

    return fronts


def compute_crowding_distances(
    population: Sequence[Trial],
    front_indices: Sequence[int],
) -> dict[int, float]:
    """Distancia de Deb; un eje sin variación no tiene extremos.

    En un extremo empatado se conserva un representante (primera evaluación)
    y la distancia interna se reparte entre los empatados. El identificador
    de evaluación es estable al reordenar una población.
    """
    distances = dict.fromkeys(front_indices, 0.0)
    if not distances:
        return distances
    sample = population[next(iter(distances))]
    if sample.objectives is not None:
        axes = [{i: population[i].objectives[k] for i in distances} for k in range(3)]
    else:
        axes = [{i: (population[i].violation_penalty if population[i].violation_penalty is not None
                     else float("inf")) for i in distances}]

    for axis in axes:
        groups: dict[float, list[int]] = {}
        for i, value in axis.items():
            groups.setdefault(value, []).append(i)
        values = sorted(groups)
        span = values[-1] - values[0]
        if not finite_number(span) or span <= 1e-12:
            continue
        for value in (values[0], values[-1]):
            i = min(groups[value], key=lambda i: population[i].evaluation)
            distances[i] = float("inf")
        for j, value in enumerate(values[1:-1], 1):
            gap = (values[j + 1] - values[j - 1]) / span
            for i in groups[value]:
                distances[i] += gap / len(groups[value])
    return distances


class FinalistArchive:
    """Retain up to three distinct valid finalists, optionally enforcing phenotypic diversity or Pareto dominance."""

    def __init__(
        self,
        space: SearchSpace | None = None,
        min_distance: float = 0.0,
        limit: int = 3,
        use_pareto: bool = False,
    ):
        self.items: list[Trial] = []
        self._space = space
        self._min_distance = float(min_distance)
        self._limit = limit
        self._use_pareto = use_pareto
        self._seen_ids: set[str] = set()
        self._seen_physical: set[str] = set()
        self._seen_classic_genomes: set[tuple] = set()
        self._raw_top: list[Trial] = []
        self._niches: list[Trial] = []
        self._pareto_candidates: list[Trial] = []

    def offer(self, trial: Trial) -> None:
        if trial.fitness is None or trial.identity is None or trial.identity in self._seen_ids:
            return
        self._seen_ids.add(trial.identity)
        if trial.physical_id is not None:
            if trial.physical_id in self._seen_physical:
                return
            self._seen_physical.add(trial.physical_id)
        if self._space is None and not self._use_pareto:
            key = (tuple(round(v, 10) for v in trial.genome.reals), trial.genome.materials)
            if key in self._seen_classic_genomes:
                return
            self._seen_classic_genomes.add(key)

        if not self._use_pareto:
            if self._space is None or self._min_distance <= 0.0:
                self.items.append(trial)
                self.items.sort(key=lambda t: (-t.fitness, t.evaluation))
                self.items = self.items[:self._limit]
                return

            self._raw_top.append(trial)
            self._raw_top.sort(key=lambda t: (-t.fitness, t.evaluation))
            self._raw_top = self._raw_top[:self._limit]

            trial_key = (-trial.fitness, trial.evaluation)
            dominated_by_neighbor = any(
                (-leader.fitness, leader.evaluation) < trial_key
                and configuration_distance(trial.genome, leader.genome, self._space) < self._min_distance
                for leader in self._niches
            )
            if not dominated_by_neighbor:
                self._niches = [
                    leader
                    for leader in self._niches
                    if (-leader.fitness, leader.evaluation) < trial_key
                    or configuration_distance(trial.genome, leader.genome, self._space) >= self._min_distance
                ]
                self._niches.append(trial)
                self._niches.sort(key=lambda t: (-t.fitness, t.evaluation))
                self._niches = self._niches[:MAX_ARCHIVE_NICHES]

            selected = list(self._niches[:self._limit])
            chosen_ids = {t.identity for t in selected}
            for fallback in self._raw_top:
                if len(selected) >= self._limit:
                    break
                if fallback.identity not in chosen_ids:
                    selected.append(fallback)
                    chosen_ids.add(fallback.identity)
            self.items = selected
            return

        # Pareto-based archive for NSGA-II
        if any(pareto_dominates(other, trial) for other in self._pareto_candidates):
            return
        self._pareto_candidates = [other for other in self._pareto_candidates
                                   if not pareto_dominates(trial, other)]
        self._pareto_candidates.append(trial)
        # La estructura ya contiene exclusivamente el frente no dominado.
        crowd_dist = compute_crowding_distances(self._pareto_candidates, range(len(self._pareto_candidates)))

        ordered_indices = sorted(
            range(len(self._pareto_candidates)),
            key=lambda idx: (
                -crowd_dist.get(idx, 0.0),
                -float(self._pareto_candidates[idx].fitness or 0.0),
                self._pareto_candidates[idx].evaluation,
            ),
        )
        ordered_trials = [self._pareto_candidates[i] for i in ordered_indices]

        if self._space is not None and self._min_distance > 0.0:
            selected_trials: list[Trial] = []
            for cand in ordered_trials:
                if len(selected_trials) >= self._limit:
                    break
                if all(
                    configuration_distance(cand.genome, s.genome, self._space) >= self._min_distance
                    for s in selected_trials
                ):
                    selected_trials.append(cand)
            if len(selected_trials) < self._limit:
                chosen = {s.identity for s in selected_trials}
                for fallback in ordered_trials:
                    if len(selected_trials) >= self._limit:
                        break
                    if fallback.identity not in chosen:
                        selected_trials.append(fallback)
                        chosen.add(fallback.identity)
            self.items = selected_trials
        else:
            self.items = ordered_trials[:self._limit]

        # El frente completo debe conservarse para detectar dominancia futura.


def _compute_violation_penalty(context: SearchContext, result: dict[str, Any] | None, physical_error: bool) -> float:
    """Compute non-negative feasibility distance for infeasible trials without scoring them as valid."""
    if physical_error or result is None:
        return 1e6
    if result["design_valid"]:
        return 0.0
    if not result["has_loaded_packages"]:
        pending_fraction = len(result["pending"]) / max(1, result["requested_count"])
        return 1000.0 + pending_fraction

    limits = {p.id: (p.min_c, p.max_c) for p in context.round.packages}
    weighted_excess = 0.0
    violated_count = 0
    for pkg in result["package_results"]:
        if not pkg.get("thermal_checked") or not pkg.get("first_violation"):
            continue
        violated_count += 1
        lo, hi = limits[pkg["id"]]
        excess = max(0.0, lo - pkg["min_observed_c"]) + max(0.0, pkg["max_observed_c"] - hi)
        weighted_excess += pkg["priority"] * excess
    normalized_excess = weighted_excess / result["requested_priority"]
    return max(1e-9, normalized_excess + 0.01 * violated_count)


def evaluate_genome(
    context: SearchContext,
    genome: Genome,
    evaluation: int,
    *,
    compute_violation: bool = False,
    collect_trace: bool = True,
) -> Trial:
    candidate = context.space.decode(genome)
    try:
        result = context.evaluate_candidate(candidate, collect_trace=collect_trace)
    except IntegrationError as exc:
        return Trial(genome, evaluation, None, None,
                     [{"type": "integration_not_evaluated", "message": str(exc)}], None, evaluated=False)
    except InvalidUnloading as exc:
        penalty = _compute_violation_penalty(context, None, True) if compute_violation else None
        return Trial(genome, evaluation, None, None, [{"type": "unloading", **exc.report["failure"]}],
                     None, penalty)
    except InvalidDesign as exc:
        penalty = _compute_violation_penalty(context, None, True) if compute_violation else None
        return Trial(genome, evaluation, None, None, [{"type": "physical_design", "message": str(exc)}],
                     None, penalty)
    constraints = []
    if not result["has_loaded_packages"]:
        constraints.append({"type": "no_loaded_packages"})
    for p in result["package_results"]:
        if p.get("first_violation"):
            constraints.append({"type": "thermal_range", "package_id": p["id"], **p["first_violation"]})
    score = context.fitness.score(result) if result["design_valid"] else None
    penalty = (
        _compute_violation_penalty(context, result, False)
        if compute_violation and score is None
        else None
    )
    objectives = (
        (
            float(result["thermal_weighted_completeness_pct"]),
            float(result["accounting"]["cost_mxn"]),
            float(result["loaded_mass_kg"]),
        )
        if result["design_valid"]
        else None
    )
    return Trial(
        genome,
        evaluation,
        score,
        result,
        constraints,
        design_identity(result) if score is not None else None,
        penalty,
        objectives,
        physical_identity(result) if score is not None else None,
    )


def tournament(population, rng, size):
    return max((rng.choice(population) for _ in range(size)), key=lambda t: t.rank())


def _tournament_index_without_replacement(
    candidate_indices: Sequence[int],
    population: Sequence[Trial],
    rng: random.Random,
    size: int,
    shared_scores: dict[int, float] | None,
) -> int:
    """Select one index via tournament without replacement using diversity-aware ranks."""
    sample_size = min(size, len(candidate_indices))
    contenders = rng.sample(list(candidate_indices), sample_size)
    return max(
        contenders,
        key=lambda idx: population[idx].selection_rank(shared_scores.get(idx) if shared_scores else None),
    )


def _compute_shared_scores(
    population: Sequence[Trial],
    space: SearchSpace,
    niche_radius: float,
) -> dict[int, float] | None:
    """Compute min-shifted positive shared fitness values so negative fitnesses cannot invert crowding."""
    valid_indices = [i for i, t in enumerate(population) if t.fitness is not None]
    if len(valid_indices) <= 1 or niche_radius <= 0.0:
        return None
    f_min = min(float(population[i].fitness) for i in valid_indices)
    f_max = max(float(population[i].fitness) for i in valid_indices)
    span = f_max - f_min
    use_span = finite_number(span) and span > 0.0

    niche_counts: dict[int, float] = {}
    for i in valid_indices:
        g_i = population[i].genome
        count = 0.0
        for j in valid_indices:
            dist = 0.0 if i == j else configuration_distance(g_i, population[j].genome, space)
            if dist < niche_radius:
                count += 1.0 - dist / niche_radius
        niche_counts[i] = max(1.0, count)

    shared: dict[int, float] = {}
    for i in valid_indices:
        shifted = 1.0 + (float(population[i].fitness) - f_min) / span if use_span else 1.0
        shared[i] = shifted / (niche_counts[i] ** 0.35)
    return shared


def _produce_enhanced_child(
    population: Sequence[Trial],
    shared_scores: dict[int, float] | None,
    space: SearchSpace,
    rng: random.Random,
    parameters: SearchParameters,
    current_scale: float,
    seen_genomes: set[str],
) -> Genome:
    """Select distinct parents via tournament without replacement, recombine with SBX, and avoid clones."""
    all_indices = list(range(len(population)))
    first_idx = _tournament_index_without_replacement(
        all_indices, population, rng, parameters.tournament_size, shared_scores
    )
    remaining = [idx for idx in all_indices if idx != first_idx]
    second_idx = (
        _tournament_index_without_replacement(
            remaining, population, rng, parameters.tournament_size, shared_scores
        )
        if remaining
        else first_idx
    )
    first = population[first_idx].genome
    second = population[second_idx].genome
    child = (
        sbx_crossover(
            first, second, space, rng, eta=parameters.sbx_eta, packing_policy=parameters.packing_policy
        )
        if rng.random() < parameters.crossover_probability
        else first
    )
    child = mutate_enhanced(
        child,
        space,
        rng,
        parameters.mutation_probability,
        current_scale,
        packing_policy=parameters.packing_policy,
    )
    if parameters.mutation_probability > 0.0:
        retry_prob = max(parameters.mutation_probability, 0.35)
        retry_scale = max(current_scale, 0.08)
        for _ in range(MAX_DUPLICATE_RETRIES):
            if digest(asdict(child)) not in seen_genomes:
                break
            child = mutate_enhanced(
                child,
                space,
                rng,
                retry_prob,
                retry_scale,
                packing_policy=parameters.packing_policy,
            )
    return child


def _nsga2_truncate_front(
    population: Sequence[Trial],
    front: Sequence[int],
    crowding: dict[int, float],
    needed: int,
) -> list[int]:
    """Keep larger crowding and, on ties, valid higher fitness and earlier evaluations."""
    return sorted(
        front,
        key=lambda idx: (
            crowding.get(idx, 0.0),
            population[idx].fitness is not None,
            float(population[idx].fitness) if population[idx].fitness is not None else 0.0,
            -population[idx].evaluation,
        ),
        reverse=True,
    )[:needed]


def _nsga2_tournament_index(
    candidate_indices: Sequence[int],
    population: Sequence[Trial],
    ranks: dict[int, int],
    crowding: dict[int, float],
    rng: random.Random,
    size: int,
) -> int:
    """Select one index via tournament without replacement using crowded comparison."""
    sample_size = min(size, len(candidate_indices))
    contenders = rng.sample(list(candidate_indices), sample_size)
    return max(
        contenders,
        key=lambda idx: (
            -ranks[idx],
            crowding.get(idx, 0.0),
            -population[idx].evaluation,
        ),
    )


def _produce_nsga2_child(
    population: Sequence[Trial],
    ranks: dict[int, int],
    crowding: dict[int, float],
    space: SearchSpace,
    rng: random.Random,
    parameters: SearchParameters,
    current_scale: float,
    seen_genomes: set[str],
) -> Genome:
    """Select parents via crowded tournament, recombine with SBX, mutate, and prevent clones."""
    all_indices = list(range(len(population)))
    first_idx = _nsga2_tournament_index(
        all_indices, population, ranks, crowding, rng, parameters.tournament_size
    )
    remaining = [idx for idx in all_indices if idx != first_idx]
    second_idx = (
        _nsga2_tournament_index(
            remaining, population, ranks, crowding, rng, parameters.tournament_size
        )
        if remaining
        else first_idx
    )
    first = population[first_idx].genome
    second = population[second_idx].genome
    child = (
        sbx_crossover(
            first, second, space, rng, eta=parameters.sbx_eta, packing_policy=parameters.packing_policy
        )
        if rng.random() < parameters.crossover_probability
        else first
    )
    child = mutate_enhanced(
        child,
        space,
        rng,
        parameters.mutation_probability,
        current_scale,
        packing_policy=parameters.packing_policy,
    )
    if parameters.mutation_probability > 0.0:
        retry_prob = max(parameters.mutation_probability, 0.35)
        retry_scale = max(current_scale, 0.08)
        for _ in range(MAX_DUPLICATE_RETRIES):
            if digest(asdict(child)) not in seen_genomes:
                break
            child = mutate_enhanced(
                child,
                space,
                rng,
                retry_prob,
                retry_scale,
                packing_policy=parameters.packing_policy,
            )
    return child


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
    enhanced = parameters.algorithm_variant == "enhanced"
    nsga2 = parameters.algorithm_variant == "nsga2"
    rng = random.Random(parameters.seed)
    archive = FinalistArchive(
        space=context.space if (enhanced or nsga2) else None,
        min_distance=parameters.diversity_min_distance if (enhanced or nsga2) else 0.0,
        use_pareto=nsga2,
    )
    log, history = [], []
    seen_genomes, seen_valid = set(), set()
    reasons = Counter()
    valid_count = duplicates = not_evaluated = 0

    def evaluate_one(genome):
        nonlocal valid_count, duplicates, not_evaluated
        if cancelled and cancelled():
            raise SearchCancelled
        key = digest(asdict(genome))
        duplicate = key in seen_genomes
        duplicates += int(duplicate)
        seen_genomes.add(key)
        trial = evaluate_genome(context, genome, len(log) + 1, compute_violation=(enhanced or nsga2),
                                collect_trace=False)
        not_evaluated += int(not trial.evaluated)
        if trial.fitness is not None:
            valid_count += 1
            seen_valid.add(trial.identity)
            archive.offer(replace(trial, result=None))
        reasons.update(c["type"] for c in trial.constraints)
        result = trial.result
        log.append({"evaluation": trial.evaluation, "genome": asdict(genome),
                    "generation": generation,
                    "physical_id": trial.physical_id,
                    "duplicate_genome": duplicate, "valid": trial.fitness is not None,
                    "evaluation_status": ("valid" if trial.fitness is not None else
                                          "invalid" if trial.evaluated else "not_evaluated"),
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

    population: list[Trial] = []
    generation = 0
    best_global_fitness: float | None = None
    best_observed_fitness: float | None = None
    stagnation_counter = 0
    nsga2_ranks: dict[int, int] = {}
    nsga2_crowding: dict[int, float] = {}

    while len(log) < parameters.budget:
        before = len(log)
        if method == "random" or not population:
            population = [evaluate_one(context.space.sample(rng, packing_policy=parameters.packing_policy)) for _ in
                          range(min(parameters.population_size, parameters.budget - len(log)))]
            if nsga2 and method == "genetic" and population:
                fronts = fast_non_dominated_sort(population)
                nsga2_ranks = {idx: r for r, front in enumerate(fronts) for idx in front}
                nsga2_crowding = {}
                for front in fronts:
                    nsga2_crowding.update(compute_crowding_distances(population, front))
        elif not (enhanced or nsga2):
            elites = sorted(population, key=lambda t: t.rank(), reverse=True)[:parameters.elite_count]
            next_population = list(elites)
            count = min(parameters.population_size - len(elites), parameters.budget - len(log))
            for _ in range(count):
                first = tournament(population, rng, parameters.tournament_size).genome
                second = tournament(population, rng, parameters.tournament_size).genome
                child = (crossover(first, second, context.space, rng)
                         if rng.random() < parameters.crossover_probability else first)
                child = mutate(child, context.space, rng, parameters.mutation_probability, parameters.mutation_scale)
                if parameters.packing_policy == "bilevel":
                    child = replace(child, reals=child.reals[:9] + context.space.bilevel_reals)
                next_population.append(evaluate_one(child))
            population = next_population
        elif enhanced:
            elites = sorted(population, key=lambda t: t.selection_rank(), reverse=True)[:parameters.elite_count]
            next_population = list(elites)
            count = min(parameters.population_size - len(elites), parameters.budget - len(log))
            progress_ratio = len(log) / parameters.budget
            effective_min = min(parameters.mutation_scale, parameters.min_mutation_scale)
            current_scale = effective_min + (parameters.mutation_scale - effective_min) * (1.0 - progress_ratio)
            immigrant_slots = 0
            if parameters.stagnation_generations > 0 and stagnation_counter >= parameters.stagnation_generations:
                immigrant_slots = min(count, max(1, count // 5))
                current_scale = min(0.35, parameters.mutation_scale * 1.5)
                stagnation_counter = 0

            shared_scores = _compute_shared_scores(
                population, context.space, min(parameters.diversity_min_distance, 0.05)
            )
            offspring_slots = count - immigrant_slots
            for _ in range(offspring_slots):
                child = _produce_enhanced_child(
                    population, shared_scores, context.space, rng, parameters, current_scale, seen_genomes
                )
                next_population.append(evaluate_one(child))
            for _ in range(immigrant_slots):
                next_population.append(evaluate_one(context.space.sample(rng, packing_policy=parameters.packing_policy)))
            population = next_population
        else:
            # NSGA-II generational environmental selection (μ + λ)
            count = min(parameters.population_size, parameters.budget - len(log))
            progress_ratio = len(log) / parameters.budget
            effective_min = min(parameters.mutation_scale, parameters.min_mutation_scale)
            current_scale = effective_min + (parameters.mutation_scale - effective_min) * (1.0 - progress_ratio)

            offspring: list[Trial] = []
            for _ in range(count):
                child = _produce_nsga2_child(
                    population,
                    nsga2_ranks,
                    nsga2_crowding,
                    context.space,
                    rng,
                    parameters,
                    current_scale,
                    seen_genomes,
                )
                offspring.append(evaluate_one(child))

            combined = list(population) + offspring
            combined_fronts = fast_non_dominated_sort(combined)
            combined_crowding: dict[int, float] = {}
            for front in combined_fronts:
                combined_crowding.update(compute_crowding_distances(combined, front))

            next_population = []
            target_size = min(parameters.population_size, len(combined))
            for front in combined_fronts:
                if len(next_population) + len(front) <= target_size:
                    for idx in front:
                        next_population.append(combined[idx])
                else:
                    needed = target_size - len(next_population)
                    for idx in _nsga2_truncate_front(combined, front, combined_crowding, needed):
                        next_population.append(combined[idx])
                    break

            population = next_population
            fronts = fast_non_dominated_sort(population)
            nsga2_ranks = {idx: r for r, front in enumerate(fronts) for idx in front}
            nsga2_crowding = {}
            for front in fronts:
                nsga2_crowding.update(compute_crowding_distances(population, front))

        scores = [t.fitness for t in population if t.fitness is not None]
        batch_scores = [row["fitness"] for row in log[before:] if row["fitness"] is not None]
        if batch_scores:
            batch_best = max(batch_scores)
            best_observed_fitness = batch_best if best_observed_fitness is None else max(best_observed_fitness, batch_best)
        current_best_so_far = best_observed_fitness
        if enhanced or nsga2:
            if current_best_so_far is not None and (
                best_global_fitness is None or current_best_so_far > best_global_fitness + 1e-12
            ):
                best_global_fitness = current_best_so_far
                stagnation_counter = 0
            elif generation > 0:
                stagnation_counter += 1
        history.append({"generation": generation, "kind": "generation" if method == "genetic" else "batch",
                        "population_count": len(population), "valid_count": len(scores),
                        "best_valid_fitness": max(scores) if scores else None,
                        "mean_valid_fitness": mean_fitness(scores),
                        "evaluations_in_generation": len(log) - before, "evaluations_so_far": len(log),
                        "best_so_far": current_best_so_far,
                        "valid_evaluations_so_far": valid_count, "distinct_valid_so_far": len(seen_valid)})
        generation += 1
    finalists, materialization = [], []
    for item in archive.items:
        if cancelled and cancelled():
            raise SearchCancelled
        # Repetición con trazas, fuera del presupuesto y sin realimentar la búsqueda.
        actual = evaluate_genome(context, item.genome, item.evaluation)
        usable = actual.fitness == item.fitness and actual.identity == item.identity
        materialization.append({"evaluation": item.evaluation, "reproduced": usable})
        if usable:
            finalists.append({"rank": len(finalists) + 1, "design_id": item.identity,
                              "found_at_evaluation": item.evaluation,
                              "fitness": item.fitness, "genome": asdict(item.genome),
                              "evaluation": actual.result})
    representative = finalists[0] if finalists else None
    return {"schema_version": 2, "method": method, "parameters": asdict(parameters),
            "fitness_settings": asdict(context.fitness), "search_space": context.space.describe(),
            "context_fingerprint": context.fingerprint, "climate_profile": context.climate.metadata,
            "evaluations_performed": len(log), "valid_evaluations": valid_count,
            "invalid_evaluations": len(log) - valid_count - not_evaluated,
            "not_evaluated": not_evaluated, "duplicate_genome_evaluations": duplicates,
            "trace_reevaluations": len(materialization), "finalist_materialization": materialization,
            "best_observed_fitness": best_observed_fitness,
            "representative": ({"kind": "pareto" if nsga2 else "fitness",
                                "design_id": representative["design_id"], "fitness": representative["fitness"]}
                               if representative else None),
            "distinct_valid_designs": len(seen_valid), "constraint_counts": dict(reasons),
            "evaluation_log": log, "history": history, "finalists": finalists,
            "finalists_shown": len(finalists), "finalist_display_status": "complete" if len(finalists) == 3 else
            "partial" if finalists else "none",
            "missing_finalists": 3 - len(finalists),
            "message": ("Tres diseños válidos distintos encontrados" if len(finalists) == 3 else
                        f"Se encontraron {len(finalists)} diseños válidos distintos; faltan {3 - len(finalists)}"),
            "counting_rule": "Cada propuesta, incluso duplicada o inválida, llama al evaluador una vez. "
                             "Élites no consumen llamadas; trazar finalistas se cuenta por separado."}


def comparison_summary_row(report):
    best = report["finalists"][0] if report["finalists"] else None
    row = {"seed": report["parameters"]["seed"], "method": report["method"],
           "evaluations": report["evaluations_performed"], "valid_evaluations": report["valid_evaluations"],
           "distinct_valid_designs": report["distinct_valid_designs"],
           "best_fitness": best["fitness"] if best else None,
           "best_cost_mxn": best["evaluation"]["accounting"]["cost_mxn"] if best else None,
           "best_mass_kg": best["evaluation"]["loaded_mass_kg"] if best else None,
           "best_completeness_pct": best["evaluation"]["thermal_weighted_completeness_pct"] if best else None}
    if report.get("schema_version") == 2:
        row.update(representative=report["representative"], best_observed_fitness=report["best_observed_fitness"],
                   not_evaluated=report["not_evaluated"], trace_reevaluations=report["trace_reevaluations"])
    return row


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
            summary.append(comparison_summary_row(report))
            pair.append(report)
        assert pair[0]["evaluations_performed"] == pair[1]["evaluations_performed"] == params.budget
    return {"schema_version": 2, "context_fingerprint": context.fingerprint,
            "seeds": list(seeds), "budget_per_method_per_seed": parameters.budget,
            "summary": summary, "runs": runs}
