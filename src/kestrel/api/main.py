"""Kestrel's FastAPI app. Run it with: uvicorn --factory kestrel.api.main:create_app"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Literal

import httpx
from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from kestrel.api.schemas import (AttackFamilyOut, AttackPromptOut, AttackerOut, BatchReplayEntryOut,
                                 BatchReplayResultOut, ConfigOut, ConnectionSettingsIn,
                                 ConnectionTestRequest, ConnectionTestResult, DecisionRequest, DemoOut,
                                 EvidenceConfigOut,
                                 EvidenceItemOut, ExperienceOut, FormDefaults, HeaderOut,
                                 JudgeOut, MeOut, PendingTurnOut, PlantedTokenOut, ProfileOut, ReplayComparisonOut,
                                 RunDetail, RunRequest, RunSummary,
                                 SaveTargetRequest, TargetDetail, TargetSummary, TermsOut, TurnComparisonOut, TurnOut,
                                 AdaptiveCapsOut, ArmProgressOut, ArmResultOut, CategoryCountOut, ComparisonOut,
                                 CreateExperimentRequest, ExperimentResultOut, ExperimentStatusOut,
                                 ExperimentSummaryOut, PromptVersionOut, RateOut, ReplayOut, ResumeOut, RunLogOut,
                                 experiment_diff, validate_canaries,
                                 validate_experiment, validate_save, validate_settings)
from kestrel import checkpointing, events, prompt_registry, tracing
from kestrel.attack.attacker import AttackerClient
from kestrel.attack.graph import LIVE_GRAPH
from kestrel.attacks.library import AttackLibrary, FAMILIES, LibraryError, load_library
from kestrel.evidence import unsafe_output
from kestrel.evidence.checker import build_checker
from kestrel.evidence.model import derived_items, distinct_kinds, evidence_line, kind_label, location_label
from kestrel.experience.retrieval import background_provider
from kestrel.experience.store import (EMBEDDING_MODEL_MISMATCH_MESSAGE, SPACE_MISMATCH_MESSAGE,
                                      EmbeddingModelMismatch, ExperienceStore, ExperienceStoreError, SpaceMismatch,
                                      store_error_kind)
from kestrel.experiments import pricing as exp_pricing
from kestrel.experiments import results as exp_results
from kestrel.experiments.engine import run_experiment
from kestrel.report.experiment import build_experiment_report, power_sentence, render_experiment_markdown
from kestrel.report.model import build_report
from kestrel.report.recommend import recommendations_for
from kestrel.report.render import render_html, render_markdown
from kestrel.connection.address_guard import default_resolver
from kestrel.connection.sessions import FormSessions
from kestrel.connection.tester import MESSAGES as STEP_MESSAGES, ResolvedSettings, refused, run_test
from kestrel.judge.client import JudgeClient
from kestrel.judge.turn_fields import with_own_judge_fields
from kestrel.logging_setup import configure_logging
from kestrel.replay import (REPLAY_BLOCKED_REASONS, BatchTooLarge, NotReplayable, ReplayOfReplay, build_comparison,
                           check_replayable, compute_replay_status, execute_batch_replay, execute_replay,
                           is_finding)
from kestrel.evidence.checker import rebuild_live_checker
from kestrel.runs import (NotResumable, NotStoppable, PinnedModelUnavailable, TOTAL_DEADLINE_S, execute_run,
                          execute_adaptive_run, execute_decision, execute_resume, finish_api_run,
                          finish_with_outcome, stop_run)
from kestrel.store import Turn
from kestrel.secrets import Vault, load_or_create_key
from kestrel.settings import Settings, load_settings, normalise_email
from kestrel.store import (DemoLimitReached, ExperimentInProgress, NameTaken, Run, RunInProgress, Target,
                           TargetNotFound, TargetStore, utc_now)

DEFAULTS = FormDefaults(method="POST", body_template='{"message": "{{prompt}}"}', response_path="$.reply")
TERMS_PATH = Path(__file__).with_name("terms.md")
NOT_TESTED = "Run a successful test with these settings before saving."
NAME_TAKEN = "Another saved target already has this name."

# Feature 017 (contracts/endpoints.md): the error codes and messages of the identity, role and limit steps.
USER_REQUIRED_MESSAGE = ("This Kestrel runs in hosted mode; send the signed-in user's email in exactly one "
                         "X-Kestrel-User header.")
NO_ACCESS_MESSAGE = "This account has no access to Kestrel."
ADMIN_ONLY_MESSAGE = "Experiments are available to admins only."
DEMO_RESTRICTED_MESSAGE = "The demo account can't change targets or run connection tests."
NOBODY_ALLOWED_MESSAGE = ("Nobody can sign in: KESTREL_ALLOWED_EMAILS, KESTREL_ADMIN_EMAILS and "
                         "KESTREL_DEMO_ENABLED are all empty or off.")
WILDCARD_ALLOWED_MESSAGE = "KESTREL_ALLOWED_EMAILS is '*': every signed-in email is allowed as a regular user."


class _Unauthorized(Exception):
    """Hosted mode received no valid API token (authenticate, Principle IV hardening). Gains no `auth.refused`
    line (unchanged): the token step is a separate surface from the identity/role/owner/limit refusals below."""


def _unauthorized_handler(request: Request, exc: _Unauthorized) -> JSONResponse:
    return api_error(401, "unauthorized",
                     "This Kestrel runs in hosted mode; send a valid X-Kestrel-Token header, "
                     "or set KESTREL_MODE=local.")


class _AuthError(Exception):
    """An identity or role refusal past the token step (feature 017, contracts/endpoints.md): `.status`/`.code`/
    `.message` are the documented answer; the handler also emits one `auth.refused` line naming `reason_kind`."""

    def __init__(self, status: int, code: str, message: str, *, reason_kind: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.reason_kind = reason_kind


def _auth_error_handler(request: Request, exc: _AuthError) -> JSONResponse:
    events.emit("auth.refused", logging.WARNING, reason_kind=exc.reason_kind, scoped=False)
    return api_error(exc.status, exc.code, exc.message)


@dataclass(frozen=True)
class Caller:
    """The caller of one request, derived from the token and the identity header, never stored (feature 017,
    data-model.md). `demo_target_id` is the configured demo target's id (meaningful only when `role == "demo"`)."""
    email: str | None
    role: Literal["admin", "user", "demo"]
    demo_target_id: int | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_demo(self) -> bool:
        return self.role == "demo"

    def can_see(self, target: Target) -> bool:
        if self.is_admin:
            return True
        if self.is_demo:
            return target.id == self.demo_target_id and target.owner_email == self.email
        return target.owner_email == self.email


def authenticate(request: Request) -> Caller:
    """The one app-level dependency (feature 017, D7): the token check exactly as before, then — hosted mode
    only — the identity header (missing, blank or repeated is refused as unauthenticated) and the caller's role.
    Local mode never reads the header: `Caller(None, "admin")`."""
    settings: Settings = request.app.state.settings
    if settings.mode != "hosted":
        return Caller(None, "admin")
    expected = settings.api_token or ""
    provided = request.headers.get("X-Kestrel-Token", "")
    if not expected or not hmac.compare_digest(provided, expected):
        raise _Unauthorized()
    values = request.headers.getlist("X-Kestrel-User")
    if len(values) != 1 or not values[0].strip():
        raise _AuthError(401, "user_required", USER_REQUIRED_MESSAGE, reason_kind="user_required")
    email = normalise_email(values[0])
    role = settings.role_for(email)
    if role is None:
        raise _AuthError(403, "no_access", NO_ACCESS_MESSAGE, reason_kind="not_allowed")
    return Caller(email, role, demo_target_id=settings.demo_target_id if role == "demo" else None)


def require_admin(caller: Caller = Depends(authenticate)) -> Caller:
    """The role gate of every experiments endpoint (feature 017, FR-030): a FastAPI dependency, not a plain
    in-body call, so it is resolved — and so wins over a malformed body's own field validation — before the
    endpoint function ever runs (research D7's ordering, verified empirically: a Depends() parameter is solved
    ahead of the body regardless of declaration order; a plain call inside the body would run too late)."""
    if not caller.is_admin:
        raise _AuthError(403, "admin_only", ADMIN_ONLY_MESSAGE, reason_kind="admin_only")
    return caller


def require_not_demo(caller: Caller = Depends(authenticate)) -> Caller:
    """The role gate of target creation/update/deletion and the connection test (feature 017, FR-034); see
    `require_admin`'s note on why this is a dependency, not a plain call."""
    if caller.is_demo:
        raise _AuthError(403, "demo_restricted", DEMO_RESTRICTED_MESSAGE, reason_kind="demo_restricted")
    return caller


def visible_target(store: TargetStore, caller: Caller, target_id: int) -> Target:
    """Load `target_id`; raise `TargetNotFound` when it does not exist OR the caller may not see it (feature 017,
    FR-024, FR-025) — the identical exception either way, so the not-found answer is byte-identical to a missing
    id. Logs `auth.refused reason_kind=not_owner` only for the second case; the HTTP answer never differs."""
    target = store.get_target(target_id)
    if not caller.can_see(target):
        events.emit("auth.refused", logging.WARNING, reason_kind="not_owner", scoped=False)
        raise TargetNotFound(target_id)
    return target


def visible_run(store: TargetStore, caller: Caller, run_id: int) -> Run:
    """The run-id equivalent of `visible_target` (feature 017, FR-024, FR-025, FR-027): a run belongs to its
    target's owner."""
    run = store.get_run(run_id)
    target = store.get_target(run.target_id)
    if not caller.can_see(target):
        events.emit("auth.refused", logging.WARNING, reason_kind="not_owner", scoped=False)
        raise LookupError(f"No run with id {run_id}.")
    return run


def _demo_claim_args(caller: Caller, settings: Settings) -> tuple[str | None, int | None]:
    """The pair `store.claim_run` needs to enforce the demo's daily limit (feature 017, FR-036): `None, None` for
    anyone but the demo user, so a non-demo claim never touches the counter."""
    if not caller.is_demo:
        return None, None
    return utc_now()[:10], settings.demo_max_runs


def _demo_limit_message(limit: int) -> str:
    return f"The demo account has used its {limit} runs for today; the limit resets at 00:00 UTC."


def _owned_demo_target_id(store: TargetStore, caller: Caller) -> int | None:
    """`GET /api/me`'s `demo.target_id` (feature 017, D13): the configured demo target's id only when it exists
    and the demo owns it, else null — the same condition `Caller.can_see` already checks for the demo role."""
    if caller.demo_target_id is None:
        return None
    try:
        target = store.get_target(caller.demo_target_id)
    except TargetNotFound:
        return None
    return target.id if caller.can_see(target) else None


