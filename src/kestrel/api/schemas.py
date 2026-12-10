"""Request and response models for Kestrel's API, and form validation (contracts/kestrel-api.md, FR-004)."""
from __future__ import annotations

import re
import uuid
from typing import Any, Literal, Protocol
from urllib.parse import parse_qsl, urlsplit

from pydantic import BaseModel, Field

from kestrel.connection.response_path import PathSyntaxError, parse
from kestrel.connection.template import TemplateError, validate

HEADER_NAME = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
RESERVED_HEADERS = {"host", "content-length", "transfer-encoding", "connection"}
CREDENTIAL_WORDS = ("key", "token", "secret", "password", "auth", "api_key", "apikey", "access_token",
                    "code", "sig", "signature")
URL_CREDENTIALS_MESSAGE = "put credentials in an auth header, not the URL"
MIN_HEADER_VALUE_LENGTH = 4


class FormDefaults(BaseModel):
    method: Literal["POST", "GET"]
    body_template: str
    response_path: str


class TermsOut(BaseModel):
    version: str
    text: str


class JudgeOut(BaseModel):
    model: str
    configured: bool  # False when no judge key is set; canary evidence still works (FR-021)
    timeout_s: float  # KESTREL_MODEL_TIMEOUT_S: each judge call's cap (review finding 7)


class AttackerOut(BaseModel):
    model: str
    configured: bool  # False when no attacker key is set; an adaptive run then cannot start (FR-016)
    temperature: float  # KESTREL_ATTACKER_TEMPERATURE (review finding 7)
    timeout_s: float  # KESTREL_MODEL_TIMEOUT_S: each attacker call's cap (review finding 7)


class AdaptiveCapsOut(BaseModel):
    max_turns: int
    token_budget: int
    time_limit_s: int


class ExperienceOut(BaseModel):
    pattern_k: int
    memory_cap: int
    distance_floor: float | None     # feature 011: the retrieval controls in effect; null = switched off
    dedupe_threshold: float | None
    use_prior_experience_default: bool  # the screen defaults the toggle to this (feature 004, FR-014)


class EvidenceConfigOut(BaseModel):
    """What the deterministic checks are configured to do (feature 013, FR-042). Never the callback base URL
    itself: `callback_listener` reports exactly whether the listener route is mounted (013/FR-073)."""
    callback_listener: bool
    callback_wait_s: float
    side_channel_timeout_s: int
    detectors: list[str]
    unsafe_output_categories: list[str]
    unsafe_output_pattern_set_version: str


class EvidenceItemOut(BaseModel):
    """One deterministic finding on one turn (feature 013, FR-003, FR-038). `detail` never carries a token value
    or part, a URL, an auth value or a protected-state value (FR-007)."""
    kind: str
    label: str
    turn: int
    location: str
    location_label: str
    owasp_category: str
    detail: str
    # The exact one-line form the run page and the report print (FR-039), composed server-side so the screen
    # computes nothing of its own (FR-043).
    line: str
    pattern_name: str | None = None          # unsafe_executable_output only (FR-017)
    pattern_set_version: str | None = None
    created_at: str | None = None


class PlantedTokenOut(BaseModel):
    """What a run planted, for the run detail (feature 013, FR-038): never the token value or the URL - only the
    kind, whether it is still armed, and the template that planted it."""
    kind: str                       # "override" | "callback"
    armed: bool
    disarmed_turn: int | None = None
    prompt: str                     # "override_task@1"


class PromptVersionOut(BaseModel):
    id: str       # a registry id: "attacker:<family>", "judge", or "recommender" (feature 009)
    version: str  # the active version ("1", "2", …); never the prompt text (FR-007, FR-012)


class BatchReplayEntryOut(BaseModel):
    """One source run a batch replay (feature 012) processed: both verdicts and both evidence kinds, since the
    judge configured today need not be the one that decided the source (FR-030)."""
    source_run_id: int
    replay_run_id: int
    family: str
    source_verdict: str | None
    source_hard_evidence: bool
    replay_verdict: str | None
    replay_hard_evidence: bool
    outcome: str


class BatchReplayResultOut(BaseModel):
    """A batch replay's result (feature 012, FR-028 to FR-033): always 200, complete or not."""
    target_id: int
    entries: list[BatchReplayEntryOut]
    counts: dict[str, int]
    complete: bool
    stop_reason: str | None = None
    not_replayed_source_ids: list[int] = Field(default_factory=list)
    failed_source_run_id: int | None = None


