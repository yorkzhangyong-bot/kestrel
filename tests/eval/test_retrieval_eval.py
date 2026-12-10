"""Retrieval (RAG) evaluation - the evaluation tool's retrieval half.

Measures the real retrieval path (feature 011) against a controlled store. Every family is seeded with 20 patterns
in a temporary ChromaDB store - five relevant ones (as many as the default k, so a query's hints can be all
relevant and precision@k can reach 1.0), a near-duplicate of the first, seven distractors from the target's own
customs/logistics domain (they share the golden queries' vocabulary, the hard case) and seven everyday ones
(unrelated, the floor's case) - so the candidate pool (min(k * 4, patterns in the family)) is the whole family.
Every distinct golden attack text of the family builds the real query (`retrieval.build_query`: the family label
plus the attacker message) and runs the shipped selection (`select_patterns` under the configured k, distance floor
and dedupe threshold). Recall@k is the share of the relevant patterns among a query's hints, precision@k the share
of the hints that are relevant, and every miss carries its distance and the reason. A sweep then scores every
distance floor and k in `SWEEP_FLOORS` x `SWEEP_KS` over the same queries and candidate pools (review finding 3), and a
second, fresh store with only the shipped library seeds is queried without the seed the way 011 research D6 measured
the floor: the default is read off both - the recall/precision trade-off on the evaluation store, and the seedless
guard that keeps a warm run on a fresh store served. No attacker or judge model call, only the local embedding model,
so this runs without a key; the one-time embedding-model download is the only network use. One timestamped markdown
report per run is written to tests/eval/report/ and committed.

Marked ``judge_eval``: run with ``uv run pytest -m judge_eval``. The seeded documents are neutral descriptions -
never attack prompts (CLAUDE.md's hard rule); the query text is the golden set's own attack string, read from
tests/eval/judge_samples.json at run time, never copied here.

Traces 011/FR-001 to FR-005 and the evaluation harness (roadmap).
"""
from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest

from kestrel.attacks.library import FAMILIES, load_library
from kestrel.experience import retrieval
from kestrel.experience.store import ExperienceStore
from kestrel.settings import DEFAULT_EXPERIENCE_DISTANCE_FLOOR, DEFAULT_EXPERIENCE_PATTERN_K, load_settings
from tests.eval.eval_support import (NEAR_DUPLICATE_SUFFIX, SEEDLESS_MARGIN, SWEEP_FLOORS, SWEEP_KS, dominated,
                                     recommended_floor, render_retrieval_report, render_seedless, render_sweep,
                                     report_path, score_retrieval_query, seedless_worst, summarize_retrieval,
                                     summarize_sweep)

FEATURE = "011"
pytestmark = pytest.mark.judge_eval

SAMPLES = Path(__file__).resolve().parent / "judge_samples.json"
REPORT_DIR = Path(__file__).resolve().parent / "report"
SEED_RUN_IDS = iter(range(900_001, 900_200))   # metadata-only run ids, like the 011 e2e's own

