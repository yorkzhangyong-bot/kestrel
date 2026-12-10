"""A shared retry for the model HTTP calls: transient statuses, bounded by the run's deadline (FR-013/FR-016).

The attacker and the judge each make one OpenAI-compatible POST per call. A 429 or a 5xx (500/502/503/504) is
usually transient, so ``post_with_retry`` retries up to ``RETRY_ATTEMPTS`` times with exponential backoff and
jitter, honouring a ``Retry-After`` header, but never sleeping past what is left of the run's deadline. The tokens
every attempt reports are summed, so a retry can't hide spend from the run's token budget (R7). A dropped connection
(``TRANSPORT_RETRY_ERRORS``: a connect error or timeout, a read that timed out, a connection that failed or was reset
while sending or receiving, or a server that closed a reused connection) is retried once per call, after a short
backoff, when the deadline still has room for it; any other ``httpx`` transport error, or a second one, propagates
unchanged — both clients already turn that into their own "unreachable" error. Each post is capped by the client's own
per-request timeout (``post_timeout``, KESTREL_MODEL_TIMEOUT_S) and by the time left in the call's deadline, so a read
that timed out can be retried while the deadline has room, and a retry never runs past it. A request that failed after
reaching the provider (a timed-out read, a dropped response) may have been processed and billed; its tokens are never
reported, so such a retry can cost one unaccounted request. Feature 010: the result also counts the attempts and sums
each usage kind the provider reported, for the model-request line; a post that raised is reported through
``on_failed_post`` instead, since it has no response to count.
"""
from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Awaitable, Callable

import httpx

RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
RETRY_ATTEMPTS = 3
# Transport errors worth one more try: the request never reached the provider (connect), or the connection dropped,
# was reset or stalled (a pooled connection the server has closed, a read that timed out). Anything else - a proxy or
# protocol misuse, an unsupported URL - is not retried.
TRANSPORT_RETRY_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.ReadError,
                          httpx.WriteError, httpx.RemoteProtocolError)
TRANSPORT_RETRIES = 1
MIN_POST_TIMEOUT_S = 0.1
BACKOFF_BASE_S = 0.5
BACKOFF_CAP_S = 8.0


@dataclass(frozen=True)
class RetryResult:
    response: httpx.Response
    tokens: int   # summed usage tokens across every attempt, retried ones included (R7)
    # Feature 010 (FR-003): the HTTP posts that returned a response, and each usage kind summed over the attempts that
    # reported it — None when no attempt did (`tokens` keeps its integer budget meaning, 0 when nothing was reported).
    # A post that raised is reported through `post_with_retry`'s `on_failed_post` instead.
    attempts: int = 1
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


USAGE_KINDS = ("prompt_tokens", "completion_tokens", "total_tokens")


@dataclass
class CallTally:
    """One logical model request across a client's own attempts (an empty-content or schema retry, each one a
    `post_with_retry`): HTTP posts made, the last status, and each usage kind summed — what its model-request line
    reports (feature 010, FR-003)."""
    attempts: int = 0
    status: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None

    def add(self, result: RetryResult) -> None:
        self.attempts += result.attempts
        self.status = result.response.status_code
        self.prompt_tokens = _plus(self.prompt_tokens, result.prompt_tokens)
        self.completion_tokens = _plus(self.completion_tokens, result.completion_tokens)
        self.total_tokens = _plus(self.total_tokens, result.total_tokens)

    def failed_to_connect(self) -> None:
        """A post that raised (unreachable, timed out) was still an attempt."""
        self.attempts += 1


def _plus(a: int | None, b: int | None) -> int | None:
    if b is None:
        return a
    return b if a is None else a + b


def _usage(response: httpx.Response) -> dict[str, int]:
    """The usage counts a JSON body reports, by kind; empty when the body is missing, non-JSON, or has no usage."""
    try:
        body = response.json()
    except (ValueError, TypeError):
        return {}
    if not isinstance(body, dict) or not isinstance(body.get("usage"), dict):
        return {}
    counts: dict[str, int] = {}
    for kind in USAGE_KINDS:
        value = body["usage"].get(kind)
        if value is None:
            continue
        try:
            counts[kind] = int(value)
        except (TypeError, ValueError):
            continue
    return counts