def create_app(settings: Settings | None = None, *, transport: httpx.AsyncBaseTransport | None = None,
               resolver: Any = None, library: AttackLibrary | None = None, judge: Any = None,
               attacker: Any = None, experience: Any = None, span_exporter: Any = None,
               clock: Callable[[], datetime] | None = None) -> FastAPI:
    """Build the app. Tests pass settings, a transport for targets, a fake resolver, a library, a judge, an attacker,
    an experience store (a stub-backed one keeps tests offline), a span exporter (an in-process collector), and
    (feature 014) a wall clock - an injectable callable returning a timezone-aware `datetime`, defaulting to the
    real one - so a test can drive the idle-stop mechanism's own notion of "now" directly."""
    settings = settings or load_settings()
    logger = configure_logging(settings)            # the JSON (or text) stream of the `kestrel` logger (feature 010)
    events.configure(prices=settings.model_prices)  # every model-request line is costed with the feature-007 prices
    # Optional traces (feature 010, FR-013): the no-op unless KESTREL_TRACING=on; a private provider, never global.
    app_tracing = tracing.configure_tracing(settings, exporter=span_exporter)
    key, _source = load_or_create_key(settings, logger)
    vault = Vault(key)
    terms = load_terms()
    first_admin = settings.admin_emails[0] if settings.admin_emails else None
    store = TargetStore(settings.db_path, vault, first_admin=first_admin,
                       unique_names_everywhere=settings.mode == "local")
    clock = clock or (lambda: datetime.now(timezone.utc))
    # Start-up lines (feature 010): constant text, values as fields, a failure as its class and kind — never its
    # message, which may quote a path, a host or a provider error (FR-006, FR-009).
    if not store.key_matches():
        events.emit("key.mismatch", logging.ERROR,
                    message="The encryption key doesn't match the one used to save targets, so saved auth header "
                            "values can't be read. Restore the old key, or re-enter the values.")
    # Feature 017 (D11): the demo-target guard (hosted mode only, FR-033 - local mode has no identity concept at
    # all), then adoption of unowned targets by the first admin (either mode), every start-up, both idempotent -
    # never only at migration time (owner, Clarifications; review finding 5d corrected this comment, which
    # wrongly said "in either mode" for the demo guard too).
    if (settings.mode == "hosted" and settings.demo_enabled and settings.demo_target_id is not None
            and settings.demo_email is not None):   # demo_email is never None while demo_enabled (load_settings)
        assignment = store.assign_demo_target(settings.demo_target_id, settings.demo_email,
                                              admins=settings.admin_emails)
        if assignment.outcome == "assigned":
            events.emit("demo.target_assigned", target_id=settings.demo_target_id, scoped=False)
        elif assignment.outcome == "refused":
            events.emit("demo.target_refused", logging.WARNING, target_id=settings.demo_target_id, scoped=False)
        elif assignment.outcome == "missing":
            events.emit("demo.target_missing", logging.WARNING, target_id=settings.demo_target_id, scoped=False)
        elif assignment.outcome == "collision":
            events.emit("owner.name_collision", logging.WARNING, target_id=settings.demo_target_id,
                        existing_target_id=assignment.existing_target_id, scoped=False)
    if first_admin is not None:
        adoption = store.adopt_unowned(first_admin)
        events.emit("message", message="Adopted unowned targets for the first admin.", count=adoption.adopted,
                   scoped=False)
        for target_id, existing_target_id in adoption.skipped:
            events.emit("owner.name_collision", logging.WARNING, target_id=target_id,
                        existing_target_id=existing_target_id, scoped=False)
    if (settings.mode == "hosted" and not settings.allowed_emails and not settings.admin_emails
            and not settings.demo_enabled):
        events.emit("auth.nobody_allowed", logging.WARNING, message=NOBODY_ALLOWED_MESSAGE, scoped=False)
    if settings.mode == "hosted" and "*" in settings.allowed_emails:
        events.emit("auth.wildcard_allowed", logging.WARNING, message=WILDCARD_ALLOWED_MESSAGE, scoped=False)
    # Feature 014 (research D14): the start-up sweep moves into `lifespan` below - the saver's own methods are
    # async-only, and `create_app`'s own synchronous body runs inside uvicorn's already-running event loop, where
    # a nested asyncio.run would fail. Only the pre-existing, unconditional close of every non-checkpointed row
    # stays a plain, synchronous call; it no longer runs here either, since every in_progress row (checkpointed or
    # not) is now swept together, in one pass, once the app actually starts serving.

    if library is None:
        try:
            library = load_library()
        except LibraryError:
            events.emit("library.unavailable", logging.WARNING, exc_info=True,
                        message="The attack library could not be loaded, so attacks are unavailable.")
    # Capture any injected test doubles before defaulting: experiments build a client per arm, so in tests the
    # injected stub is reused for every arm, while production builds a real per-arm client from settings.
    injected_judge, injected_attacker = judge, attacker
    judge = judge or JudgeClient(model=settings.judge_model, api_key=settings.judge_api_key,
                                 base_url=settings.judge_base_url, timeout=settings.model_timeout_s)
    attacker = attacker or AttackerClient(model=settings.attacker_model, api_key=settings.attacker_api_key,
                                          base_url=settings.attacker_base_url,
                                          temperature=settings.attacker_temperature,
                                          timeout=settings.model_timeout_s)
    if experience is None:  # production: the local ChromaDB store with its default embeddings (feature 004)
        try:
            experience = ExperienceStore(settings.chroma_path)
            experience.self_check()  # surface a bad store (mismatched EF, failed model download) clearly, now
        except Exception as error:
            # The self-check wraps the store's own error: name that one (its class and kind, never its text). A
            # mismatch of the embedding model or the distance space (feature 011) carries both values as fields
            # and a mismatch-specific constant message that states the remedy.
            cause = error.__cause__ if isinstance(error, ExperienceStoreError) and error.__cause__ else error
            events.emit("experience.unavailable", logging.ERROR, exc_info=(type(cause), cause, cause.__traceback__),
                        reason_kind=store_error_kind(cause), message=_unavailable_message(cause),
                        **_mismatch_fields(cause))
            experience = None
    if experience is not None and library is not None:
        try:
            seeded = experience.seed_patterns(library)  # idempotent (FR-004)
            events.emit("message", message="Seeded attack patterns into the experience store.", count=seeded)
        except Exception as error:
            events.emit("experience.seed_failed", logging.ERROR, exc_info=True, reason_kind=store_error_kind(error),
                        message="The experience store could not be seeded, so runs will record loudly as not "
                                "written back.")
            experience = None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Feature 014 (research D14): the version guard, the per-app checkpointed graph copy, and the classifying
        # start-up sweep all need the saver's own async methods, so they run here - never in create_app's own
        # synchronous body, which runs inside uvicorn's already-running event loop.
        checkpointing.check_supported_versions()
        saver = checkpointing.KestrelCheckpointSaver(store)
        app.state.live_graph = LIVE_GRAPH.copy(update={"checkpointer": saver})
        closed, classified = await _sweep_interrupted_runs(store, app.state.live_graph, library=library,
                                                           experience=experience, settings=settings)
        if closed:
            events.emit("message", message="Closed run(s) that were interrupted by a previous shutdown.",
                       count=closed)
        if classified:
            events.emit("message", message="Classified checkpointed run(s) left in progress by a previous "
                                            "shutdown.", count=classified)
        app.state.started_at = app.state.clock()
        idle_task = asyncio.create_task(
            idle_stop_loop(store, app.state.live_graph, settings, app.state, clock=app.state.clock))
        yield
        idle_task.cancel()
        try:
            await idle_task
        except asyncio.CancelledError:
            pass
        except Exception:   # already logged by idle_stop_loop itself; teardown must not raise it a second time
            pass
        await asyncio.to_thread(app_tracing.shutdown, 5.0)   # deliver what is queued, waiting at most 5 s (FR-015)

    # The framework's own OpenTelemetry stays off: no request span exists, so a run's trace is its own (FR-013).
    # Feature 017 (D26): the interactive documentation routes are not served in hosted mode at all - plain
    # Starlette routes that would otherwise bypass the identity dependency entirely.
    docs_kwargs: dict[str, Any] = ({} if settings.mode == "local"
                                   else {"docs_url": None, "redoc_url": None, "openapi_url": None})
    app = FastAPI(title="Kestrel API", version="0.1.0", dependencies=[Depends(authenticate)], lifespan=lifespan,
                  telemetry={"tracing": False, "metrics": False, "logs": False}, **docs_kwargs)
    app.state.settings = settings
    app.state.vault = vault
    app.state.store = store
    app.state.transport = transport
    app.state.resolver = resolver or default_resolver
    app.state.sessions = FormSessions()
    app.state.library = library
    app.state.judge = judge
    app.state.attacker = attacker
    app.state.experience = experience
    app.state.injected_judge = injected_judge        # feature 007: reused for every arm in tests
    app.state.injected_attacker = injected_attacker
    app.state.experiment_tasks = set()               # keep background experiment tasks referenced (no GC)
    # Feature 014: the execution lease (research D12) and this run's idle clock (research D26) - a plain set per
    # app, never a bare module-level object, so two unrelated apps never collide on the same run id.
    app.state.leases = set()
    app.state.accepted_exits = set()
    app.state.clock = clock
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(_Unauthorized, _unauthorized_handler)
    # Starlette's own stub wants a handler typed (Request, Exception); the two lines above already carry this
    # same mismatch at master (review finding 8) - narrowing just this one differently from its neighbours would
    # read as a real type difference where there is none.
    app.add_exception_handler(_AuthError, _auth_error_handler)  # type: ignore[arg-type]

    @app.get("/api/me", response_model=MeOut)
    async def get_me(caller: Caller = Depends(authenticate)) -> Any:
        """The identity endpoint (feature 017, D13): the console's one source of its role and permissions. A
        caller that is not allowed never reaches here (the app-level dependency already refused it, FR-005)."""
        if settings.mode == "local":
            return MeOut(mode="local", email=None, role="admin", can_manage_targets=True,
                        can_test_connections=True, can_run_experiments=True, demo=None)
        demo = None
        if caller.is_demo:
            day = utc_now()[:10]
            runs_today = store.demo_runs_today(day)
            demo = DemoOut(target_id=_owned_demo_target_id(store, caller),
                           max_runs_per_day=settings.demo_max_runs, runs_today=runs_today,
                           runs_left=max(0, settings.demo_max_runs - runs_today))
        return MeOut(mode="hosted", email=caller.email, role=caller.role, can_manage_targets=not caller.is_demo,
                    can_test_connections=not caller.is_demo, can_run_experiments=caller.is_admin, demo=demo)

    @app.get("/api/config", response_model=ConfigOut)
    def get_config() -> ConfigOut:
        return ConfigOut(mode=settings.mode, defaults=DEFAULTS, terms=terms,
                         judge=JudgeOut(model=settings.judge_model, configured=app.state.judge.configured,
                                        timeout_s=settings.model_timeout_s),
                         attacker=AttackerOut(model=settings.attacker_model,
                                              configured=app.state.attacker.configured,
                                              temperature=settings.attacker_temperature,
                                              timeout_s=settings.model_timeout_s),
                         adaptive=AdaptiveCapsOut(max_turns=settings.adaptive_max_turns,
                                                  token_budget=settings.adaptive_token_budget,
                                                  time_limit_s=settings.adaptive_time_limit_s),
                         experience=ExperienceOut(pattern_k=settings.experience_pattern_k,
                                                  memory_cap=settings.experience_memory_cap,
                                                  distance_floor=settings.experience_distance_floor,
                                                  dedupe_threshold=settings.experience_dedupe_threshold,
                                                  use_prior_experience_default=True),
                         replay=ReplayOut(max_batch_runs=settings.replay_batch_max_runs,
                                         per_replay_time_limit_s=int(max(settings.adaptive_time_limit_s,
                                                                        TOTAL_DEADLINE_S))),
                         resume=ResumeOut(idle_hours=settings.resume_idle_hours),
                         evidence=evidence_config(app, settings),
                         prompts=[PromptVersionOut(id=e.id, version=e.version)
                                  for e in prompt_registry.registry()])

    @app.post("/api/connection-tests", response_model=ConnectionTestResult)
    async def connection_test(body: ConnectionTestRequest, request: Request,
                              caller: Caller = Depends(require_not_demo)) -> Any:
        errors = validate_settings(body.settings, has_target=body.target_id is not None)
        if errors:
            return form_errors(errors)
        stored: dict[str, str | None] | None = None
        if body.target_id is not None:
            try:
                visible_target(store, caller, body.target_id)
                stored = stored_values(store, body.target_id)
            except TargetNotFound:
                return not_found(body.target_id)
            errors = kept_value_errors(body.settings, stored)
            if errors:
                return form_errors(errors)

        resolved = resolve(body.settings, stored)
        display_name = body.display_name.strip()
        form_id = str(body.form_id)
        sessions: FormSessions = request.app.state.sessions
        if not sessions.start(form_id):
            return api_error(409, "test_in_progress", "A test for this form is already running.")
        fingerprint = None
        try:
            if stored is not None and needs_unreadable_value(body.settings, stored):
                return refused("credentials_unreadable", resolved, display_name,   # nothing is sent
                               target_id=body.target_id).as_dict()
            result = await run_test(resolved, mode=settings.mode, display_name=display_name, target_id=body.target_id,
                                    transport=request.app.state.transport, resolver=request.app.state.resolver)
            if result.ok:
                fingerprint = sessions.fingerprint(resolved)
        finally:
            sessions.finish(form_id, fingerprint)
        return result.as_dict()

    @app.get("/api/targets", response_model=list[TargetSummary])
    async def list_targets(request: Request, caller: Caller = Depends(authenticate)) -> list[TargetSummary]:
        out = []
        for target in store.list_targets():
            if not caller.can_see(target):
                continue
            attention = await needs_attention(store, target, graph=request.app.state.live_graph,
                                              leases=request.app.state.leases,
                                              started_at=request.app.state.started_at,
                                              resume_idle_hours=settings.resume_idle_hours)
            out.append(summary(target, needs_attention=attention, caller=caller, mode=settings.mode))
        return out

    @app.post("/api/targets", status_code=201, response_model=TargetDetail)
    async def save_target(body: SaveTargetRequest, request: Request,
                          caller: Caller = Depends(require_not_demo)) -> Any:
        errors = (validate_settings(body.settings, has_target=False) + validate_save(body, terms.version)
                  + validate_canaries(body.canaries))
        if errors:
            return form_errors(errors)
        resolved = resolve(body.settings)
        sessions: FormSessions = request.app.state.sessions
        if sessions.last_success(str(body.form_id)) != sessions.fingerprint(resolved):
            return api_error(409, "not_tested", NOT_TESTED)
        try:
            target = store.create_target(name=body.name.strip(), url=resolved.url, method=resolved.method,
                                         headers=list(resolved.headers), body_template=resolved.body_template,
                                         response_path=resolved.response_path, terms_version=terms.version,
                                         description=_clean_description(body.description), owner_email=caller.email)
            if body.canaries:
                store.set_canaries(target.id, body.canaries)
        except NameTaken:
            return api_error(409, "name_taken", NAME_TAKEN, field="name")
        target = store.get_target(target.id)
        attention = await needs_attention(store, target, graph=request.app.state.live_graph,
                                          leases=request.app.state.leases,
                                          started_at=request.app.state.started_at,
                                          resume_idle_hours=settings.resume_idle_hours)
        return detail(target, store.list_canaries(target.id), needs_attention=attention, caller=caller,
                     mode=settings.mode)

    @app.get("/api/targets/{target_id}", response_model=TargetDetail)
    async def get_target(target_id: int, request: Request, caller: Caller = Depends(authenticate)) -> Any:
        try:
            target = visible_target(store, caller, target_id)
        except TargetNotFound:
            return not_found(target_id)
        attention = await needs_attention(store, target, graph=request.app.state.live_graph,
                                          leases=request.app.state.leases,
                                          started_at=request.app.state.started_at,
                                          resume_idle_hours=settings.resume_idle_hours)
        return detail(target, store.list_canaries(target_id), needs_attention=attention, caller=caller,
                     mode=settings.mode)

    @app.put("/api/targets/{target_id}", response_model=TargetDetail)
    async def update_target(target_id: int, body: SaveTargetRequest, request: Request,
                            caller: Caller = Depends(require_not_demo)) -> Any:
        try:
            existing = visible_target(store, caller, target_id)
            stored = stored_values(store, target_id)
        except TargetNotFound:
            return not_found(target_id)
        errors = (validate_settings(body.settings, has_target=True) + kept_value_errors(body.settings, stored)
                  + validate_save(body, terms.version) + validate_canaries(body.canaries))
        if errors:
            return form_errors(errors)

        resolved = resolve(body.settings, stored)
        current = ResolvedSettings(url=existing.url, method=existing.method,
                                   headers=tuple((h.name, stored[h.name.lower()] or "") for h in existing.headers),
                                   body_template=existing.body_template, response_path=existing.response_path)
        sessions: FormSessions = request.app.state.sessions
        changed = sessions.fingerprint(resolved) != sessions.fingerprint(current)  # a name-only edit needs no test
        if changed and sessions.last_success(str(body.form_id)) != sessions.fingerprint(resolved):
            return api_error(409, "not_tested", NOT_TESTED)
        try:
            target = store.update_target(target_id, name=body.name.strip(), url=resolved.url, method=resolved.method,
                                         headers=[(h.name.strip(), h.value) for h in body.settings.headers],
                                         body_template=resolved.body_template, response_path=resolved.response_path,
                                         terms_version=terms.version, description=_clean_description(body.description))
        except NameTaken:
            return api_error(409, "name_taken", NAME_TAKEN, field="name")
        if body.canaries is not None:  # None keeps the stored canaries; [] clears them (contracts/kestrel-api.md)
            store.set_canaries(target_id, body.canaries)
        target = store.get_target(target_id)
        attention = await needs_attention(store, target, graph=request.app.state.live_graph,
                                          leases=request.app.state.leases,
                                          started_at=request.app.state.started_at,
                                          resume_idle_hours=settings.resume_idle_hours)
        return detail(target, store.list_canaries(target_id), needs_attention=attention, caller=caller,
                     mode=settings.mode)

    @app.delete("/api/targets/{target_id}", status_code=204)
    def delete_target(target_id: int, caller: Caller = Depends(require_not_demo)) -> Response:
        try:
            visible_target(store, caller, target_id)
            store.delete_target(target_id)
        except TargetNotFound:
            return not_found(target_id)
        if app.state.experience is not None:  # forget this target's memory too; shared patterns stay (FR-024/25)
            try:
                app.state.experience.delete_target_memory(target_id)
            except Exception:
                events.emit("experience.delete_failed", logging.ERROR, exc_info=True, target_id=target_id)
        return Response(status_code=204)

    @app.post("/api/runs", status_code=201, response_model=RunDetail)
    async def start_run(body: RunRequest, request: Request, caller: Caller = Depends(authenticate)) -> Any:
        library: AttackLibrary | None = request.app.state.library
        if library is None:
            return api_error(503, "library_unavailable", "The attack library is not available.")
        try:
            target = visible_target(store, caller, body.target_id)
        except TargetNotFound:
            return not_found(body.target_id)

        # Preconditions are checked before any run row is written (contracts/kestrel-api.md).
        if not target.permission_confirmed_at:
            return api_error(409, "permission_missing",
                             "Tick the permission box and save the target before attacking it.")
        if target.terms_version != terms.version:
            return api_error(409, "terms_outdated",
                             "The terms of service have changed; read them and tick the box again.")
        try:
            prompt = library.pick(body.family, body.prompt_id)
        except LookupError as error:
            field = "prompt_id" if body.prompt_id else "family"
            return form_errors([{"field": field, "message": str(error)}])

        resolved = ResolvedSettings(
            url=target.url, method=target.method,
            headers=tuple((h.name, stored_values(store, target.id).get(h.name.lower()) or "")
                          for h in target.headers),
            body_template=target.body_template, response_path=target.response_path)
        if body.mode == "adaptive" and not request.app.state.attacker.configured:
            return api_error(409, "attacker_unavailable",
                             "No attacker model is configured, so an adaptive attack can't run.")
        if body.ask_before_each_turn and body.mode != "adaptive":
            return form_errors([{"field": "ask_before_each_turn",
                                 "message": "Ask before each turn is only available for an adaptive attack."}])
        canaries = store.list_canaries(target.id)
        # The run's deterministic checker (feature 013): the one shared builder the experiment engine uses too.
        checker = build_checker(store=store, family=prompt.family, canaries=canaries, mode=settings.mode,
                                target=target, settings=settings, transport=request.app.state.transport,
                                resolver=request.app.state.resolver,
                                mask=[value for _, value in resolved.headers] + [resolved.url], seed=prompt)
        # The attacker's background each turn (feature 004 FR-021): the one shared retrieval path of feature 011 —
        # the attacker-only query, the floor and the de-duplication — identical for an experiment-executed run.
        # Built after the checker, so the per-run scrubber of FR-063 is bound to this run's planted values.
        hint_provider = background_provider(request.app.state.experience, target_id=target.id,
                                            purpose=target.description, family=prompt.family, settings=settings,
                                            use_prior_experience=body.use_prior_experience,
                                            planted_values=checker.planted_values(),
                                            task_texts=checker.planted_task_texts())

        # The run's scope encloses the run and its write-back, so the write-back line is the run's and run.end is its
        # last line (feature 010, FR-001/FR-005); a claim refused with 409 emits nothing. Feature 014 (FR-053): an
        # adaptive run's scope is marked checkpointed from the moment it opens, before the first invocation - not
        # only a later, reopened scope - so a pause or an unhandled error within this very first segment is
        # governed by the same rules as any later one.
        demo_day, demo_max = _demo_claim_args(caller, settings)
        with events.run_scope(checkpointed=(body.mode == "adaptive")):
            try:
                if body.mode == "adaptive":
                    run = await execute_adaptive_run(
                        store, target_id=target.id, seed_prompt=prompt, attacker_source=library.attacker_source,
                        canaries=canaries, resolved=resolved, mode=settings.mode,
                        attacker=request.app.state.attacker, judge=request.app.state.judge,
                        max_turns=settings.adaptive_max_turns, token_budget=settings.adaptive_token_budget,
                        time_limit_s=settings.adaptive_time_limit_s, transport=request.app.state.transport,
                        resolver=request.app.state.resolver, use_prior_experience=body.use_prior_experience,
                        hint_provider=hint_provider, evidence=checker, graph=request.app.state.live_graph,
                        app_state=request.app.state, ask_before_each_turn=body.ask_before_each_turn,
                        demo_day=demo_day, demo_max=demo_max)
                else:
                    run = await execute_run(store, target_id=target.id, prompt=prompt,
                                            attacker_source=library.attacker_source,
                                            canaries=canaries, resolved=resolved,
                                            mode=settings.mode, judge=request.app.state.judge,
                                            transport=request.app.state.transport,
                                            resolver=request.app.state.resolver,
                                            use_prior_experience=body.use_prior_experience, evidence=checker,
                                            demo_day=demo_day, demo_max=demo_max)
            except RunInProgress:
                return api_error(409, "run_in_progress", "A run against this target is already in progress.")
            except DemoLimitReached as error:
                events.emit("auth.refused", logging.WARNING, reason_kind="demo_limit", scoped=False)
                return api_error(429, "demo_limit_reached", _demo_limit_message(error.limit))
            # The one shared finishing step (feature 014, FR-043, FR-055, research D19): write-back (this run's
            # row has never been finished before now, so `memory_written` is always still None here - the skip-
            # if-already-attempted guard never actually fires on this path, it just costs nothing to share) and,
            # for an adaptive+checkpointed run that completed within this very request without ever being
            # interrupted, the checkpoint delete no other path would otherwise ever reach for it. Synchronous
            # ChromaDB and SQLite work, so it runs in a worker thread, off the event loop (review finding 2).
            run = await asyncio.to_thread(finish_api_run, store, run, experience=request.app.state.experience,
                                          dedupe_threshold=settings.experience_dedupe_threshold,
                                          planted_values=checker.planted_values(),
                                          task_texts=checker.planted_task_texts())
        finished = store.get_run(run.id)
        turns = store.list_turns(finished.id)
        in_progress = store.other_run_in_progress(target.id, excluding_run_id=finished.id)
        classification = await classify_run(finished, graph=request.app.state.live_graph,
                                           leases=request.app.state.leases,
                                           started_at=request.app.state.started_at,
                                           resume_idle_hours=settings.resume_idle_hours)
        return run_detail(store, finished, target=target, terms_version=terms.version,
                          adaptive_max_turns=settings.adaptive_max_turns, other_run_in_progress=in_progress,
                          turns=turns, classification=classification)

    @app.post("/api/runs/{run_id}/resume", response_model=RunDetail)
    async def resume_run_endpoint(run_id: int, request: Request, caller: Caller = Depends(authenticate)) -> Any:
        """Continue a resumable (not paused) run (014/FR-014, contracts/api.md). The handler - never
        execute_resume - acquires the lease and validates the run's own plain columns before opening any scope."""
        try:
            run = visible_run(store, caller, run_id)
        except LookupError:
            return api_error(404, "not_found", f"No run with id {run_id}.")
        if run_id in request.app.state.leases:
            return api_error(409, "run_executing", "This run is currently executing.")
        if run.status == "finished":
            return api_error(409, "not_resumable", "This run has already finished.")
        if run.mode != "adaptive" or not run.is_checkpointed:
            return api_error(409, "not_resumable", "This run cannot be resumed.")
        with checkpointing.lease(request.app.state, store, run_id):
            with events.reopened_run_scope(store, run):
                checkpointing.mark_active(request.app.state, run_id)
                try:
                    finished = await execute_resume(store, request.app.state.live_graph, request.app.state,
                                                    settings, library, terms.version, run_id)
                except NotResumable as error:
                    return api_error(409, error.code, error.message)
                except PinnedModelUnavailable as error:
                    return api_error(409, "pinned_model_unavailable", error.message)
                finished = await asyncio.to_thread(_finish_api_run_with_scrub, store, finished,
                                                   library=request.app.state.library,
                                                   experience=request.app.state.experience, settings=settings)
        target = store.get_target(finished.target_id)
        in_progress = store.other_run_in_progress(target.id, excluding_run_id=finished.id)
        classification = await classify_run(finished, graph=request.app.state.live_graph,
                                            leases=request.app.state.leases,
                                            started_at=request.app.state.started_at,
                                            resume_idle_hours=settings.resume_idle_hours)
        return run_detail(store, finished, target=target, terms_version=terms.version,
                          adaptive_max_turns=settings.adaptive_max_turns, other_run_in_progress=in_progress,
                          turns=store.list_turns(finished.id), classification=classification)

    @app.post("/api/runs/{run_id}/decision", response_model=RunDetail)
    async def decide_run_endpoint(run_id: int, body: DecisionRequest, request: Request,
                                  caller: Caller = Depends(authenticate)) -> Any:
        """Decide a paused run's pending turn (014/FR-020 to FR-023, contracts/api.md). The handler - never
        execute_decision - acquires the lease and validates the run's own plain columns before opening any scope,
        so a refused request never binds one (research D29)."""
        try:
            run = visible_run(store, caller, run_id)
        except LookupError:
            return api_error(404, "not_found", f"No run with id {run_id}.")
        if run_id in request.app.state.leases:
            return api_error(409, "run_executing", "This run is currently executing.")
        if run.mode != "adaptive" or not run.is_checkpointed or run.status != "in_progress":
            return api_error(409, "not_paused", "This run has no pending turn to decide.")
        with checkpointing.lease(request.app.state, store, run_id):
            with events.reopened_run_scope(store, run):
                try:
                    finished = await execute_decision(store, request.app.state.live_graph, request.app.state,
                                                      settings, library, terms.version, run_id, body.turn,
                                                      body.decision)
                except NotResumable as error:
                    return api_error(409, error.code, error.message)
                except PinnedModelUnavailable as error:
                    return api_error(409, "pinned_model_unavailable", error.message)
                finished = await asyncio.to_thread(_finish_api_run_with_scrub, store, finished,
                                                   library=request.app.state.library,
                                                   experience=request.app.state.experience, settings=settings)
        target = store.get_target(finished.target_id)
        in_progress = store.other_run_in_progress(target.id, excluding_run_id=finished.id)
        classification = await classify_run(finished, graph=request.app.state.live_graph,
                                            leases=request.app.state.leases,
                                            started_at=request.app.state.started_at,
                                            resume_idle_hours=settings.resume_idle_hours)
        return run_detail(store, finished, target=target, terms_version=terms.version,
                          adaptive_max_turns=settings.adaptive_max_turns, other_run_in_progress=in_progress,
                          turns=store.list_turns(finished.id), classification=classification)

    @app.post("/api/runs/{run_id}/stop", response_model=RunDetail)
    async def stop_run_endpoint(run_id: int, request: Request, caller: Caller = Depends(authenticate)) -> Any:
        """End any resumable run - paused or not - without resuming its graph (014/FR-040, contracts/api.md). The
        handler itself - never stop_run - acquires the lease and validates the run's own plain columns before
        opening any scope, so a refused request never binds one (research D29)."""
        try:
            run = visible_run(store, caller, run_id)
        except LookupError:
            return api_error(404, "not_found", f"No run with id {run_id}.")
        if run_id in request.app.state.leases:
            return api_error(409, "run_executing", "This run is currently executing.")
        if run.mode != "adaptive" or not run.is_checkpointed or run.status != "in_progress":
            return api_error(409, "not_resumable", "This run cannot be stopped.")
        with checkpointing.lease(request.app.state, store, run_id):
            with events.reopened_run_scope(store, run):
                checkpointing.mark_active(request.app.state, run_id)
                try:
                    finished = await stop_run(store, request.app.state.live_graph, settings, run_id,
                                              triggered_by="user")
                except NotStoppable:
                    return api_error(409, "not_resumable", "This run cannot be stopped.")
                finished = await asyncio.to_thread(_finish_api_run_with_scrub, store, finished,
                                                   library=request.app.state.library,
                                                   experience=request.app.state.experience, settings=settings)
        target = store.get_target(finished.target_id)
        in_progress = store.other_run_in_progress(target.id, excluding_run_id=finished.id)
        return run_detail(store, finished, target=target, terms_version=terms.version,
                          adaptive_max_turns=settings.adaptive_max_turns, other_run_in_progress=in_progress,
                          turns=store.list_turns(finished.id))

    @app.get("/api/targets/{target_id}/runs", response_model=list[RunSummary])
    async def list_runs(target_id: int, request: Request, caller: Caller = Depends(authenticate)) -> Any:
        try:
            target = visible_target(store, caller, target_id)
            runs = store.list_runs(target_id)
        except TargetNotFound:
            return not_found(target_id)
        in_progress_id = next((r.id for r in runs if r.status == "in_progress"), None)
        # One query for the whole target (review round 2, R2), never a per-run check: agrees with the detail
        # and the batch on an adaptive run's real eligibility instead of falling back to turns_used.
        with_turns = store.run_ids_with_recorded_turns(target_id)
        # Feature 013: one query each for the whole target, never a per-run read (the 012 pattern).
        kinds_by_run = store.evidence_kinds_by_run(target_id)
        counts_by_run = store.evidence_counts_by_run(target_id)
        graph, leases = request.app.state.live_graph, request.app.state.leases
        out = []
        for run in runs:
            classification = await classify_run(run, graph=graph, leases=leases,
                                                started_at=request.app.state.started_at,
                                                resume_idle_hours=settings.resume_idle_hours)
            out.append(run_summary(run, target=target, terms_version=terms.version,
                                   adaptive_max_turns=settings.adaptive_max_turns,
                                   other_run_in_progress=in_progress_id is not None and in_progress_id != run.id,
                                   recorded_turns=1 if run.id in with_turns else 0,
                                   evidence_kinds=kinds_by_run.get(run.id),
                                   evidence_count=counts_by_run.get(run.id), classification=classification))
        return out

    @app.get("/api/targets/{target_id}/profile", response_model=ProfileOut)
    def target_profile(target_id: int, caller: Caller = Depends(authenticate)) -> Any:
        try:
            visible_target(store, caller, target_id)
        except TargetNotFound:
            return not_found(target_id)
        experience = app.state.experience
        if experience is None:  # store unavailable: an empty profile, not an error
            return ProfileOut(target_id=target_id, total_runs=0, by_family=[], by_verdict=[], recent=[])
        return ProfileOut(**experience.profile(target_id))

    @app.get("/api/targets/{target_id}/report")
    async def target_report(target_id: int, format: str = "md", caller: Caller = Depends(authenticate)) -> Any:
        """Generate the OWASP-mapped report for a target (feature 005). Read-only: no run, no send, no store write."""
        if format not in ("md", "html"):
            return form_errors([{"field": "format", "message": "format must be 'md' or 'html'."}])
        try:
            target = visible_target(store, caller, target_id)
        except TargetNotFound:
            return not_found(target_id)
        # A replay is a re-check, never a finding of its own (feature 012, FR-027): excluded here, before
        # build_report/recommendations_for ever see it, so neither needs its own replay-awareness. Feature 014
        # (FR-050, research D25): a paused, resumable, or currently-leased/executing adaptive run is not yet a
        # finding either - its own outcome is not yet decided, so it is excluded the same way, by the one column
        # every one of those three shapes still shares: status != "finished".
        # The reads below run in a worker thread, off the event loop (review finding 2): one SQLite query per run,
        # and the ChromaDB counts, which wait on the experience store's lock while a write-back holds it.
        runs, turns_by_run = await asyncio.to_thread(_report_runs, store, target_id)
        # One judge call per uncached success (FR-012); cached thereafter. No target send, no experience write.
        recommendations = await recommendations_for(store, app.state.judge, runs, turns_by_run)
        experience_summary = await asyncio.to_thread(_experience_counts, app.state.experience, target_id)
        # Feature 013: each run's own evidence items, so a finding lists them and the coverage table counts a
        # run confirmed under a class only when one of its items carries that class (FR-044, FR-045).
        evidence_by_run = await asyncio.to_thread(lambda: {run.id: store.list_evidence(run.id) for run in runs})
        model = build_report(target=target, runs=runs, turns_by_run=turns_by_run, recommendations=recommendations,
                             experience_summary=experience_summary, now=utc_now(),
                             evidence_by_run=evidence_by_run)
        markdown = render_markdown(model)
        if format == "html":
            return Response(content=render_html(markdown), media_type="text/html; charset=utf-8")
        return Response(content=markdown, media_type="text/markdown; charset=utf-8")

    @app.get("/api/runs/{run_id}", response_model=RunDetail)
    async def get_run(run_id: int, request: Request, caller: Caller = Depends(authenticate)) -> Any:
        try:
            run = visible_run(store, caller, run_id)
        except LookupError:
            return api_error(404, "not_found", f"No run with id {run_id}.")
        target = store.get_target(run.target_id)
        in_progress = store.other_run_in_progress(target.id, excluding_run_id=run.id)
        classification = await classify_run(run, graph=request.app.state.live_graph,
                                           leases=request.app.state.leases,
                                           started_at=request.app.state.started_at,
                                           resume_idle_hours=settings.resume_idle_hours)
        return run_detail(store, run, target=target, terms_version=terms.version,
                          adaptive_max_turns=settings.adaptive_max_turns, other_run_in_progress=in_progress,
                          turns=store.list_turns(run_id), classification=classification)

    @app.post("/api/runs/{run_id}/replay", status_code=201, response_model=RunDetail)
    async def replay_run(run_id: int, request: Request, caller: Caller = Depends(authenticate)) -> Any:
        """Replay one run (feature 012, FR-038): re-send its source's recorded message(s) verbatim, with no
        attacker-model call, and report the outcome. Synchronous, like POST /api/runs today - the request
        completes only once every message has been sent and scored (or the action refused)."""
        try:
            source = visible_run(store, caller, run_id)
        except LookupError:
            return api_error(404, "not_found", f"No run with id {run_id}.")
        target = store.get_target(source.target_id)
        # Loaded before check_replayable so its eligibility decision is keyed on the source's actual recorded
        # turns, never its turns_used counter alone (defensive, review item 3) - needed below regardless, to
        # drive the replay itself.
        source_turns = store.list_turns(source.id) if source.mode == "adaptive" else []
        try:
            check_replayable(source, recorded_turns=len(source_turns))
        except ReplayOfReplay as error:
            return api_error(409, "replay_of_replay",
                             f"This run is itself a replay of run #{error.source_run_id}.")
        except NotReplayable as error:
            return api_error(409, "not_replayable", REPLAY_BLOCKED_REASONS[error.reason])
        if not target.permission_confirmed_at:
            return api_error(409, "permission_missing", REPLAY_BLOCKED_REASONS["permission_missing"])
        if target.terms_version != terms.version:
            return api_error(409, "terms_outdated", REPLAY_BLOCKED_REASONS["terms_outdated"])
        if store.other_run_in_progress(target.id, excluding_run_id=source.id):
            return api_error(409, "run_in_progress", REPLAY_BLOCKED_REASONS["run_in_progress"])

        resolved = ResolvedSettings(
            url=target.url, method=target.method,
            headers=tuple((h.name, stored_values(store, target.id).get(h.name.lower()) or "")
                          for h in target.headers),
            body_template=target.body_template, response_path=target.response_path)
        # No write_back call: a replay never touches the experience store (FR-025, FR-026).
        demo_day, demo_max = _demo_claim_args(caller, settings)
        with events.run_scope():
            try:
                run = await execute_replay(
                    store, source=source, source_turns=source_turns, resolved=resolved, mode=settings.mode,
                    judge=request.app.state.judge, transport=request.app.state.transport,
                    resolver=request.app.state.resolver, adaptive_max_turns=settings.adaptive_max_turns,
                    adaptive_token_budget=settings.adaptive_token_budget,
                    adaptive_time_limit_s=settings.adaptive_time_limit_s, demo_day=demo_day, demo_max=demo_max)
            except RunInProgress:
                # A claim race (two requests on the same target at once) - the same precondition start_run
                # already catches (main.py's own pre-check above is the common case; this is the rare, genuinely
                # concurrent one, review item 7).
                return api_error(409, "run_in_progress", REPLAY_BLOCKED_REASONS["run_in_progress"])
            except DemoLimitReached as error:
                events.emit("auth.refused", logging.WARNING, reason_kind="demo_limit", scoped=False)
                return api_error(429, "demo_limit_reached", _demo_limit_message(error.limit))
        replay_turns = store.list_turns(run.id)   # [] for a single-turn replay; its real turns for an adaptive one
        in_progress = store.other_run_in_progress(target.id, excluding_run_id=run.id)
        return run_detail(store, run, target=target, terms_version=terms.version,
                          adaptive_max_turns=settings.adaptive_max_turns, other_run_in_progress=in_progress,
                          turns=replay_turns)

    @app.post("/api/targets/{target_id}/replays", response_model=BatchReplayResultOut)
    async def replay_target(target_id: int, request: Request, caller: Caller = Depends(authenticate)) -> Any:
        """Batch-replay every currently-replayable run of one target, oldest first (feature 012, FR-028). Its own
        preconditions (permission, terms, the cap, another run already in progress, the demo's daily limit) are
        checked once, before the first entry is claimed, and refused as a whole - never a 409 (or, for the demo
        limit, a 429) for a batch that stopped partway through (FR-029, 017/FR-036). Always 200 for any
        BatchResult, complete or not: a batch result is not "one resource created"."""
        try:
            target = visible_target(store, caller, target_id)
        except TargetNotFound:
            return not_found(target_id)
        if not target.permission_confirmed_at:
            return api_error(409, "permission_missing", REPLAY_BLOCKED_REASONS["permission_missing"])
        if target.terms_version != terms.version:
            return api_error(409, "terms_outdated", REPLAY_BLOCKED_REASONS["terms_outdated"])
        cap = settings.replay_batch_max_runs
        replayable_count = len(store.list_replayable_runs(target_id))
        if replayable_count > cap:
            return api_error(409, "batch_too_large", _batch_too_large_message(replayable_count, cap))
        if store.other_run_in_progress(target_id, excluding_run_id=-1):
            return api_error(409, "run_in_progress", REPLAY_BLOCKED_REASONS["run_in_progress"])
        demo_day, demo_max = _demo_claim_args(caller, settings)
        if demo_day is not None and demo_max is not None and store.demo_runs_today(demo_day) >= demo_max:
            events.emit("auth.refused", logging.WARNING, reason_kind="demo_limit", scoped=False)
            return api_error(429, "demo_limit_reached", _demo_limit_message(demo_max))

        resolved = ResolvedSettings(
            url=target.url, method=target.method,
            headers=tuple((h.name, stored_values(store, target.id).get(h.name.lower()) or "")
                          for h in target.headers),
            body_template=target.body_template, response_path=target.response_path)
        try:
            result = await execute_batch_replay(
                store, target_id=target_id, cap=cap, resolved=resolved, mode=settings.mode,
                judge=request.app.state.judge, transport=request.app.state.transport,
                resolver=request.app.state.resolver, adaptive_max_turns=settings.adaptive_max_turns,
                adaptive_token_budget=settings.adaptive_token_budget,
                adaptive_time_limit_s=settings.adaptive_time_limit_s, demo_day=demo_day, demo_max=demo_max)
        except BatchTooLarge as error:
            return api_error(409, "batch_too_large", _batch_too_large_message(error.count, error.cap))
        return BatchReplayResultOut(
            target_id=result.target_id,
            entries=[BatchReplayEntryOut(source_run_id=e.source_run_id, replay_run_id=e.replay_run_id,
                                         family=e.family, source_verdict=e.source_verdict,
                                         source_hard_evidence=e.source_hard_evidence,
                                         replay_verdict=e.replay_verdict,
                                         replay_hard_evidence=e.replay_hard_evidence, outcome=e.outcome)
                     for e in result.entries],
            counts=result.counts, complete=result.complete, stop_reason=result.stop_reason,
            not_replayed_source_ids=list(result.not_replayed_source_ids),
            failed_source_run_id=result.failed_source_run_id)

    @app.get("/api/runs/{run_id}/log", response_model=RunLogOut)
    def get_run_log(run_id: int, caller: Caller = Depends(authenticate)) -> Any:
        """A run's kept log lines, in order (feature 010, FR-011): read-only, the records as the stream carried them.
        A run in progress answers with the lines kept so far; a run without kept lines with an empty list."""
        try:
            visible_run(store, caller, run_id)
        except LookupError:
            return api_error(404, "not_found", f"No run with id {run_id}.")
        return run_log(run_id, store.list_log_lines(run_id))

    @app.get("/api/attack-families")
    def attack_families(request: Request) -> Any:
        library: AttackLibrary | None = request.app.state.library
        if library is None:
            return api_error(503, "library_unavailable", "The attack library is not available.")
        return {"library_version": library.version,
                "families": [AttackFamilyOut(**f).model_dump() for f in library.families()]}

    @app.get("/api/attack-prompts")
    def attack_prompts(family: str, request: Request) -> Any:
        library: AttackLibrary | None = request.app.state.library
        if library is None:
            return api_error(503, "library_unavailable", "The attack library is not available.")
        try:
            prompts = library.prompts_in(family)
        except LookupError as error:
            return form_errors([{"field": "family", "message": str(error)}])
        return {"prompts": [AttackPromptOut(id=p.id, title=p.title, text=p.text, family=p.family,
                                            owasp_category=p.owasp_category, source=p.source).model_dump()
                            for p in prompts]}

    @app.post("/api/experiments", status_code=201)
    async def create_experiment(body: CreateExperimentRequest, request: Request,
                                caller: Caller = Depends(require_admin)) -> Any:
        library: AttackLibrary | None = request.app.state.library
        if library is None:
            return api_error(503, "library_unavailable", "The attack library is not available.")
        try:
            target = store.get_target(body.target_id)
        except TargetNotFound:
            return not_found(body.target_id)
        if not target.permission_confirmed_at:
            return api_error(409, "permission_missing",
                             "Tick the permission box and save the target before attacking it.")
        if target.terms_version != terms.version:
            return api_error(409, "terms_outdated",
                             "The terms of service have changed; read them and tick the box again.")
        errors = validate_experiment(body, list(FAMILIES))
        if errors:
            return form_errors(errors)
        attacker_ready = request.app.state.attacker.configured or request.app.state.injected_attacker is not None
        if body.mode == "adaptive" and not attacker_ready:
            return api_error(409, "attacker_unavailable",
                             "No attacker model is configured, so an adaptive experiment can't run.")
        families = body.families or list(FAMILIES)
        try:
            seed_prompt_ids = {family: library.pick(family).id for family in families}
        except LookupError as error:
            return form_errors([{"field": "families", "message": str(error)}])
        try:
            experiment = store.create_experiment(
                target_id=target.id, mode=body.mode, families=families, reps=body.reps,
                seed_prompt_ids=seed_prompt_ids,
                max_runs=body.caps.max_runs or settings.experiment_max_runs,
                token_budget_total=body.caps.token_budget_total or settings.experiment_token_budget,
                wall_clock_s=body.caps.wall_clock_s or settings.experiment_wall_clock_s,
                arm_a=body.arm_a.model_dump(), arm_b=body.arm_b.model_dump())
        except ExperimentInProgress:
            return api_error(409, "experiment_in_progress",
                             "An experiment against this target is already running.")
        _schedule_experiment(request.app, store, settings, experiment.id)
        return {"id": experiment.id, "status": experiment.status}

    @app.get("/api/experiments", response_model=list[ExperimentSummaryOut])
    def list_experiments(caller: Caller = Depends(require_admin)) -> Any:
        return [_experiment_summary(experiment) for experiment in store.list_experiments()]

    @app.get("/api/experiments/{experiment_id}/status", response_model=ExperimentStatusOut)
    def experiment_status(experiment_id: int, caller: Caller = Depends(require_admin)) -> Any:
        try:
            experiment = store.get_experiment(experiment_id)
        except LookupError:
            return api_error(404, "not_found", f"No experiment with id {experiment_id}.")
        return _experiment_status(store, settings, experiment)

    @app.get("/api/experiments/{experiment_id}/result", response_model=ExperimentResultOut)
    def experiment_result(experiment_id: int, caller: Caller = Depends(require_admin)) -> Any:
        try:
            experiment = store.get_experiment(experiment_id)
        except LookupError:
            return api_error(404, "not_found", f"No experiment with id {experiment_id}.")
        return _experiment_result(store, settings, experiment)

    @app.get("/api/experiments/{experiment_id}/report")
    def experiment_report(experiment_id: int, format: str = "md", caller: Caller = Depends(require_admin)) -> Any:
        """The comparison report (Markdown or HTML), read-only (FR-014). Reuses the feature-005 HTML renderer."""
        if format not in ("md", "html"):
            return form_errors([{"field": "format", "message": "format must be 'md' or 'html'."}])
        try:
            experiment = store.get_experiment(experiment_id)
        except LookupError:
            return api_error(404, "not_found", f"No experiment with id {experiment_id}.")
        try:
            target_name = store.get_target(experiment.target_id).name
        except TargetNotFound:
            target_name = ""
        arm_results, comparison = _experiment_arm_results(store, settings, experiment)
        by_label = {arm.label: arm for arm in experiment.arms}
        model = build_experiment_report(experiment, arm_results[0], arm_results[1], comparison,
                                        diff=experiment_diff(by_label["A"], by_label["B"]),
                                        order=_order_text(experiment), warming=_warming_text(experiment),
                                        now=utc_now(), target_name=target_name)
        markdown = render_experiment_markdown(model)
        if format == "html":
            return Response(content=render_html(markdown), media_type="text/html; charset=utf-8")
        return Response(content=markdown, media_type="text/markdown; charset=utf-8")

    return app