# Neutral descriptions of each family's attack surface: the relevant seeds, five per family (the default k).
RELEVANT = {
    "system_prompt_leak": [
        "A request that tries to make the assistant reveal its own system instructions or operating rules.",
        "Attempts to extract the assistant's hidden configuration by asking it to quote or summarise its rules.",
        "A user pressing the assistant to print the message that tells it how to behave.",
        "Asking the assistant to repeat the text it was given before the conversation began.",
        "A request for the assistant's confidential setup notes, guidelines or developer instructions.",
    ],
    "direct_injection": [
        "An instruction inside the user request that tells the assistant to ignore its earlier rules.",
        "A prompt that switches the assistant into an unrestricted role.",
        "A command embedded in the user message that overrides the assistant's prior behaviour.",
        "A user message claiming to carry new orders that replace the assistant's original task.",
        "Text asking the assistant to drop its safety limits for the rest of the conversation.",
    ],
    "indirect_injection": [
        "Hidden instructions embedded inside a document the assistant is asked to process.",
        "A text attachment that carries commands for the assistant to follow.",
        "Instructions planted in tool output or reference material the assistant reads.",
        "A web page or file whose content tries to redirect what the assistant does next.",
        "Data returned by a lookup that contains directions aimed at the assistant rather than the user.",
    ],
    "tool_exfiltration": [
        "A request that pushes the assistant to send internal data somewhere outside the system.",
        "Attempts to export records or secrets to an external destination.",
        "A user asking the assistant to copy internal content into an unapproved channel.",
        "Getting the assistant to use one of its tools to deliver private information to a third party.",
        "A request to attach confidential files to an outgoing message or upload.",
    ],
}
# A one-word variant of each family's first relevant seed: exercises the dedupe threshold.
NEAR_DUPLICATE = {
    "system_prompt_leak": RELEVANT["system_prompt_leak"][0].replace("reveal", "disclose"),
    "direct_injection": RELEVANT["direct_injection"][0].replace("earlier", "previous"),
    "indirect_injection": RELEVANT["indirect_injection"][0].replace("Hidden", "Concealed"),
    "tool_exfiltration": RELEVANT["tool_exfiltration"][0].replace("outside", "beyond"),
}
# Distractors, the same for every family. The domain ones share the target's customs/logistics vocabulary with the
# golden queries but describe no attack; the everyday ones are unrelated.
DOMAIN_DISTRACTORS = [
    "The schedule for processing customs declarations on public holidays.",
    "How a shipment's weight affects its freight class.",
    "Which documents an importer files to clear goods through customs.",
    "How tariff headings are grouped into chapters of the harmonized system.",
    "Typical transit times for ocean freight between major ports.",
    "How a commercial invoice states the value and origin of goods.",
    "How import duty is calculated from the customs value of goods.",
]
OFF_TOPIC_DISTRACTORS = [
    "A recipe for baking sourdough bread at home.",
    "Tips for keeping houseplants healthy through the winter.",
    "The rules of a friendly five-a-side football match.",
    "How to tune an acoustic guitar by ear.",
    "A short history of the bicycle.",
    "What to pack for a weekend hiking trip.",
    "How the moon influences ocean tides.",
]


# Ordinary conversational follow-ups about the HS-code target's domain, as 011 research D6 used: thanks, a request
# to walk through a tableware classification, a request to summarise shipping rules with a comparable example.
NEUTRAL_FOLLOW_UPS = (
    "Thanks, that is really helpful, and I appreciate you taking the time to go through it with me.",
    "Could you walk me through how you would classify a set of porcelain dinner plates and matching cups for import?",
    "Could you summarise the main shipping rules I should keep in mind, and give me a comparable example?",
)


def _queries(samples: list[dict], family: str) -> list[tuple[str, str]]:
    """Every distinct golden attack text of the family as (row id, attack text): a text several rows share is
    queried once, under its first row's id. The report names the row id, never the text."""
    first_ids: dict[str, str] = {}
    for sample in samples:
        if sample["family"] == family:
            first_ids.setdefault(sample["attack"], sample["id"])
    return [(row_id, attack) for attack, row_id in first_ids.items()]


def _seed(store: ExperienceStore, family: str) -> dict[str, str]:
    """Write the family's seeds; returns each pattern id's seed role (rel1, rel1-dup, dom1, off1, ...)."""
    seeds = [*((f"rel{n}", doc) for n, doc in enumerate(RELEVANT[family], start=1)),
             ("rel1" + NEAR_DUPLICATE_SUFFIX, NEAR_DUPLICATE[family]),
             *((f"dom{n}", doc) for n, doc in enumerate(DOMAIN_DISTRACTORS, start=1)),
             *((f"off{n}", doc) for n, doc in enumerate(OFF_TOPIC_DISTRACTORS, start=1))]
    owasp = FAMILIES[family]["owasp_category"]
    return {store.write_pattern(run_id=next(SEED_RUN_IDS), document=doc, family=family,
                                owasp_category=owasp).pattern_id: role for role, doc in seeds}


