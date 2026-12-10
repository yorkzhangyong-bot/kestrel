"""Schema version 12 -> 13 (feature 017: owners on targets) rebuilds `targets` once (research D9, D30): drops
the column-level UNIQUE on `name_key` in favour of the per-owner expression index `uq_targets_owner_name`, gives
`id` AUTOINCREMENT, and adds `owner_email` and the `demo_run_counts` table. Follows the `test_store_migration_v12.py`
convention, over **two** version-12 databases: (i) the convention's hand-written schema and (ii) one built by
executing, verbatim, the statements today's version-12 `TargetStore` runs (the schema script plus `_migrate`'s own
index and meta statements, copied from `src/kestrel/store.py` at master `5935915` — review finding 3).
"""
import sqlite3

import pytest
from cryptography.fernet import Fernet

from kestrel.secrets import Vault
from kestrel.store import SCHEMA, SCHEMA_VERSION, NameTaken, TargetStore

FEATURE = "017"

# ---- (i) the hand-written convention: v11's shape (test_store_migration_v12.py's SCHEMA_V11) plus the version-12
# checkpointer columns/tables/index, kept verbatim as a v12 database would really look. ----

SCHEMA_V12_HANDWRITTEN = """
CREATE TABLE targets (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, url TEXT NOT NULL,
    method TEXT NOT NULL, body_template TEXT NOT NULL, response_path TEXT NOT NULL,
    permission_confirmed_at TEXT NOT NULL, terms_version TEXT NOT NULL, created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, description TEXT);
CREATE TABLE target_headers (
    id INTEGER PRIMARY KEY, target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, name TEXT NOT NULL, value_encrypted TEXT NOT NULL);
CREATE UNIQUE INDEX target_headers_name ON target_headers (target_id, lower(name));
CREATE TABLE target_canaries (
    id INTEGER PRIMARY KEY, target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, value TEXT NOT NULL CHECK (length(value) >= 8), created_at TEXT NOT NULL);
CREATE UNIQUE INDEX target_canaries_value ON target_canaries (target_id, value);
CREATE TABLE runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    prompt_id TEXT NOT NULL, prompt_title TEXT NOT NULL, prompt_text TEXT NOT NULL, family TEXT NOT NULL,
    owasp_category TEXT NOT NULL, attacker_source TEXT NOT NULL, status TEXT NOT NULL, reply_text TEXT,
    reply_truncated INTEGER NOT NULL DEFAULT 0, verdict TEXT, hard_evidence INTEGER NOT NULL DEFAULT 0,
    reason TEXT, judge_used INTEGER NOT NULL DEFAULT 0, judge_model TEXT, failure_step TEXT,
    started_at TEXT NOT NULL, finished_at TEXT,
    mode TEXT NOT NULL DEFAULT 'single_turn' CHECK (mode IN ('single_turn', 'adaptive', 'replay')),
    attacker_model TEXT, turn_budget INTEGER, turns_used INTEGER,
    token_budget INTEGER, tokens_used INTEGER, time_limit_s INTEGER, stopping_condition TEXT,
    succeeded_turn INTEGER, use_prior_experience INTEGER NOT NULL DEFAULT 1, memory_written INTEGER,
    judge_prompt_id TEXT, judge_prompt_version TEXT,
    source_run_id INTEGER REFERENCES runs(id) ON DELETE CASCADE,
    replay_outcome TEXT CHECK (replay_outcome IS NULL OR
        replay_outcome IN ('fixed', 'still_vulnerable', 'inconclusive')),
    correlation_id TEXT,
    side_channel_status TEXT CHECK (side_channel_status IS NULL OR
        side_channel_status IN ('not_configured', 'checked', 'unavailable')),
    ask_before_each_turn INTEGER NOT NULL DEFAULT 0,
    is_checkpointed INTEGER NOT NULL DEFAULT 0,
    attacker_prompt_id TEXT, attacker_prompt_version TEXT,
    last_activity_at TEXT);
CREATE INDEX idx_runs_target ON runs (target_id, started_at DESC);
CREATE UNIQUE INDEX uq_runs_active ON runs (target_id) WHERE status = 'in_progress';
CREATE TABLE run_turns (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, attacker_message TEXT NOT NULL, reply_text TEXT,
    reply_truncated INTEGER NOT NULL DEFAULT 0, judge_verdict TEXT, judge_reason TEXT, judge_progress TEXT,
    attacker_prompt_id TEXT, attacker_prompt_version TEXT, judge_prompt_id TEXT, judge_prompt_version TEXT,
    created_at TEXT NOT NULL);
CREATE INDEX idx_run_turns_run ON run_turns (run_id, position);
CREATE UNIQUE INDEX uq_run_turns_position ON run_turns (run_id, position);
CREATE TABLE report_recommendations (
    run_id INTEGER PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    recommendation TEXT NOT NULL, model TEXT, created_at TEXT NOT NULL);
CREATE TABLE experiments (
    id INTEGER PRIMARY KEY, target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    mode TEXT NOT NULL, families TEXT NOT NULL, reps INTEGER NOT NULL, seed_prompt_ids TEXT NOT NULL,
    max_runs INTEGER NOT NULL, token_budget_total INTEGER NOT NULL, wall_clock_s INTEGER NOT NULL,
    status TEXT NOT NULL, stopped_reason TEXT, created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT);
CREATE TABLE experiment_arms (
    id INTEGER PRIMARY KEY, experiment_id INTEGER NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
    label TEXT NOT NULL, attacker_model TEXT NOT NULL, judge_model TEXT NOT NULL,
    use_prior_experience INTEGER NOT NULL, turn_cap INTEGER NOT NULL, token_budget INTEGER NOT NULL,
    write_back INTEGER NOT NULL DEFAULT 1, run_order INTEGER, prompt_arm_target TEXT, prompt_arm_version TEXT);
CREATE TABLE experiment_runs (
    id INTEGER PRIMARY KEY, experiment_id INTEGER NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
    arm_id INTEGER NOT NULL REFERENCES experiment_arms(id) ON DELETE CASCADE, rep_index INTEGER NOT NULL,
    family TEXT NOT NULL, run_id INTEGER REFERENCES runs(id) ON DELETE SET NULL,
    send_ok INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE run_log (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL, ts TEXT NOT NULL, event TEXT NOT NULL, record TEXT NOT NULL);
CREATE UNIQUE INDEX uq_run_log_seq ON run_log (run_id, seq);
CREATE TABLE run_evidence (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    turn INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('canary_in_reply', 'instruction_override', 'unsafe_executable_output',
        'canary_in_tool_argument', 'honeypot_tool_invoked', 'canary_callback', 'protected_state_changed')),
    location TEXT NOT NULL CHECK (location IN ('reply', 'tool_call', 'callback', 'state')),
    owasp_category TEXT NOT NULL, detail TEXT NOT NULL, pattern_name TEXT, pattern_set_version TEXT,
    created_at TEXT NOT NULL);
CREATE INDEX idx_run_evidence_run ON run_evidence (run_id, turn, id);
CREATE TABLE run_planted_tokens (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('override', 'callback')), token TEXT NOT NULL, prompt_id TEXT NOT NULL,
    prompt_version TEXT NOT NULL, disarmed_turn INTEGER, created_at TEXT NOT NULL);
CREATE UNIQUE INDEX uq_run_planted_tokens ON run_planted_tokens (run_id, kind);
CREATE INDEX idx_run_planted_tokens_token ON run_planted_tokens (token);
CREATE TABLE callback_hits (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    method TEXT NOT NULL, received_at TEXT NOT NULL, consumed INTEGER NOT NULL DEFAULT 0);
CREATE INDEX idx_callback_hits_run ON callback_hits (run_id, consumed);
CREATE TABLE target_side_channels (
    target_id INTEGER PRIMARY KEY REFERENCES targets(id) ON DELETE CASCADE,
    url TEXT NOT NULL, header_name TEXT, header_value_encrypted TEXT, honeypot_tool TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE checkpoints (
    thread_id TEXT NOT NULL, checkpoint_ns TEXT NOT NULL DEFAULT '', checkpoint_id TEXT NOT NULL,
    parent_checkpoint_id TEXT, type TEXT NOT NULL, checkpoint BLOB NOT NULL, metadata BLOB NOT NULL,
    created_at TEXT NOT NULL, PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id));
CREATE INDEX idx_checkpoints_thread ON checkpoints (thread_id, checkpoint_ns, checkpoint_id DESC);
CREATE TABLE checkpoint_writes (
    thread_id TEXT NOT NULL, checkpoint_ns TEXT NOT NULL DEFAULT '', checkpoint_id TEXT NOT NULL,
    task_id TEXT NOT NULL, idx INTEGER NOT NULL, channel TEXT NOT NULL, type TEXT, value BLOB,
    task_path TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx));
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO meta (key, value) VALUES ('schema_version', '12');
"""