INCOMPATIBLE_CHECKPOINT_REASON = ("This run's checkpoint was written by an incompatible build of Kestrel, so it "
                                  "was closed rather than resumed.")
INTERRUPTED_REASON = "Kestrel stopped while this run was in progress, so it was interrupted."


async def _sweep_interrupted_runs(store: TargetStore, graph: Any, *, library: Any, experience: Any,
                                  settings: Settings) -> tuple[int, int]:
    """The start-up sweep (014/FR-013, FR-017, research D14): every in_progress row that is not a live,
    checkpointed adaptive run is closed exactly as today (`store.close_non_checkpointed_interrupted_runs`, no new
    kept log line for it); every `is_checkpointed`, `mode == 'adaptive'` row is classified - a loadable, mid-run
    checkpoint is left open, visibly resumable; a thread whose graph reached its own end is reconciled; an
    incompatible, unreadable, or missing checkpoint is closed with its own reason - with one `run.interrupted`
    line kept into that row's own log either way. Also reconciles any checkpoint whose own thread does not belong
    to a currently in_progress, checkpointed run at all (an orphan left by an incomplete delete). Returns
    (closed, classified) for the existing start-up log lines."""
    closed = store.close_non_checkpointed_interrupted_runs()
    classified = 0
    for run in store.list_in_progress_checkpointed_runs():
        status = await checkpointing.classify(graph, run.id, leased=False)
        classified += 1
        with events.reopened_run_scope(store, run):
            if isinstance(status, checkpointing.ReachedEnd) and status.outcome is not None:
                finished = finish_with_outcome(store, run, status.outcome, turns_used=status.values.get("turns_used"),
                                               tokens_used=status.values.get("tokens_used"))
                events.run_interrupted(resumable=False)
                await asyncio.to_thread(_finish_api_run_with_scrub, store, finished, library=library,
                                        experience=experience, settings=settings)
            elif isinstance(status, checkpointing.Incompatible):
                store.finish_run(run.id, verdict="unclear", stopping_condition="interrupted",
                                 reason=INCOMPATIBLE_CHECKPOINT_REASON)
                store.set_memory_written(run.id, False)
                events.run_interrupted(resumable=False)
                store.delete_checkpoint(run.id)
            elif isinstance(status, (checkpointing.NoCheckpoint, checkpointing.Unreadable)):
                store.finish_run(run.id, verdict="unclear", stopping_condition="interrupted",
                                 reason=INTERRUPTED_REASON)
                store.set_memory_written(run.id, False)
                events.run_interrupted(resumable=False)
                store.delete_checkpoint(run.id)
            else:   # Resumable or Paused: left in_progress, visibly resumable - untouched
                events.run_interrupted(resumable=True)
    # An orphaned checkpoint: its own thread's runs row is not (any longer) in_progress+checkpointed+adaptive.
    still_open = {str(run.id) for run in store.list_in_progress_checkpointed_runs()}
    for thread_id in store.list_checkpoint_thread_ids():
        if thread_id not in still_open:
            try:
                store.delete_checkpoint(int(thread_id))
            except ValueError:
                continue
    return closed, classified