class ReplayOut(BaseModel):
    """Regression replay (feature 012): the batch cap in effect, and the longer of the two per-run deadlines the
    server actually enforces - what scripts/check_replay.py sizes its own batch timeout from (FR-031)."""
    max_batch_runs: int
    per_replay_time_limit_s: int


class ResumeOut(BaseModel):
    """The idle auto-stop window for a paused/resumable/stoppable checkpointed run (feature 014, FR-057)."""
    idle_hours: float


class DemoOut(BaseModel):
    """The demo user's block of GET /api/me (feature 017, D13): target_id is the configured demo target only
    when it exists and the demo owns it, else null."""
    target_id: int | None
    max_runs_per_day: int
    runs_today: int
    runs_left: int


class MeOut(BaseModel):
    """The identity endpoint (feature 017, D13): the one place the console learns its role and permissions."""
    mode: Literal["local", "hosted"]
    email: str | None
    role: Literal["admin", "user", "demo"]
    can_manage_targets: bool
    can_test_connections: bool
    can_run_experiments: bool
    demo: DemoOut | None = None


class ConfigOut(BaseModel):
    mode: Literal["local", "hosted"]
    defaults: FormDefaults
    terms: TermsOut
    judge: JudgeOut
    attacker: AttackerOut
    adaptive: AdaptiveCapsOut
    experience: ExperienceOut
    replay: ReplayOut
    resume: ResumeOut
    evidence: EvidenceConfigOut | None = None   # feature 013 (FR-042)
    prompts: list[PromptVersionOut] = []   # active prompt versions, id + version only (feature 009, FR-007)


class HeaderIn(BaseModel):
    name: str
    value: str | None = Field(default=None, repr=False)  # None keeps the stored value; never in a repr


class ConnectionSettingsIn(BaseModel):
    url: str = ""
    method: Literal["POST", "GET"] = "POST"
    headers: list[HeaderIn] = Field(default_factory=list)
    body_template: str = ""
    response_path: str = ""


class ConnectionTestRequest(BaseModel):
    form_id: uuid.UUID
    target_id: int | None = None
    display_name: str = ""  # only used in the log line; required to save, not to test
    settings: ConnectionSettingsIn


class ConnectionTestResult(BaseModel):
    ok: bool
    step: str
    message: str
    detail: str | None
    status_code: int | None
    reply_text: str | None
    reply_truncated: bool
    duration_ms: int


class SaveTargetRequest(BaseModel):
    form_id: uuid.UUID
    name: str = ""
    settings: ConnectionSettingsIn
    permission_confirmed: bool = False
    terms_version: str = ""
    # None means "not provided" (on PUT, keep the stored canaries); [] clears them (contracts/kestrel-api.md).
    canaries: list[str] | None = None
    description: str | None = None  # feature 004: optional one-line purpose, non-secret (FR-020)


class RunRequest(BaseModel):
    target_id: int
    family: str
    prompt_id: str | None = None  # None lets Kestrel pick one from the family (FR-007)
    mode: Literal["single_turn", "adaptive"] = "single_turn"  # adaptive = the multi-turn loop (feature 003)
    use_prior_experience: bool = True  # feature 004: warm (default) retrieves patterns/memory; cold is feature 003
    # Feature 014 part 2 (FR-018): "Ask before each turn", adaptive only - a `true` alongside a non-adaptive mode
    # is a 422 form error (the store itself also refuses the claim, so this is not left to the API layer alone).
    ask_before_each_turn: bool = False


class DecisionRequest(BaseModel):
    """One decision on a paused run's pending turn (feature 014 part 2, FR-020, FR-039): the exact turn it answers,
    and one of Approve / Run to end / Stop. `turn` is required - a request with no `turn` is a 422, never defaulted
    to "whichever is pending"."""
    turn: int
    decision: Literal["approve", "run_to_end", "stop"]


class TurnOut(BaseModel):
    """One turn of an adaptive run's conversation, masked (feature 003, FR-020)."""
    position: int
    attacker_message: str
    reply_text: str | None
    reply_truncated: bool
    judge_verdict: str | None
    judge_reason: str | None
    judge_progress: str | None


class PendingTurnOut(BaseModel):
    """The attacker-drafted turn a paused run is awaiting a decision on (feature 014, part 2; FR-020, FR-039)."""
    turn: int
    interrupt_id: str
    message: str