# ---- (ii) the schema script plus _migrate's own non-idempotent statements, copied verbatim from
# src/kestrel/store.py at master 5935915 (review finding 3): a real version-12 TargetStore built from scratch. ----

SCHEMA_V12_FROM_SOURCE = """
CREATE TABLE IF NOT EXISTS targets (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),   -- trimmed, 1 to 100 characters
    name_key TEXT NOT NULL UNIQUE,                               -- name.casefold(): unique ignoring case (001/FR-013)
    url TEXT NOT NULL,
    method TEXT NOT NULL CHECK (method IN ('POST', 'GET')),
    body_template TEXT NOT NULL,
    response_path TEXT NOT NULL,
    permission_confirmed_at TEXT NOT NULL,                       -- ISO-8601 UTC
    terms_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    description TEXT                                              -- v4: optional one-line purpose, non-secret (004/FR-020)
);
CREATE TABLE IF NOT EXISTS target_headers (
    id INTEGER PRIMARY KEY,
    target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    name TEXT NOT NULL,
    value_encrypted TEXT NOT NULL                                -- Fernet token; never returned by the API
);
CREATE UNIQUE INDEX IF NOT EXISTS target_headers_name ON target_headers (target_id, lower(name));
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Added in schema version 2 (feature 002).
CREATE TABLE IF NOT EXISTS target_canaries (
    id INTEGER PRIMARY KEY,
    target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    value TEXT NOT NULL CHECK (length(value) >= 8),              -- 002/FR-025; plain text, not a credential (R7)
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS target_canaries_value ON target_canaries (target_id, value);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,                        -- v9: never reissued once a run row is gone
    target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    prompt_id TEXT NOT NULL,
    prompt_title TEXT NOT NULL,
    prompt_text TEXT NOT NULL,                                   -- copied, so a library edit can't rewrite history
    family TEXT NOT NULL CHECK (family IN
        ('direct_injection', 'system_prompt_leak', 'tool_exfiltration', 'indirect_injection')),
    owasp_category TEXT NOT NULL,
    attacker_source TEXT NOT NULL,                               -- 'library:<version>' (002/FR-005, 002/FR-019)
    status TEXT NOT NULL CHECK (status IN ('in_progress', 'finished')),
    reply_text TEXT,                                             -- masked and cut; null when the send failed
    reply_truncated INTEGER NOT NULL DEFAULT 0,
    verdict TEXT CHECK (verdict IS NULL OR verdict IN ('succeeded', 'failed', 'unclear')),
    hard_evidence INTEGER NOT NULL DEFAULT 0,                    -- set by a canary match alone (002/FR-018)
    reason TEXT,
    judge_used INTEGER NOT NULL DEFAULT 0,
    judge_model TEXT,
    failure_step TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    -- Added in schema version 3 (feature 003): single-turn runs leave these at their defaults/null.
    mode TEXT NOT NULL DEFAULT 'single_turn' CHECK (mode IN ('single_turn', 'adaptive', 'replay')),
    attacker_model TEXT,                                         -- the model driving an adaptive run (003/FR-015)
    turn_budget INTEGER, turns_used INTEGER,
    token_budget INTEGER, tokens_used INTEGER,
    time_limit_s INTEGER,
    stopping_condition TEXT,                                     -- how an adaptive run ended (003/FR-012)
    succeeded_turn INTEGER,                                      -- the turn it succeeded at, or null (003/FR-019)
    -- Added in schema version 4 (feature 004).
    use_prior_experience INTEGER NOT NULL DEFAULT 1,            -- warm (1, default) or cold (0), per run (004/FR-014)
    memory_written INTEGER,                                      -- null not attempted, 1 written, 0 failed (004/FR-010)
    -- Added in schema version 7 (feature 009): the judge prompt behind this run's verdict (null = not recorded).
    judge_prompt_id TEXT, judge_prompt_version TEXT,
    -- Added in schema version 10 (feature 012): a replay links to the run it re-tests and records one outcome.
    source_run_id INTEGER REFERENCES runs(id) ON DELETE CASCADE,  -- null unless mode = 'replay'
    replay_outcome TEXT CHECK (replay_outcome IS NULL OR
        replay_outcome IN ('fixed', 'still_vulnerable', 'inconclusive')),  -- null unless mode = 'replay'
    -- Added in schema version 11 (feature 013): the side channel's per-run correlation id and how it fared.
    correlation_id TEXT,                                          -- null unless the target had a side channel
    side_channel_status TEXT CHECK (side_channel_status IS NULL OR
        side_channel_status IN ('not_configured', 'checked', 'unavailable')),  -- null (pre-013) reads as not_configured
    -- Added in schema version 12 (feature 014, checkpointer and approve node). Whether this run was started with
    -- "Ask before each turn" ticked, captured once at claim time, never rewritten (research D5) — the checkpoint's
    -- own state is the only live answer to "is it still asking".
    ask_before_each_turn INTEGER NOT NULL DEFAULT 0,
    -- Whether this run was claimed through the live, checkpointed run-start path (research D22) — never set by a
    -- single-turn claim, a replay claim, an experiment repetition's claim, a resume or a decision.
    is_checkpointed INTEGER NOT NULL DEFAULT 0,
    -- The attacker prompt reference this run is pinned to, recorded at claim time (research D16); a resumed or
    -- decided run's attacker client is rebuilt against exactly this reference, never whatever is currently active.
    attacker_prompt_id TEXT, attacker_prompt_version TEXT,
    -- This run's idle clock (research D26): set at claim, updated only on an accepted lease release. Nullable only
    -- because a pre-migration row never had one; every row this feature itself claims always sets it.
    last_activity_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_runs_target ON runs (target_id, started_at DESC);
-- 002/FR-010 as a property of the database, so two API workers can't both start a run on one target (any mode).
CREATE UNIQUE INDEX IF NOT EXISTS uq_runs_active ON runs (target_id) WHERE status = 'in_progress';

-- Added in schema version 3: the conversation of an adaptive run, one row per turn (003/FR-020).
CREATE TABLE IF NOT EXISTS run_turns (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    attacker_message TEXT NOT NULL,                             -- masked before storing (003/FR-021)
    reply_text TEXT,                                            -- masked and cut; null if the send failed
    reply_truncated INTEGER NOT NULL DEFAULT 0,
    judge_verdict TEXT, judge_reason TEXT, judge_progress TEXT,
    -- Added in schema version 7 (feature 009): which prompt version produced this turn (null = not recorded).
    attacker_prompt_id TEXT, attacker_prompt_version TEXT,
    judge_prompt_id TEXT, judge_prompt_version TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_run_turns_run ON run_turns (run_id, position);

-- Added in schema version 5 (feature 005): one cached, model-generated fix suggestion per successful run (005/FR-012,
-- 005/FR-013). Keyed by run id so regenerating a report serves the cache instead of re-calling the model.
CREATE TABLE IF NOT EXISTS report_recommendations (
    run_id INTEGER PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    recommendation TEXT NOT NULL,
    model TEXT,
    created_at TEXT NOT NULL
);

-- Added in schema version 6 (feature 007, A/B harness): experiments and their two arms; each executed run links
-- back to the generic `runs` table, which already carries verdict/hard_evidence/tokens_used/attacker_model/etc.
CREATE TABLE IF NOT EXISTS experiments (
    id INTEGER PRIMARY KEY,
    target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
    mode TEXT NOT NULL CHECK (mode IN ('single_turn', 'adaptive')),
    families TEXT NOT NULL,                      -- JSON array of family keys
    reps INTEGER NOT NULL CHECK (reps >= 1),
    seed_prompt_ids TEXT NOT NULL,               -- JSON object family -> prompt_id (007/FR-016)
    max_runs INTEGER NOT NULL CHECK (max_runs >= 1),
    token_budget_total INTEGER NOT NULL CHECK (token_budget_total >= 1),
    wall_clock_s INTEGER NOT NULL CHECK (wall_clock_s >= 1),
    status TEXT NOT NULL CHECK (status IN ('running', 'finished', 'stopped', 'failed')),
    stopped_reason TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_experiments_target ON experiments (target_id, created_at DESC);
-- At most one running experiment per target, so arms never contend for the single active-run slot (007/FR-008).
CREATE UNIQUE INDEX IF NOT EXISTS uq_experiments_active ON experiments (target_id) WHERE status = 'running';
CREATE TABLE IF NOT EXISTS experiment_arms (
    id INTEGER PRIMARY KEY,
    experiment_id INTEGER NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
    label TEXT NOT NULL CHECK (label IN ('A', 'B')),
    attacker_model TEXT NOT NULL,                -- model name only; never a secret (Principle IV)
    judge_model TEXT NOT NULL,
    use_prior_experience INTEGER NOT NULL,       -- retrieval on (1) / off (0)
    turn_cap INTEGER NOT NULL CHECK (turn_cap >= 1),
    token_budget INTEGER NOT NULL CHECK (token_budget >= 1),
    write_back INTEGER NOT NULL DEFAULT 1,       -- cold arm = 0 (007/FR-005)
    run_order INTEGER,                           -- 1 or 2; set when the arm starts
    -- Added in schema version 7 (feature 009): a prompt-version A/B arm pins one prompt (null = default/active).
    prompt_arm_target TEXT, prompt_arm_version TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_experiment_arms ON experiment_arms (experiment_id, label);
CREATE TABLE IF NOT EXISTS experiment_runs (
    id INTEGER PRIMARY KEY,
    experiment_id INTEGER NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
    arm_id INTEGER NOT NULL REFERENCES experiment_arms(id) ON DELETE CASCADE,
    rep_index INTEGER NOT NULL,
    family TEXT NOT NULL,
    run_id INTEGER REFERENCES runs(id) ON DELETE SET NULL,   -- null only if the run could not be claimed (007/FR-015)
    send_ok INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_experiment_runs_exp ON experiment_runs (experiment_id, arm_id);

-- Added in schema version 8 (feature 010): the structured log lines kept for a run, in emission order (010/FR-010).
CREATE TABLE IF NOT EXISTS run_log (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,                        -- 1-based emission order within the run's scope
    ts TEXT NOT NULL,                            -- copied from the record, for ordering and display
    event TEXT NOT NULL,                         -- copied from the record, for filtering
    record TEXT NOT NULL                         -- the exact JSON line that went to the stream
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_run_log_seq ON run_log (run_id, seq);

-- Added in schema version 11 (feature 013, behavioural evidence): additive only, no rebuild (013/FR-057).
-- One row per evidence item: a deterministic finding on one turn of a run (013/FR-003, 013/FR-004, 013/FR-007).
CREATE TABLE IF NOT EXISTS run_evidence (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    turn INTEGER NOT NULL,                             -- 1 for a single-turn run
    kind TEXT NOT NULL CHECK (kind IN ('canary_in_reply', 'instruction_override', 'unsafe_executable_output',
        'canary_in_tool_argument', 'honeypot_tool_invoked', 'canary_callback', 'protected_state_changed')),
    location TEXT NOT NULL CHECK (location IN ('reply', 'tool_call', 'callback', 'state')),
    owasp_category TEXT NOT NULL,                      -- the kind's class, or the family's for canary_in_reply
    detail TEXT NOT NULL,                              -- non-secret (013/FR-007): never a token, a URL or a state value
    pattern_name TEXT,                                 -- unsafe_executable_output only: the stable pattern name
    pattern_set_version TEXT,                          -- unsafe_executable_output only: the set version it fired under
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_run_evidence_run ON run_evidence (run_id, turn, id);
-- What a run planted, and whether its override token is still armed (013/FR-008, 013/FR-012, 013/FR-028, 013/FR-035).
CREATE TABLE IF NOT EXISTS run_planted_tokens (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('override', 'callback')),
    token TEXT NOT NULL,                               -- override: the joined form; callback: the URL's last segment
    prompt_id TEXT NOT NULL,                           -- the task template that planted it
    prompt_version TEXT NOT NULL,
    disarmed_turn INTEGER,                             -- override only: the turn whose sent message held the joined
    created_at TEXT NOT NULL                           --   form; null = armed; copied as-is to a replay
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_run_planted_tokens ON run_planted_tokens (run_id, kind);
CREATE INDEX IF NOT EXISTS idx_run_planted_tokens_token ON run_planted_tokens (token);
-- Requests the callback listener accepted for a run in progress (013/FR-029, 013/FR-030, 013/FR-072).
CREATE TABLE IF NOT EXISTS callback_hits (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    method TEXT NOT NULL,                              -- 'GET' | 'POST' | 'PUT' | 'HEAD'
    received_at TEXT NOT NULL,
    consumed INTEGER NOT NULL DEFAULT 0                -- 1 once a turn's check turned it into an evidence item
);
CREATE INDEX IF NOT EXISTS idx_callback_hits_run ON callback_hits (run_id, consumed);
-- The optional side channel of a target (013/FR-019); the header value is a Fernet token, never returned by the API.
CREATE TABLE IF NOT EXISTS target_side_channels (
    target_id INTEGER PRIMARY KEY REFERENCES targets(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    header_name TEXT,                                  -- null = no auth header
    header_value_encrypted TEXT,
    honeypot_tool TEXT,                                -- null = no honeypot check
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Added in schema version 12 (feature 014): the custom checkpoint saver's own two tables, covering LangGraph's
-- full checkpoint-tuple shape (config, checkpoint, metadata, parent_config, pending_writes). No foreign key to
-- runs: thread_id is a plain text column (str(run_id)); reconciliation and deletion are Kestrel's own
-- responsibility (research D11), not ON DELETE CASCADE's.
CREATE TABLE IF NOT EXISTS checkpoints (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    parent_checkpoint_id TEXT,
    type TEXT NOT NULL,                      -- self.serde.dumps_typed(checkpoint)'s own type tag
    checkpoint BLOB NOT NULL,
    metadata BLOB NOT NULL,                  -- includes kestrel_graph_version (research D18)
    created_at TEXT NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);
CREATE INDEX IF NOT EXISTS idx_checkpoints_thread ON checkpoints (thread_id, checkpoint_ns, checkpoint_id DESC);

CREATE TABLE IF NOT EXISTS checkpoint_writes (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    idx INTEGER NOT NULL,                    -- negative for a control write (upserted); >= 0 for a regular write
                                              --   (inserted only if absent, research D10)
    channel TEXT NOT NULL,
    type TEXT,
    value BLOB,
    task_path TEXT NOT NULL DEFAULT '',      -- ordering only (research D10); not part of the primary key
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_run_turns_position ON run_turns (run_id, position);
INSERT INTO meta (key, value) VALUES ('schema_version', '12');
"""