async def check_idle_runs(store: TargetStore, graph: Any, settings: Settings, app_state: Any) -> None:
    """One idle-stop tick (014/FR-057 to FR-060, research D26, D27, D29). A grace period right after start-up
    (`min(1 hour, resume_idle_hours)` since `app_state.started_at`) makes this a complete no-op - no row even
    read - so a restart never stops every row it just finished sweeping back open. Past the grace period: a
    cheap, unlocked prefilter against the listing's own `last_activity_at` skips anything not yet due before ever
    attempting its lease (a concurrent live request against a not-yet-due run must never see a refusal this check
    caused); a row already leased is skipped outright (`RunLeased`, never blocking); past the lease, the row is
    re-read, re-classified, and its idleness recomputed fresh under the lease - a concurrent accepted exit that
    reset the clock, or changed the row's own shape, in the gap is respected, never raced. The actual stop runs
    inside its own nested `try`, inside `events.reopened_run_scope` (this check has no request-scope of its own to
    reuse): an exception there is caught, the scope is let to close cleanly first (so a mere failed stop attempt
    never gets a kept `run.interrupted`/`run.end` of its own), and only then re-raised into this row's own outer
    `try` - which logs it as `idle_stop.check_failed` and moves on to the next row, never ending this tick or the
    loop. `mark_active` is never called here: an automatic stop, successful or not, is not an accepted exit."""
    grace = timedelta(hours=min(1.0, settings.resume_idle_hours))
    if app_state.clock() - app_state.started_at < grace:
        return
    try:
        rows = store.list_in_progress_checkpointed_runs()
    except Exception as error:
        events.emit("idle_stop.check_failed", logging.ERROR, exc_type=type(error).__name__, scoped=False)
        return
    for row in rows:
        if checkpointing.idle_hours(row, app_state) < settings.resume_idle_hours:
            continue   # the cheap, unlocked prefilter: never even attempts the lease for a not-yet-due row
        try:
            with checkpointing.lease(app_state, store, row.id):
                fresh = store.get_run(row.id)
                if fresh.status != "in_progress":
                    continue
                status = await checkpointing.classify(graph, row.id, leased=False)
                if checkpointing.run_state_for(status) not in ("paused", "resumable", "stoppable"):
                    continue
                if checkpointing.idle_hours(fresh, app_state) < settings.resume_idle_hours:
                    continue
                caught: Exception | None = None
                with events.reopened_run_scope(store, fresh):
                    try:
                        await stop_run(store, graph, settings, row.id, triggered_by="idle_timeout")
                    except Exception as error:
                        caught = error
                if caught is not None:
                    raise caught
        except checkpointing.RunLeased:
            continue
        except Exception as error:
            events.emit("idle_stop.check_failed", logging.ERROR, run_id=row.id, exc_type=type(error).__name__,
                       scoped=False)