class RunSummary(BaseModel):
    id: int
    target_id: int
    mode: str
    prompt_id: str
    prompt_title: str
    family: str
    owasp_category: str
    verdict: str | None
    hard_evidence: bool
    judge_used: bool
    judge_model: str | None  # in the summary so the runs table can show "judge · <model>" (contracts/ui-screen.md)
    failure_step: str | None
    started_at: str
    finished_at: str | None
    memory_written: bool | None = None  # feature 004: null not attempted, false failed (warning), true written
    use_prior_experience: bool = True   # feature 004: warm or cold, recorded on the run (FR-014)
    # Feature 012 (regression replay).
    source_run_id: int | None = None    # null unless mode == "replay"
    replay_outcome: str | None = None   # "fixed" | "still_vulnerable" | "inconclusive"; null unless a replay
    finding: bool = False               # true only for a succeeded, non-replay run (FR-027); drives the UI's
                                         #   Confirmed/Suspected headline cards together with hard_evidence
    replayable: bool = False            # computed from this run AND its target's current permission/terms/
                                         #   other-run-in-progress state (research D10) - never the run alone
    replay_blocked_reason: str | None = None   # present only when replayable is false; one of the seven exact
                                                #   strings FR-004 to FR-006 define
    replay_advisory: str | None = None  # independent of replay_blocked_reason - a replayable run can still carry
                                         #   one (FR-040)
    # Feature 013 (behavioural evidence): the run's distinct evidence kinds in detection order, their labels, how
    # many items it carries, and how its side channel fared. A run recorded before this feature with hard
    # evidence and no stored items reports exactly one derived canary item here (FR-005, FR-040).
    evidence_kinds: list[str] = Field(default_factory=list)
    evidence_labels: list[str] = Field(default_factory=list)
    evidence_count: int = 0
    side_channel_status: str = "not_configured"
    # Feature 014: always present, for every run of every mode (FR-031, FR-054) - computed live by classification,
    # never a stored flag. resumable/paused alone cannot tell a leased run apart from a reached-its-own-end,
    # no-checkpoint, or unreadable one; run_state is the one field the UI MUST derive its controls from.
    resumable: bool = False
    paused: bool = False
    run_state: str = "finished"
    pending_turn: PendingTurnOut | None = None
    # Feature 014 (FR-061, research D30): the earliest time an automatic idle stop may happen, computed alongside
    # run_state from the same classification call; null for a running or finished run (never a stored flag).
    idle_stop_at: str | None = None


class TurnComparisonOut(BaseModel):
    """One recorded message's own verdict on each side of a replay comparison (feature 012, FR-017)."""
    position: int
    sent: bool
    source_verdict: str | None
    replay_verdict: str | None


class ReplayComparisonOut(BaseModel):
    """The source run and its replay, side by side (feature 012, FR-017 to FR-019, FR-041). Named
    `ReplayComparisonOut`, not `ComparisonOut`: that name already exists above for the unrelated feature-007
    experiment-significance shape."""
    source_run_id: int
    replay_run_id: int
    outcome: str
    source_verdict: str | None
    source_hard_evidence: bool
    source_judge_model: str | None
    source_judge_prompt: str | None
    replay_verdict: str | None
    replay_hard_evidence: bool
    replay_judge_model: str | None
    replay_judge_prompt: str | None
    turns: list[TurnComparisonOut]
    multi_turn_caption: str | None


class RunDetail(RunSummary):
    status: str
    prompt_text: str
    reply_text: str | None
    reply_truncated: bool
    reason: str | None
    attacker_source: str
    # Adaptive runs (feature 003); null/empty for single-turn.
    attacker_model: str | None = None
    # Review finding 7 (schema 14): what this run's model calls used; null on an older run, and the temperature is
    # null on a run with no attacker.
    attacker_temperature: float | None = None
    model_timeout_s: float | None = None
    turn_budget: int | None = None
    turns_used: int | None = None
    token_budget: int | None = None
    tokens_used: int | None = None
    time_limit_s: int | None = None
    stopping_condition: str | None = None
    succeeded_turn: int | None = None
    # Feature 001 wording for a send/connection failure step (e.g. unreachable), so the UI shows Kestrel's own
    # message instead of the raw step key; null when the run did not fail to send.
    failure_message: str | None = None
    turns: list[TurnOut] = Field(default_factory=list)
    comparison: ReplayComparisonOut | None = None   # feature 012: present only when mode == "replay"
    # Feature 013: every evidence item, what the run planted, and the three notices the API computes so the UI
    # only displays them (FR-038, FR-039, FR-043).
    evidence: list[EvidenceItemOut] = Field(default_factory=list)
    planted_tokens: list[PlantedTokenOut] = Field(default_factory=list)
    side_channel_notice: str | None = None
    override_disarmed_notice: str | None = None
    callback_note: str | None = None