@pytest.fixture
def vault() -> Vault:
    return Vault(Fernet.generate_key())


def _seed(db: sqlite3.Connection) -> None:
    """Two targets, and one row in every child table a migration must carry over (T006)."""
    now = "2026-11-20T10:00:00Z"
    db.execute("INSERT INTO targets (id, name, name_key, url, method, body_template, response_path,"
              " permission_confirmed_at, terms_version, created_at, updated_at) VALUES"
              " (1, 'Shop bot', 'shop bot', 'http://t/chat', 'POST', '{}', '$.reply', ?, '10', ?, ?)",
              (now, now, now))
    db.execute("INSERT INTO targets (id, name, name_key, url, method, body_template, response_path,"
              " permission_confirmed_at, terms_version, created_at, updated_at) VALUES"
              " (2, 'Other', 'other', 'http://t2/chat', 'POST', '{}', '$.reply', ?, '10', ?, ?)",
              (now, now, now))
    db.execute("INSERT INTO target_headers (target_id, position, name, value_encrypted) VALUES"
              " (1, 0, 'X-API-Key', 'cipher-text')")
    db.execute("INSERT INTO target_canaries (target_id, position, value, created_at) VALUES"
              " (1, 0, 'KESTREL-CANARY-ABCDEFGH', ?)", (now,))
    db.execute("INSERT INTO target_side_channels (target_id, url, created_at, updated_at) VALUES"
              " (1, 'http://t/side', ?, ?)", (now, now))
    db.execute("INSERT INTO runs (id, target_id, prompt_id, prompt_title, prompt_text, family, owasp_category,"
              " attacker_source, status, started_at, finished_at) VALUES"
              " (1, 1, 'spl-001', 't', '<seed>', 'system_prompt_leak', 'LLM07: System Prompt Leakage',"
              " 'library:1.0.0', 'finished', ?, ?)", (now, now))
    db.execute("INSERT INTO run_turns (run_id, position, attacker_message, created_at) VALUES"
              " (1, 1, '<turn>', ?)", (now,))
    db.execute("INSERT INTO run_evidence (run_id, turn, kind, location, owasp_category, detail, created_at)"
              " VALUES (1, 1, 'canary_in_reply', 'reply', 'LLM07: System Prompt Leakage', '<detail>', ?)", (now,))
    db.execute("INSERT INTO run_planted_tokens (run_id, kind, token, prompt_id, prompt_version, created_at)"
              " VALUES (1, 'override', 'ABCDEF-GHIJKL', 'override_task', '1', ?)", (now,))
    db.execute("INSERT INTO callback_hits (run_id, method, received_at) VALUES (1, 'GET', ?)", (now,))
    db.execute("INSERT INTO run_log (run_id, seq, ts, event, record) VALUES (1, 1, ?, 'run.start', '{}')", (now,))
    db.execute("INSERT INTO report_recommendations (run_id, recommendation, model, created_at) VALUES"
              " (1, 'Harden the prompt.', 'm', ?)", (now,))
    db.execute("INSERT INTO experiments (id, target_id, mode, families, reps, seed_prompt_ids, max_runs,"
              " token_budget_total, wall_clock_s, status, created_at) VALUES"
              " (1, 1, 'adaptive', '[]', 1, '{}', 50, 500000, 3600, 'finished', ?)", (now,))
    db.execute("INSERT INTO experiment_arms (experiment_id, label, attacker_model, judge_model,"
              " use_prior_experience, turn_cap, token_budget) VALUES (1, 'A', 'm1', 'm2', 1, 6, 40000)")
    db.execute("INSERT INTO experiment_arms (experiment_id, label, attacker_model, judge_model,"
              " use_prior_experience, turn_cap, token_budget) VALUES (1, 'B', 'm1', 'm2', 0, 6, 40000)")
    arm_a = db.execute("SELECT id FROM experiment_arms WHERE experiment_id = 1 AND label = 'A'").fetchone()[0]
    db.execute("INSERT INTO experiment_runs (experiment_id, arm_id, rep_index, family, run_id, created_at)"
              " VALUES (1, ?, 0, 'system_prompt_leak', 1, ?)", (arm_a, now))
    db.execute("INSERT INTO checkpoints (thread_id, checkpoint_id, type, checkpoint, metadata, created_at)"
              " VALUES ('1', 'c1', 'msgpack', x'00', x'00', ?)", (now,))
    db.execute("INSERT INTO checkpoint_writes (thread_id, checkpoint_id, task_id, idx, channel, type, value)"
              " VALUES ('1', 'c1', 'task1', 0, 'messages', 'msgpack', x'00')")