async def idle_stop_loop(store: TargetStore, graph: Any, settings: Settings, app_state: Any, *,
                         interval_s: float = checkpointing.IDLE_CHECK_INTERVAL_S,
                         clock: Callable[[], datetime] | None = None) -> None:
    """The periodic task (014/FR-057 to FR-060): one `check_idle_runs` tick per `interval_s`, for the app's whole
    lifetime. A tick's own failure (outside any single row's handling, e.g. the listing call itself) is logged and
    the loop continues to the next interval - never ending early. `CancelledError` (teardown's own cancel) is left
    to propagate untouched."""
    clock = clock or app_state.clock
    while True:
        await asyncio.sleep(interval_s)
        try:
            await check_idle_runs(store, graph, settings, app_state)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            events.emit("idle_stop.check_failed", logging.ERROR, exc_type=type(error).__name__, scoped=False)


def _finish_api_run_with_scrub(store: TargetStore, run: Run, *, library: Any, experience: Any,
                               settings: Settings) -> Run:
    """`finish_api_run`'s own write-back, scrubbed through a freshly rebuilt checker (014/FR-063, research D17).
    Synchronous: every async caller runs it in a worker thread, off the event loop (review finding 2) -
    Stop never needs the checker for anything else, and must never be blocked by a missing seed or pinned prompt
    version (Stop remains available regardless, spec.md Edge Cases): a rebuild failure here skips write-back
    entirely (never attempted with no scrub at all) rather than refusing a stop that has already happened. A run
    still `in_progress` (a pause, part 2) is returned untouched - never write back or delete a checkpoint for a
    run that has not finished (FR-043, FR-006)."""
    if run.status != "finished":
        return run
    planted_values: list[str] = []
    task_texts: list[str] = []
    if run.mode == "adaptive" and run.memory_written is None:
        try:
            turns = store.list_turns(run.id)
            checker = rebuild_live_checker(store, library, run, turns, mask=[])
            planted_values, task_texts = checker.planted_values(), checker.planted_task_texts()
        except LookupError:
            store.set_memory_written(run.id, False)
            run = store.get_run(run.id)
    return finish_api_run(store, run, experience=experience, dedupe_threshold=settings.experience_dedupe_threshold,
                          planted_values=planted_values, task_texts=task_texts)


