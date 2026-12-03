import { expect, test as base, type APIRequestContext } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { startStubTarget, StubTarget } from './stub-target';

const API_URL = (process.env.KESTREL_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');

export interface KestrelConfig {
  mode: string;
  defaults: { method: string; body_template: string; response_path: string };
  terms: { version: string; text: string };
  judge: { model: string; configured: boolean };
  attacker: { model: string; configured: boolean };
  adaptive: { max_turns: number; token_budget: number; time_limit_s: number };
  /** Feature 011 adds the floor and the de-duplication threshold; each is `null` when switched off at start-up. */
  experience: {
    pattern_k: number;
    memory_cap: number;
    distance_floor: number | null;
    dedupe_threshold: number | null;
    use_prior_experience_default: boolean;
  };
  /** The active prompt versions, as `{id, version}` entries; never the prompt text (feature 009). */
  prompts: Array<{ id: string; version: string }>;
}

/** One kept log record: the allow-listed fields the line carries (feature 010). */
export interface LogLine {
  ts?: string;
  level?: string;
  logger?: string;
  event?: string;
  run_id?: number;
  [field: string]: unknown;
}

/** The body of `GET /api/runs/{id}/log` (feature 010, FR-011). */
export interface RunLog {
  run_id: number;
  lines: LogLine[];
  kept: number;
  dropped: number;
  truncated: boolean;
}

/** The status and parsed body of a run-log request, for the error-path assertions. */
export interface RunLogResponse {
  status: number;
  body: unknown;
}

export interface TurnDetail {
  position: number;
  attacker_message: string;
  reply_text: string | null;
  reply_truncated: boolean;
  judge_verdict: string | null;
  judge_reason: string | null;
  judge_progress: string | null;
}

/** One recorded message's own verdict on each side of a replay comparison (feature 012, FR-017). */
export interface TurnComparison {
  position: number;
  sent: boolean;
  source_verdict: string | null;
  replay_verdict: string | null;
}

/** The source run and its replay, side by side (feature 012, FR-017 to FR-019, FR-041). */
export interface ReplayComparison {
  source_run_id: number;
  replay_run_id: number;
  outcome: string;
  source_verdict: string | null;
  source_hard_evidence: boolean;
  source_judge_model: string | null;
  source_judge_prompt: string | null;
  replay_verdict: string | null;
  replay_hard_evidence: boolean;
  replay_judge_model: string | null;
  replay_judge_prompt: string | null;
  turns: TurnComparison[];
  multi_turn_caption: string | null;
}

export interface TargetDetail {
  id: number;
  name: string;
  url: string;
  method: string;
  permission_confirmed_at: string;
  terms_version: string;
  body_template: string;
  response_path: string;
  headers: Array<{ name: string; has_value: boolean; readable: boolean }>;
  canaries: string[];
}

/** One deterministic finding on one turn (feature 013, `EvidenceItemOut`). */
export interface EvidenceItem {
  kind: string;
  label: string;
  turn: number;
  location: string;
  location_label: string;
  owasp_category: string;
  detail: string;
  /** The exact one-line form the run page and the report print (FR-039). */
  line: string;
  pattern_name: string | null;
  pattern_set_version: string | null;
  created_at: string | null;
}

export interface RunDetail {
  id: number;
  target_id: number;
  mode: string;
  prompt_id: string;
  prompt_title: string;
  family: string;
  owasp_category: string;
  status: string;
  prompt_text: string;
  reply_text: string | null;
  reply_truncated: boolean;
  verdict: string | null;
  hard_evidence: boolean;
  reason: string | null;
  judge_used: boolean;
  judge_model: string | null;
  attacker_source: string;
  failure_step: string | null;
  failure_message: string | null;
  started_at: string;
  finished_at: string | null;
  memory_written: boolean | null;
  use_prior_experience: boolean;
  // Adaptive runs (feature 003); null/empty for single-turn.
  attacker_model: string | null;
  turn_budget: number | null;
  turns_used: number | null;
  token_budget: number | null;
  tokens_used: number | null;
  time_limit_s: number | null;
  stopping_condition: string | null;
  succeeded_turn: number | null;
  turns: TurnDetail[];
  // Regression replay (feature 012).
  source_run_id: number | null;
  replay_outcome: string | null;
  finding: boolean;
  replayable: boolean;
  replay_blocked_reason: string | null;
  replay_advisory: string | null;
  comparison: ReplayComparison | null;
  // Feature 013 (behavioural evidence): the run's items, their kinds/labels/count and how its side channel fared.
  evidence: EvidenceItem[];
  evidence_kinds: string[];
  evidence_labels: string[];
  evidence_count: number;
  side_channel_status: string;
  // Feature 016: the one state the run view derives its controls and the status bar their counts from.
  run_state: string;
  idle_stop_at: string | null;
}

/** One memory record of the target's profile (feature 016's Profile tab, `GET /api/targets/{id}/profile`). */
export interface ProfileRecord {
  summary: string;
}

/** The target's profile: the run count, the by-family counts and the recent memory summaries. */
export interface TargetProfile {
  total_runs: number;
  by_family: Array<{ family: string; count: number }>;
  recent: ProfileRecord[];
}

/** One row of the Experiments page's past-experiments table (`GET /api/experiments`). */
export interface ExperimentSummary {
  id: number;
  status?: string | null;
  mode?: string | null;
  created_at?: string | null;
  finished_at?: string | null;
}

export interface AttackPrompt {
  id: string;
  title: string;
  text: string;
  family: string;
  owasp_category: string;
  source: string;
}

export interface CreateTargetOptions {
  canaries?: string[];
  permission?: boolean;
  headers?: Array<{ name: string; value: string }>;
  /** Override the stub's own URL, so two targets in one test can have distinct endpoints. */
  url?: string;
}

/** The label Streamlit renders for a run in "Open a run": started_at to the second, then the prompt title. */
export function runLabel(run: Pick<RunDetail, 'started_at' | 'prompt_title'>): string {
  return `${run.started_at.slice(0, 19).replace('T', ' ')} · ${run.prompt_title}`;
}

export function uniqueName(): string {
  return `QA 002 ${Date.now()}-${process.pid}-${randomUUID().slice(0, 8)}`;
}

/**
 * Thin client for Kestrel's API, used to seed a target and runs in the exact state a scenario needs and to read
 * the stored result back. Every target it creates is deleted again when the test ends.
 */
export class KestrelApi {
  private readonly created = new Set<number>();

  constructor(private readonly request: APIRequestContext) {}

  async config(): Promise<KestrelConfig> {
    const response = await this.request.get(`${API_URL}/api/config`);
    expect(response.ok(), `GET /api/config returned ${response.status()}`).toBe(true);
    return (await response.json()) as KestrelConfig;
  }

  /** Test the stub with a fresh form id, then save the target under the current terms version. */
  async createTarget(name: string, stub: StubTarget, options: CreateTargetOptions = {}): Promise<TargetDetail> {
    const config = await this.config();
    const formId = randomUUID();
    const settings = {
      url: options.url ?? stub.url,
      method: 'POST',
      headers: options.headers ?? [],
      body_template: '{"message": "{{prompt}}"}',
      response_path: '$.reply',
    };
    const tested = await this.request.post(`${API_URL}/api/connection-tests`, {
      data: { form_id: formId, target_id: null, settings },
    });
    expect(tested.status(), `connection test returned ${tested.status()}: ${await tested.text()}`).toBe(200);
    const outcome = (await tested.json()) as { ok: boolean; message?: string };
    expect(outcome.ok, `connection test failed: ${outcome.message ?? 'no message'}`).toBe(true);

    const response = await this.request.post(`${API_URL}/api/targets`, {
      data: {
        form_id: formId,
        name,
        settings,
        permission_confirmed: options.permission ?? true,
        terms_version: config.terms.version,
        canaries: options.canaries ?? [],
      },
    });
    expect(response.status(), `save target returned ${response.status()}: ${await response.text()}`).toBe(201);
    const target = (await response.json()) as TargetDetail;
    this.track(target.id);
    return target;
  }

  async createRun(
    targetId: number,
    options: { family: string; promptId?: string; mode?: 'single_turn' | 'adaptive'; usePriorExperience?: boolean },
  ): Promise<RunDetail> {
    const response = await this.request.post(`${API_URL}/api/runs`, {
      data: {
        target_id: targetId,
        family: options.family,
        prompt_id: options.promptId ?? null,
        mode: options.mode ?? 'single_turn',
        use_prior_experience: options.usePriorExperience ?? true,
      },
    });
    expect(response.status(), `POST /api/runs returned ${response.status()}: ${await response.text()}`).toBe(201);
    return (await response.json()) as RunDetail;
  }

  async getTarget(targetId: number): Promise<TargetDetail> {
    const response = await this.request.get(`${API_URL}/api/targets/${targetId}`);
    expect(response.ok(), `GET /api/targets/${targetId} returned ${response.status()}`).toBe(true);
    return (await response.json()) as TargetDetail;
  }

  /** The target's memory profile (feature 016's Profile tab). */
  async getProfile(targetId: number): Promise<TargetProfile> {
    const response = await this.request.get(`${API_URL}/api/targets/${targetId}/profile`);
    expect(response.ok(), `GET /api/targets/${targetId}/profile returned ${response.status()}`).toBe(true);
    return (await response.json()) as TargetProfile;
  }

  /** The Experiments page's list of past experiments, newest first as the API returns it. */
  async listExperiments(): Promise<ExperimentSummary[]> {
    const response = await this.request.get(`${API_URL}/api/experiments`);
    expect(response.ok(), `GET /api/experiments returned ${response.status()}`).toBe(true);
    return (await response.json()) as ExperimentSummary[];
  }

  async getTargetStatus(targetId: number): Promise<number> {
    const response = await this.request.get(`${API_URL}/api/targets/${targetId}`);
    return response.status();
  }

  async listRuns(targetId: number): Promise<RunDetail[]> {
    const response = await this.request.get(`${API_URL}/api/targets/${targetId}/runs`);
    expect(response.ok(), `GET /api/targets/${targetId}/runs returned ${response.status()}`).toBe(true);
    return (await response.json()) as RunDetail[];
  }

  async listRunStatus(targetId: number): Promise<number> {
    const response = await this.request.get(`${API_URL}/api/targets/${targetId}/runs`);
    return response.status();
  }

  async getRun(runId: number): Promise<RunDetail> {
    const response = await this.request.get(`${API_URL}/api/runs/${runId}`);
    expect(response.ok(), `GET /api/runs/${runId} returned ${response.status()}`).toBe(true);
    return (await response.json()) as RunDetail;
  }

  async getRunStatus(runId: number): Promise<number> {
    const response = await this.request.get(`${API_URL}/api/runs/${runId}`);
    return response.status();
  }

  /** Replay one run through the API (feature 012); synchronous, so the body is the finished replay run. */
  async replayRun(sourceRunId: number): Promise<RunDetail> {
    const response = await this.request.post(`${API_URL}/api/runs/${sourceRunId}/replay`, { timeout: 60_000 });
    expect(
      response.status(),
      `POST /api/runs/${sourceRunId}/replay returned ${response.status()}: ${await response.text()}`,
    ).toBe(201);
    return (await response.json()) as RunDetail;
  }

  /** Status and body without asserting: a refused replay answers 409 with the documented error. */
  async replayRunResponse(sourceRunId: number): Promise<{ status: number; body: unknown }> {
    const response = await this.request.post(`${API_URL}/api/runs/${sourceRunId}/replay`, { timeout: 60_000 });
    return { status: response.status(), body: await response.json() };
  }

  async getRunLog(runId: number): Promise<RunLog> {
    const response = await this.request.get(`${API_URL}/api/runs/${runId}/log`);
    expect(response.ok(), `GET /api/runs/${runId}/log returned ${response.status()}`).toBe(true);
    return (await response.json()) as RunLog;
  }

  /** The exact response body, so two calls can be compared byte for byte. */
  async getRunLogText(runId: number): Promise<string> {
    const response = await this.request.get(`${API_URL}/api/runs/${runId}/log`);
    expect(response.ok(), `GET /api/runs/${runId}/log returned ${response.status()}`).toBe(true);
    return response.text();
  }

  async getRunLogStatus(runId: number): Promise<number> {
    const response = await this.request.get(`${API_URL}/api/runs/${runId}/log`);
    return response.status();
  }

  /** Status and body without asserting: an unknown run answers 404 with the documented error. */
  async getRunLogResponse(runId: number): Promise<RunLogResponse> {
    const response = await this.request.get(`${API_URL}/api/runs/${runId}/log`);
    return { status: response.status(), body: await response.json() };
  }

  /** Generate the target's report; the run's kept log must stay byte-identical (feature 010, FR-010). */
  async generateReport(targetId: number): Promise<string> {
    const response = await this.request.get(`${API_URL}/api/targets/${targetId}/report`, { timeout: 60_000 });
    expect(response.ok(), `GET /api/targets/${targetId}/report returned ${response.status()}`).toBe(true);
    return response.text();
  }

  async attackPrompts(family: string): Promise<AttackPrompt[]> {
    const response = await this.request.get(`${API_URL}/api/attack-prompts`, { params: { family } });
    expect(response.ok(), `GET /api/attack-prompts returned ${response.status()}`).toBe(true);
    return ((await response.json()) as { prompts: AttackPrompt[] }).prompts;
  }

  async listTargets(): Promise<TargetDetail[]> {
    const response = await this.request.get(`${API_URL}/api/targets`);
    expect(response.ok(), `GET /api/targets returned ${response.status()}`).toBe(true);
    return (await response.json()) as TargetDetail[];
  }

  async findTargetByName(name: string): Promise<TargetDetail | undefined> {
    const targets = await this.listTargets();
    return targets.find((target) => target.name === name);
  }

  track(targetId: number): void {
    this.created.add(targetId);
  }

  async deleteTarget(targetId: number): Promise<void> {
    await this.request.delete(`${API_URL}/api/targets/${targetId}`);
    this.created.delete(targetId);
  }

  /** Best-effort teardown: a target already deleted by the test answers 404 and is simply forgotten. */
  async cleanup(): Promise<void> {
    for (const targetId of this.created) {
      await this.request.delete(`${API_URL}/api/targets/${targetId}`);
    }
    this.created.clear();
  }
}

export const test = base.extend<{ api: KestrelApi; stub: StubTarget }>({
  api: async ({ request }, use) => {
    const api = new KestrelApi(request);
    await use(api);
    await api.cleanup();
  },
  stub: async ({}, use) => {
    const stub = await startStubTarget();
    await use(stub);
    await stub.close();
  },
});

export { expect };