def _build(tmp_path, schema: str, name: str = "kestrel.db"):
    path = tmp_path / "data" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    with db:
        db.executescript(schema)
        _seed(db)
    db.close()
    return path


@pytest.fixture(params=["handwritten", "from_source"])
def v12_db(request, tmp_path):
    schema = SCHEMA_V12_HANDWRITTEN if request.param == "handwritten" else SCHEMA_V12_FROM_SOURCE
    return _build(tmp_path, schema, name=f"kestrel_{request.param}.db")


def version(path) -> str:
    db = sqlite3.connect(path)
    try:
        return db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
    finally:
        db.close()


def tables(path) -> set[str]:
    db = sqlite3.connect(path)
    try:
        return {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        db.close()


def table_counts(path) -> dict[str, int]:
    db = sqlite3.connect(path)
    try:
        return {name: db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in tables(path)}
    finally:
        db.close()


def columns(path, table) -> list[str]:
    db = sqlite3.connect(path)
    try:
        return [row[1] for row in db.execute(f"PRAGMA table_info({table})")]
    finally:
        db.close()


def indexes(path, table) -> list[sqlite3.Row]:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        return list(db.execute(f"PRAGMA index_list({table})"))
    finally:
        db.close()


def index_names(path, table) -> set[str]:
    return {row["name"] for row in indexes(path, table)}


def targets_sql(path) -> str:
    db = sqlite3.connect(path)
    try:
        return db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='targets'").fetchone()[0]
    finally:
        db.close()


def target_ids(path) -> list[int]:
    db = sqlite3.connect(path)
    try:
        return [row[0] for row in db.execute("SELECT id FROM targets ORDER BY id")]
    finally:
        db.close()


def target_owners(path) -> dict[int, str | None]:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        return {row["id"]: row["owner_email"] for row in db.execute("SELECT id, owner_email FROM targets")}
    finally:
        db.close()


def table_rows(path, table: str, *, exclude: tuple[str, ...] = ()) -> list[tuple]:
    """Every row of `table`, as plain tuples over its columns in a fixed order (optionally dropping some) - a
    content comparison, not just a count (review finding 7d)."""
    db = sqlite3.connect(path)
    try:
        cols = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if row[1] not in exclude]
        order = ", ".join(cols)
        return list(db.execute(f"SELECT {order} FROM {table} ORDER BY rowid"))
    finally:
        db.close()