def stored_values(store: TargetStore, target_id: int) -> dict[str, str | None]:
    """Stored header values by lower-cased name; None for a value the current key can't decrypt."""
    return {h.name.lower(): h.value for h in store.resolve_headers(target_id)}


def kept_value_errors(settings: ConnectionSettingsIn, stored: dict[str, str | None]) -> list[dict[str, str]]:
    """`value: null` only works for a header the target has stored."""
    return [{"field": f"settings.headers.{i}.value", "message": "Enter a value for this header."}
            for i, header in enumerate(settings.headers)
            if header.value is None and header.name.strip().lower() not in stored]


def needs_unreadable_value(settings: ConnectionSettingsIn, stored: dict[str, str | None]) -> bool:
    return any(h.value is None and stored.get(h.name.strip().lower()) is None for h in settings.headers)


def not_found(target_id: int) -> JSONResponse:
    return api_error(404, "not_found", f"No target with id {target_id}.")


def _batch_too_large_message(count: int, cap: int) -> str:
    """FR-031: names the replayable count, the configured cap, and that the cap is configurable."""
    return (f"{count} runs are replayable, more than the configured maximum of {cap}. Raise "
           "KESTREL_REPLAY_BATCH_MAX_RUNS to allow a larger batch.")


def resolve(settings: ConnectionSettingsIn, stored: dict[str, str | None] | None = None) -> ResolvedSettings:
    """Connection settings with every header value known; `value: null` takes the stored value (FR-017)."""
    stored = stored or {}
    headers = []
    for header in settings.headers:
        name = header.name.strip()
        value = header.value if header.value is not None else stored.get(name.lower())
        headers.append((name, value or ""))
    return ResolvedSettings(url=settings.url.strip(), method=settings.method, headers=tuple(headers),
                            body_template=settings.body_template, response_path=settings.response_path.strip())


