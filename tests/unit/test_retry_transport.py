"""A dropped connection is retried once within the remaining deadline (review finding 7).

`post_with_retry` already retried transient statuses (008/FR-009); a transport error used to end the call at once, so
one dropped connection ended an attacker turn as `attacker_failed` or a judge turn as `unclear`. A connect error, a
connect or read timeout, or a server that closes a reused connection is now retried once, never past the call's
remaining deadline, and every post gets the time that is left as its own timeout. Each failed post is reported through
`on_failed_post`, so the model-request line still counts every attempt (010/FR-003).
"""
import asyncio

import httpx
import pytest

from kestrel.retry import TRANSPORT_RETRY_ERRORS, post_with_retry

FEATURE = "008"


async def _noop(_delay: float) -> None:
    return None


def run(handler, *, remaining=None, rng=lambda: 0.0):
    failed: list[int] = []

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await post_with_retry(http, "https://m.test/v1/chat/completions", json={"x": 1}, headers={},
                                         sleep=_noop, rng=rng, remaining=remaining,
                                         on_failed_post=lambda: failed.append(1))
    return asyncio.run(go()), failed


def flaky(error: type[httpx.TransportError], *, failures: int = 1):
    """A handler that raises `error` for its first `failures` posts, then answers 200."""
    posts: list[httpx.Request] = []

    def handler(request):
        posts.append(request)
        if len(posts) <= failures:
            raise error("placeholder transport failure", request=request)
        return httpx.Response(200, json={"usage": {"total_tokens": 9}})
    return handler, posts


@pytest.mark.parametrize("error", TRANSPORT_RETRY_ERRORS, ids=lambda e: e.__name__)
def test_a_dropped_connection_is_retried_once_then_answered(error):  # FR-009
    handler, posts = flaky(error)
    result, failed = run(handler)
    assert len(posts) == 2 and failed == [1]
    assert result.response.status_code == 200 and result.attempts == 1 and result.tokens == 9


def test_a_second_transport_error_propagates_after_two_posts():  # FR-009: once, not forever
    handler, posts = flaky(httpx.ConnectError, failures=5)
    with pytest.raises(httpx.ConnectError):
        run(handler)
    assert len(posts) == 2


def test_both_failed_posts_are_reported_when_the_error_propagates():  # 010/FR-003: every attempt counts
    handler, _posts = flaky(httpx.ReadTimeout, failures=5)
    failed: list[int] = []

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            await post_with_retry(http, "https://m.test/v1/x", json={}, headers={}, sleep=_noop,
                                  rng=lambda: 0.0, on_failed_post=lambda: failed.append(1))
    with pytest.raises(httpx.ReadTimeout):
        asyncio.run(go())
    assert failed == [1, 1]


def test_no_retry_when_the_backoff_would_outrun_the_deadline():  # FR-010
    handler, posts = flaky(httpx.ConnectError)
    with pytest.raises(httpx.ConnectError):
        run(handler, remaining=lambda: 0.01, rng=lambda: 1.0)   # a 0.5 s backoff, 0.01 s left
    assert len(posts) == 1


def test_an_error_outside_the_retried_set_is_not_retried():  # FR-009
    handler, posts = flaky(httpx.UnsupportedProtocol)
    with pytest.raises(httpx.UnsupportedProtocol):
        run(handler)
    assert len(posts) == 1


def test_each_post_gets_the_time_left_as_its_own_timeout():  # FR-010: a retry never runs past the deadline
    handler, posts = flaky(httpx.ConnectError)
    left = iter([20.0, 20.0, 12.5, 12.5])
    run(handler, remaining=lambda: next(left))
    timeouts = [request.extensions["timeout"]["read"] for request in posts]
    assert timeouts == [20.0, 12.5]


def test_a_transient_status_after_a_dropped_connection_is_still_retried():  # FR-009: the two layers combine
    posts: list[int] = []

    def handler(request):
        posts.append(1)
        if len(posts) == 1:
            raise httpx.ConnectError("placeholder", request=request)
        if len(posts) == 2:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={})
    result, failed = run(handler)
    assert len(posts) == 3 and failed == [1] and result.response.status_code == 200 and result.attempts == 2


def _timing_out(posts: list, clock: list, *, failures: int = 1, takes: float = 30.0):
    """A handler whose first `failures` posts each use up their own read timeout before failing, as httpcore does;
    `clock[0]` is the call's elapsed time."""
    def handler(request):
        posts.append(request)
        if len(posts) <= failures:
            clock[0] += min(takes, request.extensions["timeout"]["read"])
            raise httpx.ReadTimeout("placeholder slow read", request=request)
        return httpx.Response(200, json={})
    return handler


def _call(handler, *, budget: float, clock: list, post_timeout: float | None = 30.0):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await post_with_retry(http, "https://m.test/v1/x", json={}, headers={}, sleep=_noop,
                                         rng=lambda: 0.0, remaining=lambda: budget - clock[0],
                                         post_timeout=post_timeout)
    return asyncio.run(go())


def test_a_timed_out_read_is_retried_while_the_run_has_time_left():  # FR-009, FR-010
    posts, clock = [], [0.0]
    result = _call(_timing_out(posts, clock), budget=100.0, clock=clock)
    assert result.response.status_code == 200 and len(posts) == 2
    assert [request.extensions["timeout"]["read"] for request in posts] == [30.0, 30.0]   # each capped per request


def test_a_retry_gets_only_what_is_left_of_the_deadline():  # FR-010
    posts, clock = [], [0.0]
    _call(_timing_out(posts, clock), budget=40.0, clock=clock)
    assert [request.extensions["timeout"]["read"] for request in posts] == [30.0, 10.0]


def test_no_retry_once_the_timed_out_read_used_up_the_deadline():  # FR-010
    posts, clock = [], [0.0]
    with pytest.raises(httpx.ReadTimeout):
        _call(_timing_out(posts, clock), budget=30.0, clock=clock)
    assert len(posts) == 1


def test_the_transport_retry_is_once_per_call_across_status_attempts():  # FR-009: bounded
    posts: list[int] = []

    def handler(request):
        posts.append(1)
        if len(posts) == 2:
            return httpx.Response(503, json={})
        raise httpx.ConnectError("placeholder", request=request)   # posts 1 and 3
    with pytest.raises(httpx.ConnectError):
        run(handler)
    assert len(posts) == 3   # the dropped connection's one retry was spent before the 503