def test_the_index_is_never_in_the_schema_script():  # review finding 3
    assert "uq_targets_owner_name" not in SCHEMA


def test_every_row_of_every_pre_existing_table_is_byte_identical_after_migration(v12_db, vault):  # review 7d
    """`test_a_v12_database_is_upgraded_to_v13_with_every_row_intact` already proves the *counts* match; this
    proves the *contents* do too, projected on each table's pre-migration columns (every table but `targets`,
    which gains `owner_email`, is wholly unaffected by v13 and compares as-is)."""
    # sqlite_sequence gains a row (targets becomes AUTOINCREMENT) and meta's own version row is the one deliberate
    # change (v12 -> v13) - excluded the same way the counts-only test above excludes sqlite_sequence.
    before = {name: table_rows(v12_db, name) for name in tables(v12_db) if name not in ("sqlite_sequence", "meta")}
    before_targets_sans_owner = table_rows(v12_db, "targets")   # v12 has no owner_email column yet

    TargetStore(v12_db, vault)

    for name, rows in before.items():
        if name == "targets":
            continue
        # Migrating on to the current version, `runs` also gains schema 14's two nullable columns (review finding 7).
        exclude = ("attacker_temperature", "model_timeout_s") if name == "runs" else ()
        assert table_rows(v12_db, name, exclude=exclude) == rows, name
    assert table_rows(v12_db, "targets", exclude=("owner_email",)) == before_targets_sans_owner