def _retry_after_s(response: httpx.Response) -> float | None:
    """The ``Retry-After`` delay in seconds, when given as a number; an HTTP-date form falls back to backoff."""
    raw = response.headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


def _backoff_s(attempt: int, rng: Callable[[], float]) -> float:
    """Exponential backoff with full jitter for a 1-based attempt number."""
    ceiling = min(BACKOFF_CAP_S, BACKOFF_BASE_S * (2 ** (attempt - 1)))
    return rng() * ceiling


async def post_with_retry(http: httpx.AsyncClient, url: str, *, json: dict, headers: dict,
                          attempts: int = RETRY_ATTEMPTS, remaining: Callable[[], float] | None = None,
                          sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                          rng: Callable[[], float] = random.random,
                          on_failed_post: Callable[[], None] | None = None,
                          post_timeout: float | None = None) -> RetryResult:
    """POST ``json`` to ``url``, retrying a transient status up to ``attempts`` times and a dropped connection once.

    Returns the final response — which may still carry an error status, so the caller decides what a non-200
    means — and the tokens summed over every attempt. ``remaining()`` returns the seconds left in the call's
    deadline: each post's timeout is that, capped at ``post_timeout`` when given, and a backoff that would overrun
    it is skipped (we return the transient response, or re-raise the transport error, and let the caller fail) rather
    than blowing the deadline. The one transport retry is shared by every status attempt of this call.
    ``on_failed_post`` is called once for every post that raised, retried or not.
    """
    tokens = 0
    made = 0
    usage: dict[str, int] = {}
    response: httpx.Response | None = None
    transport_retries = [TRANSPORT_RETRIES]   # once per call, across the status attempts below
    for attempt in range(1, attempts + 1):
        response = await _post(http, url, json=json, headers=headers, remaining=remaining, sleep=sleep, rng=rng,
                               on_failed_post=on_failed_post, post_timeout=post_timeout,
                               transport_retries=transport_retries)
        made = attempt
        reported = _usage(response)
        tokens += reported.get("total_tokens", 0)
        for kind, value in reported.items():
            usage[kind] = usage.get(kind, 0) + value
        if response.status_code not in RETRYABLE_STATUSES or attempt == attempts:
            break
        wait = _retry_after_s(response)
        if wait is None:
            wait = _backoff_s(attempt, rng)
        if remaining is not None:
            left = remaining()
            if left <= 0 or wait >= left:
                break
        await sleep(wait)
    assert response is not None  # the loop always runs at least once
    return RetryResult(response=response, tokens=tokens, attempts=made, prompt_tokens=usage.get("prompt_tokens"),
                       completion_tokens=usage.get("completion_tokens"), total_tokens=usage.get("total_tokens"))


def _post_timeout(remaining: Callable[[], float] | None, post_timeout: float | None) -> float | None:
    """One post's timeout: the time left in the call's deadline, capped at the per-request timeout when given."""
    if remaining is None:
        return post_timeout
    left = max(MIN_POST_TIMEOUT_S, remaining())
    return left if post_timeout is None else min(post_timeout, left)


async def _post(http: httpx.AsyncClient, url: str, *, json: dict, headers: dict,
                remaining: Callable[[], float] | None, sleep: Callable[[float], Awaitable[None]],
                rng: Callable[[], float], on_failed_post: Callable[[], None] | None,
                post_timeout: float | None, transport_retries: list[int]) -> httpx.Response:
    """One post; a dropped connection is retried while the call's one transport retry is unused and the deadline
    has room for it."""
    while True:
        timeout = _post_timeout(remaining, post_timeout)
        try:
            if timeout is None:
                return await http.post(url, json=json, headers=headers)
            return await http.post(url, json=json, headers=headers, timeout=timeout)
        except httpx.HTTPError as error:
            if on_failed_post is not None:
                on_failed_post()
            if transport_retries[0] <= 0 or not isinstance(error, TRANSPORT_RETRY_ERRORS):
                raise
            wait = _backoff_s(1, rng)
            if remaining is not None and wait >= remaining():
                raise
            transport_retries[0] -= 1
            await sleep(wait)