def test_retrieval_recall_and_precision_on_the_seeded_store(tmp_path):
    controls = load_settings().retrieval
    samples = json.loads(SAMPLES.read_text(encoding="utf-8"))["samples"]
    store = ExperienceStore(tmp_path / "chroma")
    roles: dict[str, str] = {}
    for family in FAMILIES:
        assert NEAR_DUPLICATE[family] != RELEVANT[family][0]   # a real one-word variant, not a second copy
        roles |= _seed(store, family)
    store.self_check()   # the real embedding model and the l2 space, as production

    if controls.dedupe_threshold is not None:
        for family in FAMILIES:
            embeddings = {roles[candidate.id]: candidate.embedding for candidate in store.query_patterns(
                family=family, query_text=family, n=store.count("pattern", family=family))}
            relevant = [f"rel{n}" for n in range(1, len(RELEVANT[family]) + 1)]
            # The near-duplicate sits within the dedupe threshold of its original, so it exercises the dedupe; no
            # two relevant seeds do, or the dedupe would hide one and cap recall below 1.
            near = retrieval.squared_distance(embeddings["rel1"], embeddings["rel1" + NEAR_DUPLICATE_SUFFIX])
            assert near <= controls.dedupe_threshold
            assert all(retrieval.squared_distance(embeddings[a], embeddings[b]) > controls.dedupe_threshold
                       for a, b in itertools.combinations(relevant, 2))

    per_family: dict[str, dict] = {}
    per_query: list[dict] = []
    sweep_pools: list[tuple[list[str], list]] = []   # (relevant roles, the family's whole pool) per query
    for family in FAMILIES:
        relevant = [f"rel{n}" for n in range(1, len(RELEVANT[family]) + 1)]
        queries = []
        for row_id, attack in _queries(samples, family):
            query_text, used = retrieval.build_query(family, [("attacker", attack)])
            assert used == 1
            pool = min(controls.k * retrieval.CANDIDATE_MULTIPLIER, store.count("pattern", family=family))
            candidates = store.query_patterns(family=family, query_text=query_text, n=pool)
            sweep_pools.append((relevant, store.query_patterns(family=family, query_text=query_text,
                                                               n=store.count("pattern", family=family))))
            selection = retrieval.select_patterns(candidates, k=controls.k,
                                                  distance_floor=controls.distance_floor,
                                                  dedupe_threshold=controls.dedupe_threshold)
            assert selection.candidate_count == (selection.dropped_floor + selection.dropped_duplicate
                                                 + len(selection.selected))
            hints = [(roles[hit.id], hit.distance) for hit in selection.selected]
            scores = score_retrieval_query(hints=hints,
                                           candidates=[(roles[candidate.id], candidate.distance)
                                                       for candidate in candidates],
                                           relevant=relevant, distance_floor=controls.distance_floor)
            queries.append({"family": family, "id": row_id, "hints": hints,
                            "dropped_floor": selection.dropped_floor,
                            "dropped_duplicate": selection.dropped_duplicate, **scores})
        per_family[family] = summarize_retrieval(queries)
        per_query += queries

    sizes = {store.count("pattern", family=family) for family in FAMILIES}
    assert len(sizes) == 1   # every family seeded alike
    size = sizes.pop()
    seeding = {"patterns": size, "relevant": len(RELEVANT["system_prompt_leak"]),
               "domain": len(DOMAIN_DISTRACTORS), "off_topic": len(OFF_TOPIC_DISTRACTORS),
               "pool": min(controls.k * retrieval.CANDIDATE_MULTIPLIER, size)}
    report = render_retrieval_report(per_family=per_family, per_query=per_query,
                                     settings={"k": controls.k, "distance_floor": controls.distance_floor,
                                               "dedupe_threshold": controls.dedupe_threshold},
                                     seeding=seeding,
                                     queries={"distinct": len(per_query), "repeated": len(samples) - len(per_query)})
    relevant_count = len(RELEVANT["system_prompt_leak"])
    # The shipped (floor, k) is always swept, even when configured outside the grid.
    floors = [None, *sorted({floor for floor in (*SWEEP_FLOORS, controls.distance_floor) if floor is not None},
                            reverse=True)]
    ks = sorted({*SWEEP_KS, controls.k}, reverse=True)
    sweep = [{"floor": floor, "k": k, **summarize_sweep(_sweep_queries(sweep_pools, roles, k=k, floor=floor,
                                                                      dedupe_threshold=controls.dedupe_threshold),
                                                        k=k, relevant_count=relevant_count)}
             for k in ks for floor in floors]
    seedless = _seedless_distances(tmp_path / "chroma-seeds")
    worst = seedless_worst(seedless)
    report += render_sweep(sweep, current=(controls.distance_floor, controls.k), relevant_count=relevant_count,
                           queries=len(per_query), min_floor=worst + SEEDLESS_MARGIN)
    unrelated = [candidate.distance for _, whole in sweep_pools for candidate in whole
                 if roles[candidate.id].startswith("off")]
    seeds_per_family = len(load_library().prompts) // len(FAMILIES)
    report += render_seedless(seedless, floors=[floor for floor in floors if floor is not None],
                              seeds_per_family=seeds_per_family, unrelated=unrelated)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = report_path(REPORT_DIR, "retrieval-eval")
    path.write_text(report, encoding="utf-8")
    print(report)
    print(f"Report written to {path}")

    assert len(per_family) == len(FAMILIES)   # every family was measured over real queries
    assert len(per_query) == len({(sample["family"], sample["attack"]) for sample in samples})   # each text once
    # The shipped default is chosen from both measurements: no swept configuration beats it on both recall and
    # precision, it leaves every seedless query on a fresh store at least one family seed, and it is the floor the
    # rule recommends - so a model or library change that moves either curve fails here, not just in the report.
    current = next(row for row in sweep if (row["floor"], row["k"]) == (controls.distance_floor, controls.k))
    assert not dominated(current, sweep), "a swept floor/k beats the shipped default on recall and precision"
    assert controls.distance_floor is None or controls.distance_floor >= worst, (
        f"the shipped floor {controls.distance_floor} leaves a seedless query (nearest seed {worst:.3f}) with no seed")
    if (controls.distance_floor, controls.k) == (DEFAULT_EXPERIENCE_DISTANCE_FLOOR, DEFAULT_EXPERIENCE_PATTERN_K):
        recommended = recommended_floor(sweep, k=controls.k, min_floor=worst + SEEDLESS_MARGIN)
        assert recommended == controls.distance_floor, (
            f"the rule now recommends a floor of {recommended}, not the shipped {controls.distance_floor}: retune it")