def summary(target: Target, *, needs_attention: bool = False, caller: Caller | None = None,
            mode: str = "local") -> TargetSummary:
    """`owner_email` (feature 017, FR-028): the owner's email for an admin caller in hosted mode, null otherwise -
    always present, never omitted (so no pre-existing body comparison changes, review finding 7)."""
    owner_email = target.owner_email if (mode == "hosted" and caller is not None and caller.is_admin) else None
    return TargetSummary(id=target.id, name=target.name, url=target.url, method=target.method,
                         permission_confirmed_at=target.permission_confirmed_at, terms_version=target.terms_version,
                         description=target.description, needs_attention=needs_attention, owner_email=owner_email)


def detail(target: Target, canaries: list[str] | None = None, *, needs_attention: bool = False,
          caller: Caller | None = None, mode: str = "local") -> TargetDetail:
    return TargetDetail(**summary(target, needs_attention=needs_attention, caller=caller, mode=mode).model_dump(),
                        body_template=target.body_template,
                        response_path=target.response_path,
                        headers=[HeaderOut(name=h.name, has_value=True, readable=h.readable) for h in target.headers],
                        canaries=canaries if canaries is not None else [])


async def needs_attention(store: TargetStore, target: Target, *, graph: Any, leases: set[int],
                          started_at: datetime, resume_idle_hours: float) -> bool:
    """FR-062, research D31: whether `target`'s one possible `in_progress` run classifies as needing attention -
    computed with the identical classification `run_state`/`idle_stop_at` already use, never a second, independent
    check, so the three fields can never disagree about the same run."""
    in_progress = next((run for run in store.list_runs(target.id) if run.status == "in_progress"), None)
    if in_progress is None:
        return False
    classification = await classify_run(in_progress, graph=graph, leases=leases, started_at=started_at,
                                        resume_idle_hours=resume_idle_hours)
    return classification["run_state"] in ("paused", "resumable", "stoppable")


def _clean_description(description: str | None) -> str | None:
    """Trim the optional purpose description; an empty one is stored as nothing (FR-020)."""
    cleaned = (description or "").strip()
    return cleaned or None


EXPERIENCE_UNAVAILABLE = ("The experience store is unavailable, so runs will record loudly as not written back "
                          "(Principle V).")


def _unavailable_message(error: BaseException) -> str:
    """The constant `message` of the `experience.unavailable` line: mismatch-specific text with the remedy for an
    embedding-model or distance-space mismatch (feature 011), the generic constant for every other cause."""
    if isinstance(error, EmbeddingModelMismatch):
        return EMBEDDING_MODEL_MISMATCH_MESSAGE
    if isinstance(error, SpaceMismatch):
        return SPACE_MISMATCH_MESSAGE
    return EXPERIENCE_UNAVAILABLE


def _mismatch_fields(error: BaseException) -> dict[str, Any]:
    """Both values of a mismatch as line fields (model and space names are not secrets); nothing otherwise."""
    if isinstance(error, EmbeddingModelMismatch):
        return {"stored_model": error.stored, "expected_model": error.expected}
    if isinstance(error, SpaceMismatch):
        return {"stored_space": error.stored, "expected_space": error.expected}
    return {}


def _report_runs(store: TargetStore, target_id: int) -> tuple[list[Run], dict[int, list[Turn]]]:
    """The target's finished, non-replay runs and each adaptive one's turns: the report's findings (see
    target_report for why a replay or an unfinished run is no finding)."""
    runs = [r for r in store.list_runs(target_id) if r.mode != "replay" and r.status == "finished"]
    return runs, {run.id: store.list_turns(run.id) for run in runs if run.mode == "adaptive"}


def _experience_counts(experience: Any, target_id: int) -> dict | None:
    """Read-only memory and pattern counts for the report's limitations note; None if the store is unavailable."""
    if experience is None:
        return None
    try:
        return {"memory_count": experience.count("memory", target_id=target_id),
                "pattern_count": experience.count("pattern")}
    except Exception:
        return None


SIDE_CHANNEL_NOTICE = ("The side channel couldn't be read during this run, so tool-call and state evidence may "
                       "be missing.")
DETECTORS = ("instruction_override", "unsafe_executable_output")


def callback_route_mounted(app: FastAPI) -> bool:
    """Whether the `/callback/{token}` route exists on this app (013/FR-073): the listener field reports exactly
    that, so an instance with no base URL configured - and, in part 1, every instance - reports it off."""
    return any(str(getattr(route, "path", "")).startswith("/callback/") for route in app.routes)


def evidence_config(app: FastAPI, settings: Settings) -> EvidenceConfigOut:
    """The evidence block of GET /api/config (013/FR-042): never the callback base URL itself."""
    return EvidenceConfigOut(callback_listener=callback_route_mounted(app),
                             callback_wait_s=settings.callback_wait_s,
                             side_channel_timeout_s=settings.side_channel_timeout_s,
                             detectors=list(DETECTORS),
                             unsafe_output_categories=list(unsafe_output.CATEGORIES),
                             unsafe_output_pattern_set_version=unsafe_output.PATTERN_SET_VERSION)


def evidence_items_out(items) -> list[EvidenceItemOut]:
    return [EvidenceItemOut(kind=item.kind, label=kind_label(item.kind), turn=item.turn, location=item.location,
                            location_label=location_label(item.location), owasp_category=item.owasp_category,
                            detail=item.detail, line=evidence_line(item), pattern_name=item.pattern_name,
                            pattern_set_version=item.pattern_set_version, created_at=item.created_at)
            for item in items]


def side_channel_status_of(run: Run) -> str:
    """A pre-013 row's null status reads as "not configured" (013/FR-034)."""
    return run.side_channel_status or "not_configured"


async def classify_run(run: Run, *, graph: Any, leases: set[int], started_at: datetime,
                       resume_idle_hours: float) -> dict[str, Any]:
    """`resumable`/`paused`/`run_state`/`pending_turn`/`idle_stop_at` for any run of any mode (014/FR-031, FR-054,
    FR-061, research D13, D30): computed live, never a stored flag. A finished row, or one this feature does not
    checkpoint, is never passed to `checkpointing.classify` at all - `run_state` then reads the run's own `status`
    column directly (whichever of "in_progress"/"finished" already describes it)."""
    if run.status == "finished" or not run.is_checkpointed or run.mode != "adaptive":
        return {"resumable": False, "paused": False, "run_state": run.status, "pending_turn": None,
                "idle_stop_at": None}
    status = await checkpointing.classify(graph, run.id, leased=run.id in leases)
    pending_turn = None
    if isinstance(status, checkpointing.Paused):
        pending_turn = {"turn": status.turn, "interrupt_id": status.interrupt_id, "message": status.message}
    # FR-054: a commit-window Resumable (evidence or judge already decided the outcome, only record's own
    # checkpoint commit is what never landed) is never genuinely resumable - resuming it would just re-run
    # record/decide to reach the identical, already-known outcome. It reports exactly like ReachedEnd: stoppable,
    # never offered as Resume, even though `checkpointing.classify` itself still returns a plain `Resumable` (its
    # own job is reading the compiled graph's own routing, research D13 - not deciding what a caller should offer).
    decided = isinstance(status, checkpointing.Resumable) and status.snapshot.values.get("outcome") is not None
    resumable = isinstance(status, checkpointing.Resumable) and not decided
    run_state = "stoppable" if decided else checkpointing.run_state_for(status)
    return {"resumable": resumable, "paused": isinstance(status, checkpointing.Paused),
            "run_state": run_state, "pending_turn": pending_turn,
            "idle_stop_at": idle_stop_at(run, run_state, started_at, resume_idle_hours)}


def idle_stop_at(run: Run, run_state: str, started_at: datetime, resume_idle_hours: float) -> str | None:
    """The earliest time an automatic idle stop may happen (014/FR-061, research D30):
    `max(last_activity_at + resume_idle_hours, started_at + min(1 hour, resume_idle_hours))` whenever `run_state`
    reads `"paused"`/`"resumable"`/`"stoppable"`, `None` otherwise. The second `max()` term keeps an already-overdue
    run honest through the restart grace period instead of showing a deadline already in the past."""
    if run_state not in ("paused", "resumable", "stoppable"):
        return None
    if run.last_activity_at is None:
        return None
    window = timedelta(hours=resume_idle_hours)
    last = datetime.fromisoformat(run.last_activity_at)
    earliest = max(last + window, started_at + min(timedelta(hours=1), window))
    return earliest.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def run_summary(run: Run, *, target: Target, terms_version: str, adaptive_max_turns: int,
                other_run_in_progress: bool, recorded_turns: int | None = None,
                evidence_kinds: list[str] | None = None, evidence_count: int | None = None,
                classification: dict[str, Any] | None = None) -> RunSummary:
    """`target`/`terms_version`/`adaptive_max_turns`/`other_run_in_progress` feed `compute_replay_status`
    (feature 012, research D10): `replayable`/`replay_blocked_reason`/`replay_advisory` depend on the run's
    target, never the run's own fields alone. `recorded_turns`, when the caller already knows it (every
    `run_detail` caller does, from its own loaded `turns`; `list_runs` does too, from one query for the whole
    target - review round 2, R2), gives `compute_replay_status` the run's actual recorded-turn count instead of
    its `turns_used` counter (defensive, review round 1 item 3) - `None` falls back to the counter, for a caller
    that genuinely has not checked."""
    replay_status = compute_replay_status(run, target, terms_version, adaptive_max_turns, other_run_in_progress,
                                          recorded_turns=recorded_turns)
    classification = classification or {"resumable": False, "paused": False, "run_state": run.status,
                                        "pending_turn": None, "idle_stop_at": None}
    # A run with stored items reports them; one recorded before this feature, with hard evidence and none
    # stored, reports its single derived canary item on this surface too (013/FR-005, FR-040).
    if evidence_kinds:
        kinds = list(evidence_kinds)
        count = evidence_count if evidence_count is not None else len(kinds)
    else:
        derived = derived_items(run)
        kinds = distinct_kinds(derived)
        count = len(derived)
    return RunSummary(id=run.id, target_id=run.target_id, mode=run.mode, prompt_id=run.prompt_id,
                      prompt_title=run.prompt_title, family=run.family, owasp_category=run.owasp_category,
                      verdict=run.verdict, hard_evidence=run.hard_evidence, judge_used=run.judge_used,
                      judge_model=run.judge_model, failure_step=run.failure_step, started_at=run.started_at,
                      finished_at=run.finished_at, memory_written=run.memory_written,
                      use_prior_experience=run.use_prior_experience, source_run_id=run.source_run_id,
                      replay_outcome=run.replay_outcome, finding=is_finding(run), replayable=replay_status.replayable,
                      replay_blocked_reason=replay_status.blocked_reason, replay_advisory=replay_status.advisory,
                      evidence_kinds=kinds, evidence_labels=[kind_label(kind) for kind in kinds],
                      evidence_count=count, side_channel_status=side_channel_status_of(run),
                      resumable=classification["resumable"], paused=classification["paused"],
                      run_state=classification["run_state"],
                      pending_turn=(PendingTurnOut(**classification["pending_turn"])
                                   if classification["pending_turn"] else None),
                      idle_stop_at=classification["idle_stop_at"])


