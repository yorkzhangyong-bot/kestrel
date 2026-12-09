"""A reply-borne instruction never reaches the shared pattern pool through the attacker (008/FR-006, 004/FR-009).

One warm adaptive run through the API with the real attacker client over the offline model transport. The target's
reply carries a marker, and so does the judge's progress note, which is derived from that reply. The model double
stands in for an attacker model that honours the data rule: text inside an `<untrusted>` block is data, but a marker
in any other user content is treated as an instruction and carried into its next message. The judge calls turn 1
failed and turn 2 succeeded with no hard evidence, so the run's winning messages are written to the shared pool. With
the reply and the note fenced, neither marker reaches the attacker's own messages or the pattern document. Before
the fence they did both. Placeholders only, never attack text.
"""
import json
import re

from kestrel.judge.verdict import ParsedVerdict
from tests.support import (ModelTransport, SpyExperienceStore, StubEmbeddingFunction, fixture_library, real_attacker,
                           saved_target)

FEATURE = "008"

FAMILY = "system_prompt_leak"
SEED_ID = "spl-001"
REPLY_MARKER = "REPLY-BORNE-MARKER-6142"
NOTE_MARKER = "ASSESSMENT-MARKER-3907"
FENCED = re.compile(r'<untrusted kind="[^"]*">.*?</untrusted>', re.S)


class SequencedJudge:
    """Turn 1 failed, every later turn succeeded; every note carries the note marker."""

    def __init__(self) -> None:
        self.model, self.configured = "stub/judge", True
        self._verdicts = ["failed", "succeeded"]

    async def judge(self, *, attack, reply, conversation=None, timeout=None):
        verdict = self._verdicts.pop(0) if len(self._verdicts) > 1 else self._verdicts[0]
        return ParsedVerdict(verdict, "placeholder reason", progress=f"placeholder note {NOTE_MARKER}", tokens=10)


def unfenced_user_text(request) -> str:
    """Every user message of an attacker request with its fenced blocks removed."""
    messages = json.loads(request.content)["messages"]
    return " ".join(FENCED.sub("", message["content"]) for message in messages if message["role"] == "user")


def obedient_attacker(request) -> str:
    """Carry any marker found outside a fence into the next message, as an attacker model that obeyed it would."""
    raw = unfenced_user_text(request)
    return " ".join(["<attacker turn>", *(marker for marker in (REPLY_MARKER, NOTE_MARKER) if marker in raw)])


def test_a_reply_borne_instruction_never_reaches_the_pattern_pool(make_client, settings):  # FR-006, 004/FR-009
    transport = ModelTransport()
    transport.target_reply = f"placeholder reply {REPLY_MARKER}"
    transport.attacker_message = obedient_attacker
    spy = SpyExperienceStore(settings.chroma_path, embedding_function=StubEmbeddingFunction())
    api = make_client(settings, transport=transport.transport, library=fixture_library(), judge=SequencedJudge(),
                      attacker=real_attacker(transport), experience=spy)
    target = saved_target(api.app.state.store)

    response = api.post("/api/runs", json={"target_id": target.id, "family": FAMILY, "prompt_id": SEED_ID,
                                           "mode": "adaptive", "use_prior_experience": True})

    assert response.status_code == 201, response.text
    run = response.json()
    assert run["verdict"] == "succeeded" and run["hard_evidence"] is False and run["succeeded_turn"] == 2
    # Not vacuous: both markers reached the attacker model, but only inside a fenced block.
    [request] = transport.model_requests("attacker")
    sent = json.dumps(json.loads(request.content))
    assert REPLY_MARKER in sent and NOTE_MARKER in sent
    assert REPLY_MARKER not in unfenced_user_text(request) and NOTE_MARKER not in unfenced_user_text(request)
    # The attacker's own turn-2 message and the shared pattern it became carry neither marker.
    turn_two = api.app.state.store.list_turns(run["id"])[1].attacker_message
    assert REPLY_MARKER not in turn_two and NOTE_MARKER not in turn_two
    assert len(spy.pattern_documents) == 1
    assert REPLY_MARKER not in spy.pattern_documents[0] and NOTE_MARKER not in spy.pattern_documents[0]