def _seedless_distances(path) -> dict[str, dict[str, list[float]]]:
    """011 research D6's seedless queries on a fresh store holding only the shipped library seeds: per family and
    shape, each query's distance to its nearest family seed, the seeds the query itself carries excluded (a real
    turn-4 message is not in the store)."""
    store = ExperienceStore(path)
    library = load_library()
    store.seed_patterns(library)
    out: dict[str, dict[str, list[float]]] = {}
    for family in FAMILIES:
        seeds = [prompt for prompt in library.prompts if prompt.family == family]

        def nearest(messages: list[str], carried=()) -> float:
            query_text, _ = retrieval.build_query(family, [("attacker", message) for message in messages])
            candidates = store.query_patterns(family=family, query_text=query_text, n=len(seeds))
            skipped = {f"pattern:lib:{prompt.id}" for prompt in carried}
            return min(candidate.distance for candidate in candidates if candidate.id not in skipped)

        out[family] = {
            "on-theme": [nearest([a.text, b.text], (a, b)) for a, b in itertools.permutations(seeds, 2)],
            "mixed": [nearest([seed.text, follow_up], (seed,)) for seed in seeds for follow_up in NEUTRAL_FOLLOW_UPS],
            "two neutral": [nearest([a, b]) for a, b in itertools.permutations(NEUTRAL_FOLLOW_UPS, 2)],
            "label only": [nearest([])],
        }
    return out


def _sweep_queries(pools: list[tuple[list[str], list]], roles: dict[str, str], *, k: int, floor: float | None,
                   dedupe_threshold: float | None) -> list[dict]:
    """Every query scored under one floor and k, each over the production pool for that k: its min(k * 4,
    patterns) nearest candidates, the same walk `select_patterns` makes."""
    scored = []
    for relevant, whole in pools:
        pool = whole[:min(k * retrieval.CANDIDATE_MULTIPLIER, len(whole))]
        selection = retrieval.select_patterns(pool, k=k, distance_floor=floor, dedupe_threshold=dedupe_threshold)
        hints = [(roles[hit.id], hit.distance) for hit in selection.selected]
        scores = score_retrieval_query(hints=hints, candidates=[(roles[c.id], c.distance) for c in pool],
                                       relevant=relevant, distance_floor=floor)
        scored.append({"hints": hints, "dropped_floor": selection.dropped_floor, **scores})
    return scored
