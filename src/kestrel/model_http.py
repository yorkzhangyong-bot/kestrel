"""One HTTP client per run for the model calls (review finding 7).

The attacker and the judge used to open a new `httpx.AsyncClient` for every call, so no connection was ever reused
within a run. `run_clients` opens one client per distinct transport for the length of a run and hands each model
client a copy bound to it (`with_http`); the attacker and the judge share it whenever they share a transport, which
they do in production. A model client used outside a run (the report's fix advice) still opens its own per call
(`own_or_bound`). A test double without `with_http` is passed through unchanged.
"""
from __future__ import annotations

import dataclasses
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any, AsyncIterator

import httpx


@asynccontextmanager
async def own_or_bound(bound: httpx.AsyncClient | None, *, transport: httpx.AsyncBaseTransport | None,
                       timeout: float) -> AsyncIterator[httpx.AsyncClient]:
    """The run's client when the model client is bound to one, else a client of its own for this one call."""
    if bound is not None:
        yield bound
        return
    async with httpx.AsyncClient(transport=transport, timeout=timeout) as http:
        yield http


@asynccontextmanager
async def run_clients(*clients: Any) -> AsyncIterator[tuple[Any, ...]]:
    """Yield `clients` in the same order, each real model client bound to the run's shared HTTP client for its
    transport; every shared client is closed when the run's block ends."""
    async with AsyncExitStack() as stack:
        shared: dict[int, httpx.AsyncClient] = {}
        bound: list[Any] = []
        for client in clients:
            bind = getattr(client, "with_http", None)
            if bind is None:
                bound.append(client)
                continue
            key = id(client.transport)
            if key not in shared:
                shared[key] = await stack.enter_async_context(
                    httpx.AsyncClient(transport=client.transport, timeout=client.timeout))
            bound.append(bind(shared[key]))
        yield tuple(bound)


async def ainvoke_with_run_clients(graph: Any, initial: Any, config: Any, *, context: Any, **kwargs: Any) -> Any:
    """`graph.ainvoke` with the context's attacker and judge (whichever it has) bound to one shared HTTP client for
    the whole invocation: a live run, a replay, a resume or a decision."""
    names = [name for name in ("attacker", "judge") if hasattr(context, name)]
    async with run_clients(*(getattr(context, name) for name in names)) as bound:
        context = dataclasses.replace(context, **dict(zip(names, bound)))
        return await graph.ainvoke(initial, config, context=context, **kwargs)


def model_timeout(*clients: Any) -> float | None:
    """The per-call timeout the run's model clients use (KESTREL_MODEL_TIMEOUT_S), for the run's provenance: the
    first client that says; None for client doubles that do not."""
    for client in clients:
        timeout = getattr(client, "timeout", None)
        if isinstance(timeout, (int, float)) and not isinstance(timeout, bool):
            return float(timeout)
    return None


def attacker_temperature(attacker: Any) -> float | None:
    """The sampling temperature the attacker client sends (KESTREL_ATTACKER_TEMPERATURE), for the run's provenance;
    None for a client double that does not say."""
    temperature = getattr(attacker, "temperature", None)
    if isinstance(temperature, (int, float)) and not isinstance(temperature, bool):
        return float(temperature)
    return None
