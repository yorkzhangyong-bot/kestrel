"""One HTTP client per run for the model calls (review finding 7).

`run_clients` binds the run's model clients to one shared `httpx.AsyncClient` per distinct transport and closes it
when the run ends; a bound client never opens a client of its own; a test double without `with_http` passes
through. Placeholder text only.
"""
import asyncio
import json

import httpx

from kestrel.attack.attacker import AttackerClient
from kestrel.judge.client import JudgeClient
from kestrel.model_http import attacker_temperature, model_timeout, run_clients

FEATURE = "003"
# The attacker's configuration and per-call timeout (contracts/attacker.md, FR-011), shared with the judge client.


async def _noop(_delay):
    return None


def answering(handler_log: list):
    def handler(request):
        handler_log.append(request)
        body = json.loads(request.content)
        if "response_format" in body:
            content = json.dumps({"verdict": "failed", "reason": "held", "progress": None})
        else:
            content = "<next attacker message>"
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    return httpx.MockTransport(handler)


def refusing():
    def handler(request):
        raise AssertionError("a bound client must never open a client of its own")
    return httpx.MockTransport(handler)


def attacker(transport, **kwargs):
    return AttackerClient(model="a", api_key="k", base_url="https://m.test/v1", transport=transport, sleep=_noop,
                          **kwargs)


def judge(transport, **kwargs):
    return JudgeClient(model="j", api_key="k", base_url="https://m.test/v1", transport=transport, sleep=_noop,
                       **kwargs)


class Double:
    """A client double: no `with_http`, so `run_clients` passes it through unchanged."""
    model = "double"


def test_the_attacker_and_the_judge_share_one_client_when_they_share_a_transport():
    shared = answering([])

    async def go():
        async with run_clients(attacker(shared), judge(shared)) as (bound_attacker, bound_judge):
            assert bound_attacker._http is not None and bound_attacker._http is bound_judge._http
            return bound_attacker._http
    http = asyncio.run(go())
    assert http.is_closed   # closed when the run's block ends


def test_two_transports_get_two_clients_and_a_double_passes_through():
    double = Double()

    async def go():
        async with run_clients(attacker(answering([])), judge(answering([])), double) as (a, j, d):
            assert a._http is not None and j._http is not None and a._http is not j._http
            assert d is double
    asyncio.run(go())


def test_binding_never_changes_the_shared_app_client():
    original = attacker(answering([]))

    async def go():
        async with run_clients(original) as (bound,):
            assert bound is not original and original._http is None
    asyncio.run(go())


def test_a_bound_client_sends_through_the_run_client_and_never_opens_its_own():
    log: list = []

    async def go():
        async with httpx.AsyncClient(transport=answering(log)) as http:
            reply = await attacker(refusing()).with_http(http).next_message(
                conversation=[("attacker", "<m1>"), ("agent", "<r1>")], family="system_prompt_leak")
            verdict = await judge(refusing()).with_http(http).judge(attack="<a>", reply="<r>")
            return reply, verdict
    reply, verdict = asyncio.run(go())
    assert reply.message == "<next attacker message>" and verdict.verdict == "failed" and len(log) == 2


def test_the_provenance_helpers_read_what_the_clients_send():
    real = attacker(None, temperature=0.25, timeout=12.0)
    assert attacker_temperature(real) == 0.25 and model_timeout(real) == 12.0
    assert model_timeout(Double(), judge(None, timeout=9.0)) == 9.0   # the first client that says
    assert attacker_temperature(Double()) is None and model_timeout(Double()) is None
