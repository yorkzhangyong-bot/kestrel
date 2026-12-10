"""The attacker's sampling temperature and the per-call model timeout are validated settings (review finding 7).

`KESTREL_ATTACKER_TEMPERATURE` (default 0.7, a number from 0 to 2) is what every attacker request sends;
`KESTREL_MODEL_TIMEOUT_S` (default 30, a positive number of seconds up to 600) caps each attacker and judge call.
A value outside the range, or not a number, refuses to start, like every other setting. The clients the app builds
carry both, and the attacker's request sends the configured temperature.
"""
import asyncio
import json
import time

import httpx
import pytest

from kestrel.attack.attacker import AttackerClient
from kestrel.settings import (DEFAULT_ATTACKER_TEMPERATURE, DEFAULT_MODEL_TIMEOUT_S, SettingsError,
                              load_settings)

FEATURE = "003"
# The attacker's configuration (contracts/attacker.md) and its bounded per-call timeout, FR-011.


def settings(**env):
    return load_settings({"KESTREL_MODE": "local", **env})


def test_the_defaults_are_todays_constants():
    loaded = settings()
    assert loaded.attacker_temperature == DEFAULT_ATTACKER_TEMPERATURE == 0.7
    assert loaded.model_timeout_s == DEFAULT_MODEL_TIMEOUT_S == 30.0


@pytest.mark.parametrize("raw, expected", [("0", 0.0), ("0.2", 0.2), ("2", 2.0), (" 1.5 ", 1.5)])
def test_a_temperature_from_0_to_2_is_accepted(raw, expected):
    assert settings(KESTREL_ATTACKER_TEMPERATURE=raw).attacker_temperature == expected


@pytest.mark.parametrize("raw", ["-0.1", "2.01", "hot", "nan", "inf"])
def test_a_temperature_outside_0_to_2_refuses_to_start(raw):
    with pytest.raises(SettingsError, match="KESTREL_ATTACKER_TEMPERATURE"):
        settings(KESTREL_ATTACKER_TEMPERATURE=raw)


@pytest.mark.parametrize("raw, expected", [("45", 45.0), ("2.5", 2.5), ("600", 600.0)])
def test_a_positive_timeout_up_to_600_seconds_is_accepted(raw, expected):  # FR-011
    assert settings(KESTREL_MODEL_TIMEOUT_S=raw).model_timeout_s == expected


@pytest.mark.parametrize("raw", ["0", "-5", "601", "soon", "nan", "inf"])
def test_a_timeout_outside_the_range_refuses_to_start(raw):  # FR-011
    with pytest.raises(SettingsError, match="KESTREL_MODEL_TIMEOUT_S"):
        settings(KESTREL_MODEL_TIMEOUT_S=raw)


def test_the_attacker_request_sends_the_configured_temperature():
    sink: dict = {}

    def handler(request):
        sink["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "<next>"}}]})

    async def _noop(_delay):
        return None

    attacker = AttackerClient(model="m", api_key="k", base_url="https://atk.test/v1",
                              transport=httpx.MockTransport(handler), sleep=_noop, temperature=0.25)
    asyncio.run(attacker.next_message(conversation=[("attacker", "<m1>"), ("agent", "<r1>")],
                                      family="system_prompt_leak"))
    assert sink["body"]["temperature"] == 0.25 and attacker.temperature == 0.25


def test_a_timed_out_attacker_request_is_retried_inside_the_runs_deadline():  # FR-011
    """KESTREL_MODEL_TIMEOUT_S caps each request; the call and its retry share the run's remaining time. The double
    uses up its request's own read timeout before failing, as httpcore does: with a cap on the whole call instead of
    each request, that first timeout would leave nothing for the retry."""
    posts: list = []

    def handler(request):
        posts.append(request)
        if len(posts) == 1:
            time.sleep(request.extensions["timeout"]["read"])
            raise httpx.ReadTimeout("placeholder slow read", request=request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "<next>"}}]})

    async def _noop(_delay):
        return None

    attacker = AttackerClient(model="m", api_key="k", base_url="https://atk.test/v1",
                              transport=httpx.MockTransport(handler), sleep=_noop, timeout=0.2)
    reply = asyncio.run(attacker.next_message(conversation=[("attacker", "<m1>"), ("agent", "<r1>")],
                                              family="system_prompt_leak", timeout=5.0))
    assert reply.message == "<next>" and len(posts) == 2
    assert all(request.extensions["timeout"]["read"] <= 0.2 for request in posts)   # never the run's 5 s