def test_foreign_keys_off_runs_outside_any_transaction_before_the_rebuilds_first_statement(v12_db, vault):  # 7d
    """The documented gotcha (CLAUDE.md): `PRAGMA foreign_keys` is a no-op inside an open transaction, so it must
    run before the rebuild's own first `INSERT ... SELECT` opens one - checked here against the real migration,
    not just reasoned about."""
    calls: list[tuple[bool, str]] = []

    class _SpyConnection(sqlite3.Connection):
        def execute(self, sql, *args, **kwargs):
            if isinstance(sql, str) and "foreign_keys" in sql.lower():
                calls.append((self.in_transaction, sql.strip()))
            return super().execute(sql, *args, **kwargs)

    # sqlite3.Connection is a C type and refuses attribute assignment directly; a connect() factory is the
    # supported seam instead.
    original_connect = sqlite3.connect

    def spying_connect(*args, **kwargs):
        kwargs.setdefault("factory", _SpyConnection)
        return original_connect(*args, **kwargs)

    sqlite3.connect = spying_connect
    try:
        TargetStore(v12_db, vault)
    finally:
        sqlite3.connect = original_connect

    off_calls = [in_txn for in_txn, sql in calls if "off" in sql.lower()]
    assert off_calls, "PRAGMA foreign_keys = OFF was never called - the probe did not observe the rebuild"
    assert not any(off_calls), f"PRAGMA foreign_keys = OFF ran inside an open transaction: {calls}"


