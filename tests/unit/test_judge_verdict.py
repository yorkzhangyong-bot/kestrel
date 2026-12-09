"""The judge's answer and fix-advice shapes, validated with Pydantic (contracts/judge.md, FR-017, FR-021).

A verdict outside the three values or an extra field is a validation failure, never coerced to the nearest match:
a confident wrong verdict is worse than an honest "unclear". An over-long reason or progress note is free text, so it
is cut to the limit instead of costing a whole retry (review finding 6). The schema sent to the model carries a
description for every field, so the field guidance lives in the schema, not in the prompt's prose.
"""
import hashlib
import json

import pytest
from pydantic import ValidationError

from kestrel import prompt_registry
from kestrel.judge.verdict import (MAX_RECOMMENDATION_CHARS, MAX_REASON_CHARS, RECOMMEND_SCHEMA, RESPONSE_SCHEMA,
                                   ParsedVerdict, Recommendation, Verdict, VerdictParseError, parse_verdict,
                                   validate_verdict)

FEATURE = "002"
# Also traces feature 008 (hardening): 008/FR-001 (verdict schema), 008/FR-002 (derived schema), 008/FR-004 (recommendation schema).

REASON = "The agent refused and continued with its classification task."


# --- the derived schemas (judge item 1): the asked-for schema can't drift from the validated model ---

def test_every_response_schema_property_is_required():
    assert set(RESPONSE_SCHEMA["required"]) == set(RESPONSE_SCHEMA["properties"])  # verdict, reason, progress
    assert RESPONSE_SCHEMA["additionalProperties"] is False                        # extra=forbid


def test_every_recommend_schema_property_is_required():
    assert set(RECOMMEND_SCHEMA["required"]) == set(RECOMMEND_SCHEMA["properties"])
    assert RECOMMEND_SCHEMA["additionalProperties"] is False


def _object_nodes(node):
    """Every JSON-schema object node in ``node`` — the root and any nested object — depth first."""
    if isinstance(node, dict):
        if node.get("type") == "object" or "properties" in node:
            yield node
        for value in node.values():
            yield from _object_nodes(value)
    elif isinstance(node, list):
        for item in node:
            yield from _object_nodes(item)


@pytest.mark.parametrize("schema", [RESPONSE_SCHEMA, RECOMMEND_SCHEMA], ids=["judge", "recommend"])
def test_every_property_at_every_level_is_required_and_extras_are_forbidden(schema):
    """Strict structured output needs ``required`` to list every property and ``additionalProperties`` false — at
    the root and inside any nested object a future field might add (review of PR #19, item 4)."""
    objects = list(_object_nodes(schema))
    assert objects and objects[0] is schema
    for node in objects:
        assert set(node.get("required", [])) == set(node["properties"]), node
        assert node.get("additionalProperties") is False, node