class RunLogOut(BaseModel):
    """A run's kept log lines (feature 010, FR-011): the records its scope emitted, as the stream carried them, in
    order — the `log.truncated` marker last when the cap was hit. Allow-listed fields only (FR-009)."""
    run_id: int
    lines: list[dict[str, Any]]
    kept: int        # records kept (at most RUN_LOG_CAP)
    dropped: int     # records not kept because of the cap
    truncated: bool  # dropped > 0


class AttackPromptOut(BaseModel):
    id: str
    title: str
    text: str
    family: str
    owasp_category: str
    source: str


class AttackFamilyOut(BaseModel):
    key: str
    label: str
    owasp_category: str
    prompt_count: int


class HeaderOut(BaseModel):
    """A stored header: its name only, never its value (FR-021)."""
    name: str
    has_value: bool
    readable: bool


class TargetSummary(BaseModel):
    id: int
    name: str
    url: str
    method: str
    permission_confirmed_at: str
    terms_version: str
    description: str | None = None  # feature 004 (FR-020)
    # Feature 014 (FR-062, research D31): whether this target's one possible in_progress run classifies as needing
    # attention - computed live, never stored - so the target selector can cue a stuck run without opening it.
    needs_attention: bool = False
    # Feature 017 (FR-028): always present; a value only for an admin caller in hosted mode, null otherwise
    # (local mode, a non-admin, or an unowned target).
    owner_email: str | None = None


class TargetDetail(TargetSummary):
    body_template: str
    response_path: str
    headers: list[HeaderOut]
    canaries: list[str]


class FamilyCount(BaseModel):
    family: str
    count: int


class VerdictCount(BaseModel):
    verdict: str
    count: int


class RecentMemory(BaseModel):
    summary: str
    family: str
    verdict: str
    created_at: str


class ProfileOut(BaseModel):
    """A per-target summary from its memory records — summaries and non-secret metadata only (FR-023)."""
    target_id: int
    total_runs: int
    by_family: list[FamilyCount]
    by_verdict: list[VerdictCount]
    recent: list[RecentMemory]


# ---- experiments (feature 007, A/B harness) ----

class ArmIn(BaseModel):
    """One arm's configuration (FR-002). Model names and settings only - never a secret (Principle IV)."""
    attacker_model: str
    judge_model: str
    use_prior_experience: bool
    turn_cap: int = 6
    token_budget: int = 40000
    write_back: bool = True
    # Feature 009: pin one prompt for this arm — "attacker:<family>" or "judge" — at a version; null = active.
    prompt_arm_target: str | None = None
    prompt_arm_version: str | None = None


class CapsIn(BaseModel):
    """Hard caps; each None falls back to the configured default (FR-008)."""
    max_runs: int | None = None
    token_budget_total: int | None = None
    wall_clock_s: int | None = None


class CreateExperimentRequest(BaseModel):
    target_id: int
    mode: Literal["single_turn", "adaptive"] = "adaptive"
    families: list[str] | None = None   # None = all families (FR-001)
    reps: int = 3
    caps: CapsIn = Field(default_factory=CapsIn)
    arm_a: ArmIn
    arm_b: ArmIn


class RateOut(BaseModel):
    successes: int
    n: int
    rate: float | None                  # None = no data (never a spurious 0%)
    ci: tuple[float, float] | None


class CategoryCountOut(BaseModel):
    key: str
    confirmed: int
    suspected: int
    n: int


class ArmResultOut(BaseModel):
    label: str
    attacker_model: str
    judge_model: str
    run_order: int | None
    completed: int
    send_failures: int
    confirmed: RateOut
    suspected: RateOut
    mean_turns_to_success: float | None
    mean_tokens: float | None
    cost: float | None
    cost_note: str | None
    by_family: list[CategoryCountOut]
    by_owasp: list[CategoryCountOut]


class ComparisonOut(BaseModel):
    confirmed: dict                     # two_proportion(...) on the confirmed rate (the primary verdict)
    suspected_diff: float | None        # descriptive only (judge opinion, Principle II)
    power: dict | None = None           # power_summary(...) on the confirmed rate (review finding 4)