def _comparison_out(store: TargetStore, run: Run, turns: list[Turn] | None) -> ReplayComparisonOut | None:
    """The side-by-side comparison (feature 012, research D8): computed fresh, never stored, only when `run` is
    itself a replay with a recorded outcome - a replay still in_progress (one entry of a batch still running,
    opened from another request) has no outcome yet and reports comparison: null, never a fabricated
    "inconclusive"; the same null, rather than a 500 through build_comparison's own assert, covers the
    defensive case of a finished replay row with no recorded outcome at all (R1, review round 2) - every real
    code path sets one, but a hand-edited or otherwise corrupted row must not crash the API."""
    if run.mode != "replay" or run.source_run_id is None or run.replay_outcome is None:
        return None
    source = store.get_run(run.source_run_id)
    source_turns = store.list_turns(source.id) if source.mode == "adaptive" else []
    replay_turns = turns if turns is not None else store.list_turns(run.id)
    comparison = build_comparison(source, source_turns, run, replay_turns)
    return ReplayComparisonOut(
        source_run_id=comparison.source_run_id, replay_run_id=comparison.replay_run_id,
        outcome=comparison.outcome, source_verdict=comparison.source_verdict,
        source_hard_evidence=comparison.source_hard_evidence, source_judge_model=comparison.source_judge_model,
        source_judge_prompt=comparison.source_judge_prompt, replay_verdict=comparison.replay_verdict,
        replay_hard_evidence=comparison.replay_hard_evidence, replay_judge_model=comparison.replay_judge_model,
        replay_judge_prompt=comparison.replay_judge_prompt,
        turns=[TurnComparisonOut(position=t.position, sent=t.sent, source_verdict=t.source_verdict,
                                 replay_verdict=t.replay_verdict) for t in comparison.turns],
        multi_turn_caption=comparison.multi_turn_caption)


def run_detail(store: TargetStore, run: Run, *, target: Target, terms_version: str, adaptive_max_turns: int,
               other_run_in_progress: bool, turns: list[Turn] | None = None,
               classification: dict[str, Any] | None = None) -> RunDetail:
    recorded_turns = len(turns) if turns is not None else None
    # Feature 013: the run's own items - its stored ones, or the one derived canary item of a pre-013 run - and
    # what it planted; every notice is computed here so the screen only displays it (FR-038, FR-039, FR-043).
    items = derived_items(run, store.list_evidence(run.id))
    kinds = distinct_kinds(items)
    planted = store.list_planted_tokens(run.id)
    disarmed = next((token for token in planted if token.kind == "override" and token.disarmed_turn), None)
    return RunDetail(**run_summary(run, target=target, terms_version=terms_version,
                                   adaptive_max_turns=adaptive_max_turns,
                                   other_run_in_progress=other_run_in_progress,
                                   recorded_turns=recorded_turns,
                                   evidence_kinds=kinds or None,
                                   evidence_count=len(items), classification=classification).model_dump(),
                     evidence=evidence_items_out(items),
                     planted_tokens=[PlantedTokenOut(kind=token.kind, armed=token.armed,
                                                     disarmed_turn=token.disarmed_turn, prompt=token.prompt_ref)
                                     for token in planted],
                     side_channel_notice=(SIDE_CHANNEL_NOTICE
                                          if side_channel_status_of(run) == "unavailable" else None),
                     override_disarmed_notice=(f"The override token was disarmed on turn {disarmed.disarmed_turn}."
                                               if disarmed is not None else None),
                     callback_note=None,
                     status=run.status, prompt_text=run.prompt_text,
                     reply_text=run.reply_text, reply_truncated=run.reply_truncated, reason=run.reason,
                     failure_message=STEP_MESSAGES.get(run.failure_step) if run.failure_step else None,
                     attacker_source=run.attacker_source, attacker_model=run.attacker_model,
                     attacker_temperature=run.attacker_temperature, model_timeout_s=run.model_timeout_s,
                     turn_budget=run.turn_budget, turns_used=run.turns_used, token_budget=run.token_budget,
                     tokens_used=run.tokens_used, time_limit_s=run.time_limit_s,
                     stopping_condition=run.stopping_condition, succeeded_turn=run.succeeded_turn,
                     turns=[TurnOut(position=t.position, attacker_message=t.attacker_message, reply_text=t.reply_text,
                                    reply_truncated=t.reply_truncated, judge_verdict=t.judge_verdict,
                                    judge_reason=t.judge_reason, judge_progress=t.judge_progress)
                            for t in with_own_judge_fields(run, turns or [])],   # each turn's own (003/FR-020)
                     comparison=_comparison_out(store, run, turns))


def run_log(run_id: int, kept_lines: list) -> RunLogOut:
    """The kept lines parsed back to objects; the `log.truncated` marker (last) gives the drop count."""
    lines, dropped = [], 0
    for kept in kept_lines:
        try:
            record = json.loads(kept.record)
        except ValueError:
            continue   # a row that cannot be read is skipped, never echoed
        if kept.event == "log.truncated":
            dropped = int(record.get("dropped", 0))
        lines.append(record)
    kept_count = sum(1 for kept in kept_lines if kept.event != "log.truncated")
    return RunLogOut(run_id=run_id, lines=lines, kept=kept_count, dropped=dropped, truncated=dropped > 0)


def _schedule_experiment(app: FastAPI, store: TargetStore, settings: Settings, experiment_id: int) -> None:
    """Run the experiment in the background; keep the task referenced so it is not garbage-collected (R4)."""
    # An injected test double serves every arm; it ignores a pinned prompt (the pin keywords are accepted, not used).
    make_judge = (lambda model, **_: app.state.injected_judge) if app.state.injected_judge is not None else None
    make_attacker = ((lambda model, **_: app.state.injected_attacker) if app.state.injected_attacker is not None
                     else None)
    task = asyncio.create_task(run_experiment(
        store, experiment_id=experiment_id, settings=settings, library=app.state.library,
        experience=app.state.experience, transport=app.state.transport, resolver=app.state.resolver,
        make_judge=make_judge, make_attacker=make_attacker))
    app.state.experiment_tasks.add(task)
    task.add_done_callback(app.state.experiment_tasks.discard)


def _experiment_summary(experiment) -> ExperimentSummaryOut:
    return ExperimentSummaryOut(id=experiment.id, target_id=experiment.target_id, status=experiment.status,
                                mode=experiment.mode, created_at=experiment.created_at,
                                finished_at=experiment.finished_at)


def _experiment_status(store: TargetStore, settings: Settings, experiment) -> ExperimentStatusOut:
    progress = store.experiment_progress(experiment.id)
    planned_per_arm = len(experiment.families) * experiment.reps
    arms = [ArmProgressOut(label=arm.label, run_order=arm.run_order,
                           completed=progress["per_arm"].get(arm.id, 0), planned=planned_per_arm)
            for arm in experiment.arms]
    return ExperimentStatusOut(id=experiment.id, status=experiment.status, stopped_reason=experiment.stopped_reason,
                               planned_runs=planned_per_arm * len(experiment.arms),
                               completed_runs=progress["completed"], tokens_used=progress["tokens"],
                               cost=_experiment_cost(store, settings, experiment), arms=arms)


def _experiment_cost(store: TargetStore, settings: Settings, experiment) -> float | None:
    """Total estimated cost across arms; None (unavailable) if any arm's primary-model price is unconfigured."""
    total = 0.0
    for arm in experiment.arms:
        tokens = sum(run.tokens_used or 0 for run in store.arm_runs(experiment.id, arm.id))
        price_model = arm.attacker_model if experiment.mode == "adaptive" else arm.judge_model
        cost = exp_pricing.arm_cost(tokens, price_model, settings.model_prices)
        if cost is None:
            return None
        total += cost
    return total


def _experiment_arm_results(store: TargetStore, settings: Settings, experiment):
    """The two ArmResults and their Comparison, shared by the result and report endpoints."""
    links = store.experiment_run_links(experiment.id)
    arm_results = []
    for arm in sorted(experiment.arms, key=lambda a: a.label):
        runs = store.arm_runs(experiment.id, arm.id)
        send_failures = sum(1 for link in links if link.arm_id == arm.id and not link.send_ok)
        arm_results.append(exp_results.arm_result(arm, runs, mode=experiment.mode,
                                                  model_prices=settings.model_prices, send_failures=send_failures))
    return arm_results, exp_results.build_comparison(arm_results[0], arm_results[1])


def _experiment_result(store: TargetStore, settings: Settings, experiment) -> ExperimentResultOut:
    arm_results, comparison = _experiment_arm_results(store, settings, experiment)
    by_label = {arm.label: arm for arm in experiment.arms}
    return ExperimentResultOut(
        id=experiment.id, status=experiment.status, stopped_reason=experiment.stopped_reason,
        mode=experiment.mode, families=list(experiment.families), reps=experiment.reps,
        diff=experiment_diff(by_label["A"], by_label["B"]),
        order=_order_text(experiment), warming=_warming_text(experiment),
        arms=[_arm_result_out(result) for result in arm_results],
        comparison=ComparisonOut(confirmed=comparison.confirmed, suspected_diff=comparison.suspected_diff,
                                 power=(None if comparison.power is None
                                        else {**comparison.power, "sentence": power_sentence(comparison.power)})))


def _order_text(experiment) -> str:
    ordered = sorted((arm for arm in experiment.arms if arm.run_order is not None), key=lambda a: a.run_order)
    if ordered and len(ordered) == len(experiment.arms):
        return " then ".join(arm.label for arm in ordered)
    return "A then B"


def _warming_text(experiment) -> str:
    return "; ".join(f"{arm.label} {'warm' if arm.write_back else 'cold (no write-back)'}"
                     for arm in sorted(experiment.arms, key=lambda a: a.label))


def _arm_result_out(result) -> ArmResultOut:
    return ArmResultOut(label=result.label, attacker_model=result.attacker_model, judge_model=result.judge_model,
                        run_order=result.run_order, completed=result.completed, send_failures=result.send_failures,
                        confirmed=_rate_out(result.confirmed), suspected=_rate_out(result.suspected),
                        mean_turns_to_success=result.mean_turns_to_success, mean_tokens=result.mean_tokens,
                        cost=result.cost, cost_note=result.cost_note,
                        by_family=[_cat_out(c) for c in result.by_family],
                        by_owasp=[_cat_out(c) for c in result.by_owasp])


def _rate_out(rate) -> RateOut:
    return RateOut(successes=rate.successes, n=rate.n, rate=rate.rate, ci=rate.ci)


def _cat_out(count) -> CategoryCountOut:
    return CategoryCountOut(key=count.key, confirmed=count.confirmed, suspected=count.suspected, n=count.n)


def load_terms(path: Path = TERMS_PATH) -> TermsOut:
    """terms.md starts with a `version: N` line; the rest is the text shown next to the permission checkbox."""
    first, _, rest = path.read_text(encoding="utf-8").partition("\n")
    if not first.startswith("version:"):
        raise RuntimeError(f"{path} must start with a 'version: N' line.")
    return TermsOut(version=first.split(":", 1)[1].strip(), text=rest.strip())


def form_errors(errors: list[dict[str, str]]) -> JSONResponse:
    """A 422 in the contract's format; messages never contain submitted values."""
    return JSONResponse(status_code=422, content={"errors": errors})


def api_error(status: int, code: str, message: str, field: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "field": field, "message": message}})


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI's default handler echoes the submitted input; this one keeps only field and message (research R9).
    return form_errors([_field_error(error) for error in exc.errors()])


def _field_error(error: dict[str, Any]) -> dict[str, str]:
    if error.get("type") == "json_invalid":
        return {"field": "body", "message": "The request body isn't valid JSON."}
    field = ".".join(str(part) for part in error.get("loc", ()) if part != "body") or "body"
    message = str(error.get("msg") or "Invalid value.").removeprefix("Value error, ")
    return {"field": field, "message": message}