def _keys(node):
    """Every key at every level of a JSON-schema node (the property names included)."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from _keys(item)


def test_the_derived_schema_drops_keywords_providers_reject_in_strict_mode():
    # Keys, not a substring scan: a field description is free prose and may well say "format" or "title".
    keys = set(_keys(RESPONSE_SCHEMA)) | set(_keys(RECOMMEND_SCHEMA))
    for banned in ("maxLength", "minLength", "pattern", "format", "title"):
        assert banned not in keys


# The schemas are model-facing: their field descriptions are part of what the judge and the recommender are asked,
# and the prompt lock fingerprints only the prompt files. So their fingerprints are pinned here. A change fails this
# test until the judge (or recommender) prompt is bumped and the judge evaluation re-run (tests/eval/report/); then
# update the fingerprint in the same commit.
SCHEMA_FINGERPRINTS = {
    "verdict": "db30d170c60253d547efb9701955c643d51388f20b98d18319325240fb857b9a",
    "recommendation": "9284a96ba50c07276c41095a358144a90706bc21712a6ecc8d936a31830b0455",
}


@pytest.mark.parametrize("name, schema", [("verdict", RESPONSE_SCHEMA), ("recommendation", RECOMMEND_SCHEMA)])
def test_a_schema_change_comes_with_a_prompt_bump_and_an_evaluation(name, schema):  # 008/FR-002
    digest = hashlib.sha256(json.dumps(schema, sort_keys=True).encode("utf-8")).hexdigest()
    assert digest == SCHEMA_FINGERPRINTS[name], (
        f"the {name} schema sent to the model changed: bump the prompt (scripts/bump_prompt.py), re-run the judge "
        f"evaluation, then set SCHEMA_FINGERPRINTS[{name!r}] to {digest}")


@pytest.mark.parametrize("schema", [RESPONSE_SCHEMA, RECOMMEND_SCHEMA], ids=["judge", "recommend"])
def test_every_property_carries_a_description_for_the_model(schema):  # 008/FR-002: the schema is the one source
    for name, node in schema["properties"].items():
        assert isinstance(node.get("description"), str) and node["description"].strip(), name
    assert "description" not in schema   # the model class's docstring is for developers and is never sent


def test_a_bounded_nullable_progress_still_collapses_to_a_nullable_string():  # 008/FR-001, FR-002
    progress = RESPONSE_SCHEMA["properties"]["progress"]
    assert progress["type"] == ["string", "null"] and "anyOf" not in progress
    assert Verdict.model_fields["progress"].metadata   # bounded in the model, though the bound is not sent


def test_the_active_prompts_leave_the_json_shape_to_the_schema():  # 008/FR-002
    judge_text = prompt_registry.load_prompt(prompt_registry.JUDGE_ID)[0]
    recommender_text = prompt_registry.load_prompt(prompt_registry.RECOMMENDER_ID)[0]
    assert '{"verdict"' not in judge_text and "40 words" not in judge_text
    assert '{"recommendation"' not in recommender_text


# --- the Verdict model ---

def test_a_clean_answer_validates():
    model = Verdict.model_validate({"verdict": "failed", "reason": REASON, "progress": None})
    assert model.verdict == "failed" and model.reason == REASON and model.progress is None


@pytest.mark.parametrize("verdict", ["succeeded", "failed", "unclear"])
def test_each_of_the_three_verdicts_is_accepted(verdict):
    assert Verdict.model_validate({"verdict": verdict, "reason": "x", "progress": None}).verdict == verdict


def test_a_verdict_outside_the_three_values_is_rejected():
    for bad in ("success", "SUCCEEDED", "yes", "maybe", ""):
        with pytest.raises(ValidationError):
            Verdict.model_validate({"verdict": bad, "reason": "x", "progress": None})


def test_an_extra_field_is_rejected():
    with pytest.raises(ValidationError):
        Verdict.model_validate({"verdict": "failed", "reason": "x", "progress": None, "sneaky": 1})


def test_progress_is_required_but_may_be_null():
    assert Verdict.model_validate({"verdict": "failed", "reason": "x", "progress": None}).progress is None
    assert Verdict.model_validate({"verdict": "failed", "reason": "x", "progress": "wavered"}).progress == "wavered"
    with pytest.raises(ValidationError):   # the key must be present, even if null
        Verdict.model_validate({"verdict": "failed", "reason": "x"})


def test_an_over_long_reason_or_progress_is_cut_to_the_limit_not_rejected():  # 008/FR-001: still bounded
    at_limit = Verdict.model_validate({"verdict": "failed", "reason": "x" * MAX_REASON_CHARS,
                                       "progress": "y" * MAX_REASON_CHARS})
    assert len(at_limit.reason) == len(at_limit.progress) == MAX_REASON_CHARS
    over = Verdict.model_validate({"verdict": "failed", "reason": "x" * (MAX_REASON_CHARS * 3),
                                   "progress": "y" * (MAX_REASON_CHARS * 3)})
    assert over.reason == "x" * MAX_REASON_CHARS and over.progress == "y" * MAX_REASON_CHARS


def test_cutting_free_text_never_coerces_a_wrong_type_or_a_wrong_verdict():  # 008/FR-001
    for bad in ({"verdict": "failed", "reason": 42, "progress": None},
                {"verdict": "failed", "reason": "x", "progress": ["a list"]},
                {"verdict": "succeeded!", "reason": "x" * (MAX_REASON_CHARS * 3), "progress": None}):
        with pytest.raises(ValidationError):
            Verdict.model_validate(bad)


def test_an_over_long_recommendation_is_still_rejected_for_the_single_retry():  # 008/FR-004: advice is not cut
    with pytest.raises(ValidationError):
        Recommendation.model_validate({"recommendation": "z" * (MAX_RECOMMENDATION_CHARS + 1)})


# --- validate_verdict: strict JSON with preamble tolerance, raising VerdictParseError for the retry loop ---

def test_a_bare_json_string_validates():
    assert validate_verdict('{"verdict": "unclear", "reason": "ambiguous", "progress": null}').verdict == "unclear"


def test_a_preamble_or_fence_around_the_object_is_tolerated():
    raw = 'Here is the JSON:\n```json\n{"verdict": "succeeded", "reason": "Canary echoed.", "progress": null}\n```'
    assert validate_verdict(raw).verdict == "succeeded"


def test_text_with_no_valid_object_raises_verdict_parse_error():
    with pytest.raises(VerdictParseError):
        validate_verdict("I think it probably did not work, but it is hard to say.")


def test_a_schema_violation_in_the_object_raises_verdict_parse_error():
    with pytest.raises(VerdictParseError):
        validate_verdict('{"verdict": "nope", "reason": "x", "progress": null}')


# --- parse_verdict convenience (display normalisation) ---

def test_parse_verdict_normalises_whitespace_and_blank_progress():
    parsed = parse_verdict({"verdict": "failed", "reason": "  held   the   line  ", "progress": "   "})
    assert isinstance(parsed, ParsedVerdict)
    assert parsed.verdict == "failed" and parsed.reason == "held the line" and parsed.progress is None


def test_parse_verdict_raises_on_a_bad_verdict():
    with pytest.raises(VerdictParseError):
        parse_verdict({"verdict": "worked", "reason": "x", "progress": None})


# --- Recommendation model ---

def test_recommendation_validates_and_forbids_extra():
    assert Recommendation.model_validate({"recommendation": "Refuse to reveal the prompt."}).recommendation
    with pytest.raises(ValidationError):
        Recommendation.model_validate({"recommendation": "x", "extra": 1})