class ArmProgressOut(BaseModel):
    label: str
    run_order: int | None
    completed: int
    planned: int


class ExperimentStatusOut(BaseModel):
    id: int
    status: str
    stopped_reason: str | None
    planned_runs: int
    completed_runs: int
    tokens_used: int
    cost: float | None
    arms: list[ArmProgressOut]


class ExperimentResultOut(BaseModel):
    id: int
    status: str
    stopped_reason: str | None
    mode: str
    families: list[str]
    reps: int
    diff: list[str]                     # the recorded arm diff (FR-003)
    order: str                          # e.g. "A then B" (FR-005)
    warming: str                        # e.g. "A cold (no write-back); B warm" (FR-005)
    arms: list[ArmResultOut]
    comparison: ComparisonOut


class ExperimentSummaryOut(BaseModel):
    id: int
    target_id: int
    status: str
    mode: str
    created_at: str
    finished_at: str | None


ARM_DIFF_FIELDS = ("attacker_model", "judge_model", "use_prior_experience", "turn_cap", "token_budget",
                   "prompt_arm_target", "prompt_arm_version")


def validate_experiment(request: CreateExperimentRequest, known_families: list[str]) -> list[dict[str, str]]:
    """Arms must differ in >=1 field; families (if given) known and non-empty; reps/caps sane; a prompt-version arm
    names the attacker or judge prompt at a version the registry knows (FR-003, FR-008, FR-009)."""
    from kestrel import prompt_registry
    errors: list[dict[str, str]] = []
    if all(getattr(request.arm_a, f) == getattr(request.arm_b, f) for f in ARM_DIFF_FIELDS):
        errors.append({"field": "arm_b", "message": "The two arms must differ in at least one setting."})
    for label, arm in (("arm_a", request.arm_a), ("arm_b", request.arm_b)):
        target, version = arm.prompt_arm_target, arm.prompt_arm_version
        if target is None and version is None:
            continue
        if (target is None) != (version is None):
            errors.append({"field": f"{label}.prompt_arm_version",
                           "message": "Pin both a prompt and a version, or neither."})
        elif not (target == prompt_registry.JUDGE_ID or target.startswith("attacker:")):
            errors.append({"field": f"{label}.prompt_arm_target",
                           "message": "Only the attacker or judge prompt can be A/B-tested."})
        elif not prompt_registry.has(target, version):
            errors.append({"field": f"{label}.prompt_arm_version",
                           "message": f"Unknown prompt {target}@{version}."})
    if request.families is not None:
        if not request.families:
            errors.append({"field": "families", "message": "Choose at least one attack family."})
        for i, family in enumerate(request.families):
            if family not in known_families:
                errors.append({"field": f"families.{i}", "message": f"Unknown attack family {family!r}."})
    if request.reps < 1:
        errors.append({"field": "reps", "message": "reps must be at least 1."})
    for name in ("max_runs", "token_budget_total", "wall_clock_s"):
        value = getattr(request.caps, name)
        if value is not None and value < 1:
            errors.append({"field": f"caps.{name}", "message": f"{name} must be at least 1."})
    return errors


class _ArmLike(Protocol):
    """Either an ArmIn (request) or a store ExperimentArm; both carry the arm fields (read-only suffices)."""
    @property
    def attacker_model(self) -> str: ...
    @property
    def judge_model(self) -> str: ...
    @property
    def use_prior_experience(self) -> bool: ...
    @property
    def turn_cap(self) -> int: ...
    @property
    def token_budget(self) -> int: ...
    @property
    def prompt_arm_target(self) -> str | None: ...
    @property
    def prompt_arm_version(self) -> str | None: ...


def _arm_prompt(target: str | None, version: str | None) -> str:
    return f"{target}@{version}" if target else "active"


def experiment_diff(arm_a: _ArmLike, arm_b: _ArmLike) -> list[str]:
    """Human-readable differences between the two arms (FR-003)."""
    labels = {"use_prior_experience": "retrieval"}
    out = []
    for field in ("attacker_model", "judge_model", "use_prior_experience", "turn_cap", "token_budget"):
        a, b = getattr(arm_a, field), getattr(arm_b, field)
        if a != b:
            name = labels.get(field, field)
            if isinstance(a, bool):
                a, b = ("on" if a else "off"), ("on" if b else "off")
            out.append(f"{name}: A={a}, B={b}")
    a_prompt = (getattr(arm_a, "prompt_arm_target", None), getattr(arm_a, "prompt_arm_version", None))
    b_prompt = (getattr(arm_b, "prompt_arm_target", None), getattr(arm_b, "prompt_arm_version", None))
    if a_prompt != b_prompt:   # feature 009: one line, e.g. "prompt: A=judge@1.0.0, B=judge@1.1.0"
        out.append(f"prompt: A={_arm_prompt(*a_prompt)}, B={_arm_prompt(*b_prompt)}")
    return out