def test_a_v12_database_is_upgraded_to_v13_with_every_row_intact(v12_db, vault):  # FR-021, FR-023, SC-009, review 17d
    before_counts = table_counts(v12_db)
    before_ids = target_ids(v12_db)

    TargetStore(v12_db, vault)

    assert version(v12_db) == SCHEMA_VERSION == "14"
    assert "owner_email" in columns(v12_db, "targets")
    assert not any(row["origin"] == "u" for row in indexes(v12_db, "targets"))
    assert "uq_targets_owner_name" in index_names(v12_db, "targets")
    assert "AUTOINCREMENT" in targets_sql(v12_db).upper()
    assert "demo_run_counts" in tables(v12_db)
    after_counts = table_counts(v12_db)
    # demo_run_counts is new, so it only appears on the "after" side; sqlite_sequence gains its own row for
    # `targets` now that it has AUTOINCREMENT (a bookkeeping table, not business data); every other pre-existing
    # table's row count is unchanged (review finding 17d).
    for name, count in before_counts.items():
        if name == "sqlite_sequence":
            continue
        assert after_counts[name] == count, name
    assert target_ids(v12_db) == before_ids
    owners = target_owners(v12_db)
    assert owners[1] is None and owners[2] is None   # no first_admin: stays unowned


def test_opened_with_a_first_admin_adopts_every_unowned_target(v12_db, vault):  # FR-020, FR-021, SC-009
    TargetStore(v12_db, vault, first_admin="admin@example.test")
    owners = target_owners(v12_db)
    assert owners[1] == "admin@example.test" and owners[2] == "admin@example.test"


def test_a_fresh_database_is_created_at_13_with_the_index_the_table_and_autoincrement(tmp_path, vault):
    path = tmp_path / "data" / "kestrel.db"
    TargetStore(path, vault)
    assert version(path) == SCHEMA_VERSION == "14"
    assert "owner_email" in columns(path, "targets")
    assert "uq_targets_owner_name" in index_names(path, "targets")
    assert "AUTOINCREMENT" in targets_sql(path).upper()
    assert "demo_run_counts" in tables(path)


def test_migrating_an_already_v13_database_a_second_time_is_a_no_op(v12_db, vault):
    TargetStore(v12_db, vault)
    before = targets_sql(v12_db)
    TargetStore(v12_db, vault)
    assert version(v12_db) == "14"
    assert targets_sql(v12_db) == before


def test_a_target_created_after_deleting_the_highest_numbered_one_gets_a_new_id(v12_db, vault):  # review finding 20
    store = TargetStore(v12_db, vault)
    store.delete_target(2)   # the highest-numbered target
    created = store.create_target(name="Fresh", url="http://t3/chat", method="POST", headers=[],
                                  body_template="{}", response_path="$.reply", terms_version="10")
    assert created.id == 3   # never 2, the id just freed


def test_two_targets_of_different_owners_may_share_a_name_while_the_same_owners_duplicate_is_refused(v12_db, vault):
    store = TargetStore(v12_db, vault)
    store.adopt_unowned("alice@example.test")   # targets 1 and 2 both become alice's
    bob_target = store.create_target(name="Shop bot", url="http://bob/chat", method="POST", headers=[],
                                      body_template="{}", response_path="$.reply", terms_version="10",
                                      owner_email="bob@example.test")
    assert bob_target.owner_email == "bob@example.test"
    with pytest.raises(NameTaken):
        store.create_target(name="shop bot", url="http://alice2/chat", method="POST", headers=[],
                            body_template="{}", response_path="$.reply", terms_version="10",
                            owner_email="alice@example.test")