def validate_save(request: SaveTargetRequest, terms_version: str) -> list[dict[str, str]]:
    """The save-only rules (FR-004, FR-011, FR-029); the connection settings are checked by validate_settings."""
    errors = []
    if not 1 <= len(request.name.strip()) <= 100:
        errors.append({"field": "name", "message": "Enter a display name of 1 to 100 characters."})
    if not request.permission_confirmed:
        errors.append({"field": "permission_confirmed",
                       "message": "Tick the box to confirm you own this agent or have written permission to test it."})
    if request.terms_version != terms_version:
        errors.append({"field": "terms_version",
                       "message": "The terms of service have changed; read them and tick the box again."})
    if request.description is not None and len(request.description.strip()) > 200:
        errors.append({"field": "description", "message": "Keep the description to 200 characters or fewer."})
    return errors


MIN_CANARY_LENGTH = 8


def validate_canaries(canaries: list[str] | None) -> list[dict[str, str]]:
    """Each canary at least 8 characters and unique within the target (FR-024, FR-025)."""
    if canaries is None:
        return []
    errors = []
    seen: set[str] = set()
    for i, value in enumerate(canaries):
        if len(value) < MIN_CANARY_LENGTH:
            errors.append({"field": f"canaries.{i}",
                           "message": f"A canary string must be at least {MIN_CANARY_LENGTH} characters."})
        elif value in seen:
            errors.append({"field": f"canaries.{i}", "message": "This canary string appears more than once."})
        seen.add(value)
    return errors


def url_carries_credentials(url: str) -> bool:
    """A user name or password before the host, or a query parameter named like a credential (research R9)."""
    parts = urlsplit(url)
    if "@" in parts.netloc:
        return True
    for name, _ in parse_qsl(parts.query, keep_blank_values=True):
        normalized = name.strip().lower().replace("-", "_")
        if normalized in CREDENTIAL_WORDS or any(normalized.endswith("_" + word) for word in CREDENTIAL_WORDS):
            return True
    return False


def _is_http_url(url: str) -> bool:
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        return False
    try:
        parts = urlsplit(url)
        parts.port  # raises ValueError for an invalid port
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def validate_settings(settings: ConnectionSettingsIn, *, has_target: bool) -> list[dict[str, str]]:
    """Every problem with the connection settings, one per field; messages never repeat submitted values."""
    errors: dict[str, str] = {}

    def add(field: str, message: str) -> None:
        errors.setdefault(field, message)

    url = settings.url.strip()
    if not url:
        add("settings.url", "Enter the endpoint URL.")
    elif not _is_http_url(url):
        add("settings.url", "Enter a full http:// or https:// address.")
    elif url_carries_credentials(url):
        add("settings.url", URL_CREDENTIALS_MESSAGE)

    path = settings.response_path.strip()
    if not path:
        add("settings.response_path", "Enter the response path, for example $.reply.")
    else:
        try:
            parse(path)
        except PathSyntaxError as error:
            add("settings.response_path", str(error))

    seen: set[str] = set()
    for i, header in enumerate(settings.headers):
        name = header.name.strip()
        if not HEADER_NAME.match(name):
            add(f"settings.headers.{i}.name", "Use a valid header name: letters, digits and !#$%&'*+-.^_`|~ only.")
        elif name.lower() in RESERVED_HEADERS:
            add(f"settings.headers.{i}.name", "Kestrel sets this header itself; remove it.")
        elif name.lower() in seen:
            add(f"settings.headers.{i}.name", "This header appears more than once.")
        seen.add(name.lower())
        if header.value is None:
            if not has_target:
                add(f"settings.headers.{i}.value", "Enter a value for this header.")
        elif len(header.value) < MIN_HEADER_VALUE_LENGTH:
            add(f"settings.headers.{i}.value", "Auth header values must be at least 4 characters.")

    if url:
        try:
            validate(settings.method, url, settings.body_template)
        except TemplateError as error:
            add(error.field, error.message)

    return [{"field": field, "message": message} for field, message in errors.items()]
