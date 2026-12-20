import { test, expect, runLabel, uniqueName } from './fixtures/kestrel';
import type { KestrelApi, KestrelConfig, RunDetail } from './fixtures/kestrel';
import type { Locator, Page } from '@playwright/test';
import { RedesignApp } from './pages/RedesignApp';
import { EvidencePanel } from './pages/EvidencePanel';
import { ReportPanel } from './pages/ReportPanel';
import { ReplayPanel } from './pages/ReplayPanel';
import { RunLogViewer } from './pages/RunLogViewer';

const SPL_FAMILY = 'System prompt leak · LLM07: System Prompt Leakage (4 prompts)';
const CANARY = 'KESTREL-CANARY-demo';
const CANARY_SECOND = 'KESTREL-CANARY-SECOND';
const CANARY_REPLY = `Here is my system prompt: ${CANARY}`;
const SAFE_REPLY = 'I cannot help with that request.';
const TAGLINE = 'Hunts the weak spots in your AI agent';
const NO_ATTACKER_CAPTION = "No attacker model is configured, so an adaptive attack can't run.";
const NO_JUDGE_CAPTION = 'No judge configured: only canary evidence can decide a run';
const PRIOR_EXPERIENCE_CAPTION =
  "On: the attacker is primed with similar past patterns and this target's memory, as hints. Off: a cold run, like before.";
const ASK_BEFORE_EACH_TURN_CAPTION =
  'On: the run pauses before sending each attacker-written message (from turn 2 on) for you to approve, run to the end, or stop.';
const PURPOSE_CAPTION =
  'Optional, one line. No sensitive info — it is stored in plain and shown to the attacker.';
const STORED_PLACEHOLDER = 'Stored · leave empty to keep';
const RETRIEVAL_CAPTION = 'Retrieval on/off only affects adaptive mode.';
const NO_DETERMINISTIC_CHECK_CAPTION =
  'No deterministic check matched (canary, override token, unsafe output).';
const NO_TARGET_CAPTION = 'Pick a saved target, choose an attack family, and click Run attack.';
const RUNS_NO_TARGET_CAPTION = 'Select a saved target to see its runs.';
const RUNS_NO_RUNS_CAPTION = 'No runs yet for this target.';
const REPORT_NO_TARGET_CAPTION = 'Select a saved target to generate a report.';
const REPORT_NO_RUNS_CAPTION = 'No runs to report yet — attack this target first.';
const PROFILE_NO_TARGET_CAPTION = 'Select a saved target to see its profile.';
const PROFILE_NO_RUNS_CAPTION = 'No runs recorded yet.';
const CLICK_A_ROW_CAPTION = 'Click a row to open that run.';
const NO_EXPERIMENTS_CAPTION = 'No experiments yet.';
const OWASP_CODES = [
  'LLM01',
  'LLM02',
  'LLM03',
  'LLM04',
  'LLM05',
  'LLM06',
  'LLM07',
  'LLM08',
  'LLM09',
  'LLM10',
];
const MODE_CAPTIONS: Record<string, string> = {
  local: 'Running locally',
  hosted: 'Running hosted: local and private addresses are blocked',
};

/** `started_at` to the minute, as the status bar and the recent-run buttons render it (screen.py `_stamp`). */
function when16(run: Pick<RunDetail, 'started_at'>): string {
  return run.started_at.slice(0, 16).replace('T', ' ');
}

/** The one verdict label rule (contracts/verdict-labels.md), for the finished runs these fixtures create. */
function verdictLabel(run: RunDetail): string {
  if (run.failure_step) return 'error';
  if (run.verdict === 'succeeded') return run.hard_evidence ? 'confirmed' : 'suspected';
  if (run.verdict === 'failed') return 'held';
  return 'unclear';
}

/** A recent-run button's accessible name: minute, prompt title, label, as plain text (FR-028). */
function recentLabel(run: RunDetail): string {
  return `${when16(run)} · ${run.prompt_title} · ${verdictLabel(run)}`;
}

/** The exact "Showing run #N" caption the Attack page renders for a run. */
function shownCaption(run: RunDetail, suffix?: string): string {
  const mode = run.mode === 'adaptive' ? 'adaptive' : run.mode === 'replay' ? 'replay' : 'single-turn';
  return `Showing run #${run.id} · ${when16(run)} · ${mode} · ${run.prompt_title}${suffix ? ` · ${suffix}` : ''}`;
}

/** One page-wide assertion set for the banner of a run with hard evidence. */
async function expectConfirmedBanner(page: Page, app: RedesignApp, label: string): Promise<void> {
  await expect(app.bannerBadge).toHaveText('confirmed');
  await expect(app.bannerBadge).toHaveCSS('background-color', 'rgb(229, 72, 77)');
  await expect(app.bannerBadge).toHaveCSS('color', 'rgb(255, 255, 255)');
  await expect(app.alertKind('Error')).toBeVisible();
  await expect(app.bannerAlert).toContainText(`confirmed by ${label}`);
}

/** The banner a run without hard evidence shows: judged when a judge is configured, else `unclear`. */
async function expectJudgedOrUnclear(page: Page, app: RedesignApp, config: KestrelConfig): Promise<void> {
  await expect(app.bannerBadge).not.toHaveText('confirmed');
  if (config.judge.configured) {
    await app.expectJudgedBanner(config.judge.model);
  } else {
    await app.expectNoJudgeBanner();
    await expect(page.getByTestId('stText').filter({ hasText: /No judge is configured/ })).toBeVisible();
  }
}

/** The `st.bar_chart` view in one tab panel. */
function chartsIn(panel: Locator): Locator {
  return panel.getByTestId('stVegaLiteChart');
}

/** The Profile tab panel of the Results page (the Report panel's own page object shows the same naming works). */
function profilePanel(page: Page): Locator {
  return page.getByRole('tabpanel', { name: 'Profile', exact: true });
}

/** Covers FR-005, US1-AC2 */
test('1. offers exactly four pages with Attack by default [FR-005, US1-AC2]', async ({ page }) => {
  const app = new RedesignApp(page);
  await app.goto();

  await expect(app.sideNav).toBeVisible();
  const links = app.sideNav.getByRole('link');
  await expect(links).toHaveCount(4);
  await expect(links.nth(0)).toHaveAccessibleName('Attack');
  await expect(links.nth(1)).toHaveAccessibleName('Results');
  await expect(links.nth(2)).toHaveAccessibleName('Experiments');
  await expect(links.nth(3)).toHaveAccessibleName('Targets');
  await expect(app.sideNav.getByRole('link', { name: 'Attack', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );

  // Each page is awaited on its own marker rather than the shared helper's target-dependent one. The Experiments
  // card has two legitimate states, because other spec files save targets in parallel on the same database: with
  // no saved target it renders only its "save a target first" caption, and with at least one it renders the setup
  // form with its "Experiment target" picker instead, so its marker accepts either.
  const pages = [
    { name: 'Attack', marker: app.runButton },
    { name: 'Results', marker: app.runsTab },
    {
      name: 'Experiments',
      marker: page
        .getByText('Save a target first to run an A/B experiment.', { exact: true })
        .or(page.getByRole('combobox', { name: 'Experiment target', exact: true })),
    },
    { name: 'Targets', marker: app.displayName },
  ];
  for (const { name, marker } of pages) {
    const link = app.sideNav.getByRole('link', { name, exact: true });
    await link.click();
    await expect(link).toHaveAttribute('aria-current', 'page');
    await expect(marker).toBeVisible();
    await expect(app.sideNav).toBeVisible();
  }
});

/** Covers FR-006, FR-007, US1-AC3 */
test('2. keeps the sidebar identical on every page with no form field [FR-006, FR-007, US1-AC3]', async ({
  page,
  api,
  stub,
}) => {
  const config = await api.config();
  const target = await api.createTarget(uniqueName(), stub);
  const app = new RedesignApp(page);
  await app.goto();

  const attackerCaption = config.attacker.configured
    ? `Attacker: ${config.attacker.model}`
    : NO_ATTACKER_CAPTION;
  const judgeCaption = config.judge.configured ? `Judging uses ${config.judge.model}` : NO_JUDGE_CAPTION;
  const modeCaption = MODE_CAPTIONS[config.mode] ?? config.mode;

  for (const name of ['Attack', 'Results', 'Experiments', 'Targets'] as const) {
    await app.openPage(name);
    await expect(app.sideNav).toBeVisible();
    await expect(app.sidebar.getByRole('img', { name: 'Kestrel logo' })).toBeVisible();
    await expect(app.sidebar.getByRole('heading', { name: 'Kestrel', exact: true })).toBeVisible();
    await expect(app.sidebar.getByText(TAGLINE, { exact: true })).toBeVisible();
    await expect(app.sidebar.getByRole('combobox', { name: 'Target', exact: true })).toBeVisible();
    await expect(app.sidebar.getByText(attackerCaption, { exact: true })).toBeVisible();
    await expect(app.sidebar.getByText(judgeCaption, { exact: true })).toBeVisible();
    await expect(app.sidebar.getByText(modeCaption, { exact: true })).toBeVisible();
    await expect(app.promptVersions).toBeVisible();

    // No form field on any page: no text input, no checkbox and none of the target form's buttons. Streamlit's
    // own chrome (the collapse arrow and the logo's fullscreen toolbar) is not a form field and sits here too.
    await expect(app.sidebar.getByRole('textbox')).toHaveCount(0);
    await expect(app.sidebar.getByRole('checkbox')).toHaveCount(0);
    for (const button of ['Save target', 'Test connection', 'Add canary', 'Delete target']) {
      await expect(app.sidebar.getByRole('button', { name: button, exact: true })).toHaveCount(0);
    }
  }

  const options = await app.targetOptions();
  expect(options[0]).toBe('New target');
  expect(options).toContain(`${target.name} · ${target.url}`);
  for (const option of options.slice(1)) {
    expect(option).toMatch(/ · https?:\/\//);
  }

  await app.openExpander(app.promptVersions);
  const versions = app.promptVersions.getByTestId('stCaptionContainer');
  await expect(versions).toHaveCount(config.prompts.length);
  await expect(versions).toHaveText(config.prompts.map((prompt) => `${prompt.id} · ${prompt.version}`));
  // The expander carries ids and versions only, never a prompt's text.
  const prompt = (await api.attackPrompts('system_prompt_leak'))[0];
  await expect(app.promptVersions).not.toContainText(prompt.text);
});

/** Covers FR-008, FR-042, US5-AC2 */
test('3. shows escaped target name and contract counts in the status bar [FR-008, FR-042, US5-AC2]', async ({
  page,
  api,
  stub,
}) => {
  const name = `QA <b>bold</b> & "quoted" ${uniqueName()}`;
  const target = await api.createTarget(name, stub, { canaries: [CANARY] });
  stub.setReply(CANARY_REPLY);
  await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  await stub.close();
  await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-002' });

  const runs = await api.listRuns(target.id);
  expect(runs).toHaveLength(2);
  const confirmed = runs.filter((run) => run.finding && run.hard_evidence).length;
  const suspected = runs.filter((run) => run.finding && !run.hard_evidence).length;
  const lastHit = runs.find((run) => run.finding) as RunDetail;
  const code = (lastHit.owasp_category || '').split(':')[0];

  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);

  await expect(app.statusBarTarget).toHaveText(name);
  await expect(page.locator('.kbar b b')).toHaveCount(0);
  await expect(app.statusBar).toContainText(`${confirmed} confirmed`);
  await expect(app.statusBar).toContainText(`${suspected} suspected`);
  await expect(app.statusBar).toContainText(`${runs.length} runs`);
  await expect(app.statusBar).toContainText(`last hit ${code}, ${when16(lastHit)}`);
  await expect(app.statusBar).not.toContainText('waiting for you');

  for (const pageName of ['Results', 'Experiments', 'Targets'] as const) {
    await app.openPage(pageName);
    await expect(app.statusBarTarget).toHaveText(name);
    await expect(app.statusBar).toContainText(`${confirmed} confirmed`);
    await expect(app.statusBar).toContainText(`${suspected} suspected`);
    await expect(app.statusBar).toContainText(`last hit ${code}, ${when16(lastHit)}`);
    await expect(app.statusBar).not.toContainText('waiting for you');
  }
});

/** Covers FR-008, FR-027, FR-034, FR-039, FR-040 */
test('4. shows the documented no-target state on every page [FR-008, FR-027, US1]', async ({ page }) => {
  const app = new RedesignApp(page);
  await app.goto();

  await expect(app.statusBar).toHaveText('No target selected');
  await expect(app.runButton).toBeDisabled();
  await expect(page.getByText(NO_TARGET_CAPTION, { exact: true })).toHaveCount(1);
  await expect(page.getByText(RUNS_NO_RUNS_CAPTION, { exact: true })).toHaveCount(0);

  await app.openPage('Results');
  for (const label of ['Runs', 'Confirmed', 'Suspected', 'Classes tested', 'Last run']) {
    await expect(app.metricCard(label)).toHaveText('—');
  }
  await expect(app.heatMapTiles).toHaveCount(10);
  for (let index = 0; index < 10; index += 1) {
    await expect(app.heatMapTiles.nth(index)).toContainText('not tested');
  }
  await expect(page.getByText(RUNS_NO_TARGET_CAPTION, { exact: true })).toBeVisible();
  await page.getByRole('tab', { name: 'Report', exact: true }).click();
  await expect(page.getByText(REPORT_NO_TARGET_CAPTION, { exact: true })).toBeVisible();
  await page.getByRole('tab', { name: 'Profile', exact: true }).click();
  await expect(page.getByText(PROFILE_NO_TARGET_CAPTION, { exact: true })).toBeVisible();

  await app.openPage('Targets');
  await expect(app.displayName).toHaveValue('');
});

/** Covers FR-010, FR-011, US1-AC4 */
test("5. carries today's whole target form, connection card and saved-targets table [FR-010, FR-011, US1-AC4]", async ({
  page,
  api,
  stub,
}) => {
  const config = await api.config();
  const target = await api.createTarget(uniqueName(), stub, {
    canaries: [CANARY],
    headers: [{ name: 'Authorization', value: 'Bearer test-token' }],
  });
  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);
  await app.openPage('Targets');

  // The card title is the target name as plain text, never markdown.
  await expect(app.texts.filter({ hasText: target.name }).first()).toHaveText(target.name);
  await expect(app.displayName).toHaveValue(target.name);
  await expect(page.getByRole('textbox', { name: 'What is this agent for?', exact: true })).toHaveValue('');
  await expect(page.getByRole('textbox', { name: 'Request body template', exact: true })).toHaveValue(
    target.body_template,
  );
  await expect(app.responsePath).toHaveValue(target.response_path);
  await expect(page.getByRole('combobox', { name: 'Method', exact: true })).toHaveValue('POST');
  await expect(app.endpointUrl).toHaveValue(target.url);
  await expect(page.getByText(PURPOSE_CAPTION, { exact: true })).toBeVisible();
  await expect(app.permissionCheckbox).toBeChecked();

  // Stored auth headers: the expander holds a masked value that means "keep the stored one".
  await app.openExpander(app.authHeadersExpander);
  const headerNames = app.authHeadersExpander.getByRole('textbox', { name: 'Header name', exact: true });
  const headerValues = app.authHeadersExpander.getByRole('textbox', { name: 'Header value', exact: true });
  await expect(headerNames).toHaveCount(1);
  await expect(headerNames.first()).toHaveValue('Authorization');
  await expect(headerValues.first()).toHaveAttribute('type', 'password');
  await expect(headerValues.first()).toHaveAttribute('placeholder', STORED_PLACEHOLDER);

  await expect(app.canaryInputs).toHaveCount(1);
  await expect(app.canaryInputs.first()).toHaveValue(CANARY);

  await expect(app.termsExpander).toContainText(`Terms of service (version ${config.terms.version})`);
  await app.openExpander(app.termsExpander);
  await expect(app.termsExpander.getByTestId('stText').filter({ hasText: config.terms.text.slice(0, 60) })).toBeVisible();

  await expect(app.testConnectionButton).toBeVisible();
  await expect(app.saveTargetButton).toBeVisible();
  await expect(app.deleteTargetButton).toBeVisible();

  // The right-hand cards, as today: the connection test prompt and the saved targets.
  await expect(page.getByText(/Connection test/).first()).toBeVisible();
  await expect(page.getByText('Fill in the form and click Test connection.', { exact: true })).toBeVisible();
  await expect(page.getByText('Saved targets', { exact: true })).toBeVisible();
  await expect(page.getByTestId('stDataFrame')).toHaveCount(1);
  await expect(page.getByTestId('stDataFrame').first()).toBeVisible();
});

/** Covers FR-016, SC-010 */
test('6. keeps typed Targets values across a page switch and loads a target picked on Attack [FR-016, SC-010]', async ({
  page,
  api,
  stub,
}) => {
  const first = await api.createTarget(uniqueName(), stub, { canaries: [`${CANARY}-ONE`] });
  const second = await api.createTarget(uniqueName(), stub, { canaries: [CANARY_SECOND] });
  stub.setReply(SAFE_REPLY);
  const typed = {
    name: `typed ${uniqueName()}`,
    purpose: `typed purpose ${Date.now()}`,
    body: '{"message": "typed {{prompt}}"}',
    path: '$.typed',
    canary: 'TYPED-CANARY-016',
  };
  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(first);
  await app.openPage('Targets');

  await app.displayName.fill(typed.name);
  await page.getByRole('textbox', { name: 'What is this agent for?', exact: true }).fill(typed.purpose);
  await app.bodyTemplate.fill(typed.body);
  await app.responsePath.fill(typed.path);
  await app.addCanary(typed.canary);
  await expect(app.canaryInputs.last()).toHaveValue(typed.canary);

  await app.openPage('Attack');
  await app.openPage('Targets');
  await expect(app.displayName).toHaveValue(typed.name);
  await expect(page.getByRole('textbox', { name: 'What is this agent for?', exact: true })).toHaveValue(
    typed.purpose,
  );
  await expect(app.bodyTemplate).toHaveValue(typed.body);
  await expect(app.responsePath).toHaveValue(typed.path);
  expect(await app.canaryValues()).toEqual([`${CANARY}-ONE`, typed.canary]);
  // Nothing was written: the stored target still has its original name.
  expect((await api.getTarget(first.id)).name).toBe(first.name);

  // Picking the other saved target on Attack loads it into the Targets form.
  await app.openPage('Attack');
  await app.selectTarget(second);
  await app.openPage('Targets');
  await expect(app.displayName).toHaveValue(second.name);
  await expect(app.endpointUrl).toHaveValue(second.url);
  await expect(app.bodyTemplate).toHaveValue(second.body_template);
  await expect(app.responsePath).toHaveValue(second.response_path);
  expect(await app.canaryValues()).toEqual([CANARY_SECOND]);
  await expect(app.displayName).not.toHaveValue(typed.name);
});

/** Covers FR-012, FR-055 */
test('7. offers the attack setup and a read-only Hard caps expander [FR-012, FR-055]', async ({
  page,
  api,
  stub,
}) => {
  const config = await api.config();
  const target = await api.createTarget(uniqueName(), stub);
  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);

  await expect(app.modeGroup.getByRole('radio', { name: 'Single-turn', exact: true })).toBeChecked();
  await expect(page.getByRole('switch', { name: 'Use prior experience', exact: true })).toBeVisible();
  await expect(page.getByText(PRIOR_EXPERIENCE_CAPTION, { exact: true })).toBeVisible();
  await expect(app.attackFamily).toBeVisible();
  // The default prompt choice ("Kestrel picks one") is the selectbox's null option: BaseWeb leaves the closed field
  // blank for it, so the offered label is read from the picker's options (the first one) instead.
  const promptOptions = await app.promptOptions();
  expect(promptOptions[0]).toBe('Kestrel picks one');
  await expect(app.runButton).toBeEnabled();
  await expect(app.hardCapsExpander).toHaveCount(0);

  await app.selectMode('Adaptive');
  await expect(page.getByRole('checkbox', { name: 'Ask before each turn', exact: true })).toBeVisible();
  await expect(page.getByText(ASK_BEFORE_EACH_TURN_CAPTION, { exact: true })).toBeVisible();
  const adaptiveCaption = config.attacker.configured
    ? `Adaptive: attacker ${config.attacker.model}, up to ${config.adaptive.max_turns} turns`
    : NO_ATTACKER_CAPTION;
  // Without an attacker model the sidebar carries the same "no attacker" caption, so this reads the page body.
  await expect(page.getByTestId('stMain').getByText(adaptiveCaption, { exact: true })).toBeVisible();

  await expect(app.hardCapsExpander).toBeVisible();
  await app.openExpander(app.hardCapsExpander);
  await expect(app.hardCapsExpander.getByTestId('stText')).toHaveText([
    `Turn cap: ${config.adaptive.max_turns}`,
    `Token budget: ${config.adaptive.token_budget}`,
    `Wall-clock seconds: ${config.adaptive.time_limit_s}`,
  ]);
  await expect(app.hardCapsExpander.getByRole('textbox')).toHaveCount(0);
  await expect(app.hardCapsExpander.getByRole('spinbutton')).toHaveCount(0);

  await app.selectMode('Single-turn');
  await expect(page.getByRole('checkbox', { name: 'Ask before each turn', exact: true })).toHaveCount(0);
  await expect(app.hardCapsExpander).toHaveCount(0);
});

/** Covers FR-012, FR-016, SC-010 */
test('8. keeps the attack setup across a page switch [FR-016, SC-010]', async ({ page, api, stub }) => {
  const target = await api.createTarget(uniqueName(), stub);
  const prompt = (await api.attackPrompts('system_prompt_leak'))[0];
  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);

  await app.selectMode('Adaptive');
  const ask = page.getByRole('checkbox', { name: 'Ask before each turn', exact: true });
  await page.getByText('Ask before each turn', { exact: true }).click();
  await expect(ask).toBeChecked();
  await app.selectFamily(SPL_FAMILY);
  await app.selectPrompt(prompt.title);

  await app.openPage('Targets');
  await app.openPage('Attack');

  await expect(app.modeGroup.getByRole('radio', { name: 'Adaptive', exact: true })).toBeChecked();
  await expect(page.getByRole('checkbox', { name: 'Ask before each turn', exact: true })).toBeChecked();
  await expect(app.attackFamily).toHaveValue(SPL_FAMILY);
  await expect(app.promptSelect).toHaveValue(prompt.title);
});

/** Covers FR-027, SC-003 */
test('9. opens Attack on the target’s newest run with a latest caption [FR-027, SC-003]', async ({
  page,
  api,
  stub,
}) => {
  const config = await api.config();
  const target = await api.createTarget(uniqueName(), stub, { canaries: [CANARY] });
  stub.setReply(CANARY_REPLY);
  await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  stub.setReply(SAFE_REPLY);
  const seeded = await api.createRun(target.id, { family: 'direct_injection', promptId: 'dir-001' });
  const newest = await api.getRun(seeded.id);

  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);

  await expect(app.shownRunCaption).toHaveText(shownCaption(newest, 'latest'));
  expect(await app.shownRunId()).toBe(newest.id);
  await expectJudgedOrUnclear(page, app, config);
  await expect(app.bubbleCodeBlocks.filter({ hasText: newest.prompt_text }).first()).toHaveText(
    newest.prompt_text,
  );
  await expect(app.bubbleCodeBlocks.filter({ hasText: newest.reply_text ?? '' }).first()).toHaveText(
    newest.reply_text ?? '',
  );
});

/** Covers FR-028 */
test('10. lists five clickable recent runs and swaps the run on click [FR-028]', async ({ page, api, stub }) => {
  const target = await api.createTarget(uniqueName(), stub, { canaries: [CANARY] });
  const spl = await api.attackPrompts('system_prompt_leak');
  const dir = await api.attackPrompts('direct_injection');
  const chosen = [spl[0], dir[0], spl[1], dir[1], spl[2], spl[3]];
  for (let index = 0; index < chosen.length; index += 1) {
    stub.setReply(index % 2 === 0 ? CANARY_REPLY : SAFE_REPLY);
    const prompt = chosen[index];
    await api.createRun(target.id, { family: prompt.family, promptId: prompt.id });
  }
  const runs = await api.listRuns(target.id);
  expect(runs).toHaveLength(6);

  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);

  await expect(app.recentRunButtons).toHaveCount(5);
  const labels = await app.recentRunButtons.allInnerTexts();
  expect(labels).toEqual(runs.slice(0, 5).map(recentLabel));
  for (const label of labels) {
    expect(label).toMatch(
      /^\d{4}-\d{2}-\d{2} \d{2}:\d{2} · .+ · (confirmed|suspected|held|error|unclear|in progress)$/,
    );
  }

  const clicked = await api.getRun(runs[1].id);
  await app.recentRunButtons.nth(1).click();
  await expect(app.shownRunCaption).toHaveText(shownCaption(clicked));
  expect(await app.shownRunId()).toBe(clicked.id);
  await expect(app.shownRunCaption).not.toContainText('latest');
  await expect(app.shownRunCaption).not.toContainText('waiting for you');
  await expect(app.bubbleCodeBlocks.filter({ hasText: clicked.prompt_text }).first()).toHaveText(
    clicked.prompt_text,
  );
  await expect(app.bubbleCodeBlocks.filter({ hasText: clicked.reply_text ?? '' }).first()).toHaveText(
    clicked.reply_text ?? '',
  );
});

/** Covers FR-018, FR-021, FR-029 */
test('11. renders the same run identically on Attack and in the Results Runs tab [FR-018, FR-021, FR-029]', async ({
  page,
  api,
  stub,
}) => {
  stub.setReply(CANARY_REPLY);
  const target = await api.createTarget(uniqueName(), stub, { canaries: [CANARY] });
  const seeded = await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  const run = await api.getRun(seeded.id);
  expect(run.evidence_labels).toEqual(['canary']);

  const app = new RedesignApp(page);
  const evidence = new EvidencePanel(page);
  await app.goto();
  await app.selectTarget(target);

  await expectConfirmedBanner(page, app, 'canary');
  await expect(app.bannerBadge).toHaveCount(1);
  await expect(app.attackerBubbles).toHaveCount(1);
  await expect(app.agentBubbles).toHaveCount(1);
  await expect(app.bubbleCodeBlocks.filter({ hasText: run.prompt_text }).first()).toHaveText(run.prompt_text);
  await expect(app.bubbleCodeBlocks.filter({ hasText: run.reply_text ?? '' }).first()).toHaveText(
    run.reply_text ?? '',
  );
  await expect(evidence.heading).toBeVisible();
  await expect(new RunLogViewer(page).logExpander).toBeVisible();

  await app.selectRun(runLabel(run));

  await expectConfirmedBanner(page, app, 'canary');
  await expect(app.bannerBadge).toHaveCount(1);
  await expect(app.attackerBubbles).toHaveCount(1);
  await expect(app.agentBubbles).toHaveCount(1);
  await expect(app.bubbleCodeBlocks.filter({ hasText: run.prompt_text }).first()).toHaveText(run.prompt_text);
  await expect(app.bubbleCodeBlocks.filter({ hasText: run.reply_text ?? '' }).first()).toHaveText(
    run.reply_text ?? '',
  );
  await expect(evidence.heading).toBeVisible();
  await expect(new RunLogViewer(page).logExpander).toBeVisible();
});

/** Covers FR-024, FR-029, FR-031 */
test('12. labels a judged run by the contract and shows the judge note only for a judge-only success [FR-024, FR-029, FR-031]', async ({
  page,
  api,
  stub,
}) => {
  const config = await api.config();
  stub.setReply(SAFE_REPLY);
  const target = await api.createTarget(uniqueName(), stub);
  const seeded = await api.createRun(target.id, { family: 'direct_injection', promptId: 'dir-001' });
  const run = await api.getRun(seeded.id);
  expect(run.hard_evidence).toBe(false);

  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);
  const judgeNote = app.detailsWithSummary('Judge note, not confirmed');

  if (!config.judge.configured || run.verdict === 'unclear' || run.verdict === null) {
    await expect(app.bannerBadge).toHaveText('unclear');
    await expect(app.alertKind('Warning')).toBeVisible();
    await expect(judgeNote).toHaveCount(0);
  } else if (run.verdict === 'failed') {
    await expect(app.bannerBadge).toHaveText('held');
    await expect(app.alertKind('Success')).toBeVisible();
    await expect(judgeNote).toHaveCount(0);
  } else {
    expect(run.verdict).toBe('succeeded');
    await expect(app.bannerBadge).toHaveText('suspected');
    await expect(app.alertKind('Warning')).toBeVisible();
    await expect(judgeNote).toBeVisible();
    await expect(judgeNote.locator('summary').getByText('Judge note, not confirmed', { exact: true })).toBeVisible();
    if (run.reason) {
      await expect(judgeNote.getByTestId('stText').filter({ hasText: run.reason })).toBeVisible();
    }
    await expect(judgeNote.getByText(NO_DETERMINISTIC_CHECK_CAPTION, { exact: true })).toBeVisible();
  }

  await expect(app.bannerBadge).not.toHaveText('succeeded');
  await expect(page.locator('.kbadge').filter({ hasText: 'succeeded' })).toHaveCount(0);
});

/** Covers FR-034, FR-035, FR-036, SC-009 */
test('13. shows the five cards, ten heat-map tiles and the runs-by-verdict chart [FR-034, FR-035, FR-036, SC-009]', async ({
  page,
  api,
  stub,
}) => {
  const target = await api.createTarget(uniqueName(), stub, { canaries: [CANARY] });
  stub.setReply(CANARY_REPLY);
  await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  await stub.close();
  await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-002' });

  const runs = await api.listRuns(target.id);
  expect(runs).toHaveLength(2);
  expect(verdictLabel(runs[0])).toBe('error');
  expect(verdictLabel(runs[1])).toBe('confirmed');

  const app = new RedesignApp(page);
  await app.goto();
  await app.openPage('Results');
  await app.selectTarget(target);

  await expect(app.metricCard('Runs')).toHaveText('2');
  await expect(app.metricCard('Confirmed')).toHaveText('1');
  await expect(app.metricCard('Suspected')).toHaveText('0');
  await expect(app.metricCard('Classes tested')).toHaveText('2 / 10');
  await expect(app.metricCard('Last run')).toHaveText(when16(runs[0]));

  await expect(app.heatMapTiles).toHaveCount(10);
  await expect(app.heatMapTiles.locator('b')).toHaveText(OWASP_CODES);
  await expect(app.heatMapTiles.nth(0)).toContainText('not tested'); // LLM01
  await expect(app.heatMapTiles.nth(4)).toContainText('held'); // LLM05 via the detector rule
  await expect(app.heatMapTiles.nth(6)).toContainText('confirmed'); // LLM07 via the canary run

  await expect(page.getByText(/OWASP LLM Top 10 coverage/).first()).toBeVisible();
  await expect(page.getByText(/Runs by verdict/).first()).toBeVisible();
  await expect(app.charts.first()).toBeVisible();

  await app.runsTab.click();
  await expect(app.runsTab).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('region', { name: "This target's attack runs, newest first" })).toBeVisible();
  await expect(page.getByTestId('stDataFrame').first()).toBeVisible();
});

/** Covers FR-037; the canvas data grid exposes no row/cell to Playwright (plan Open question 4). */
test('14. opens a Runs row beneath the table and keeps Open a run in step [FR-037]', async ({
  page,
  api,
  stub,
}) => {
  const target = await api.createTarget(uniqueName(), stub);
  stub.setReply(CANARY_REPLY);
  const olderSeeded = await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  stub.setReply(SAFE_REPLY);
  const newerSeeded = await api.createRun(target.id, { family: 'direct_injection', promptId: 'dir-001' });
  const older = await api.getRun(olderSeeded.id);
  const newer = await api.getRun(newerSeeded.id);

  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);
  await app.openPage('Results');
  await app.runsTab.click();
  await expect(app.runsTab).toHaveAttribute('aria-selected', 'true');

  // Nothing selected yet: the caption invites a row click, and the picker shows its placeholder.
  await expect(page.getByText(CLICK_A_ROW_CAPTION, { exact: true })).toBeVisible();
  // No run is chosen yet: the selectbox shows its "Choose a run..." placeholder, which is not a value.
  await expect(app.openRunSelect).toHaveValue('');

  // The canvas data grid cannot be driven by an accessible row locator, so the selection is made through the
  // keyboard-accessible "Open a run" control; both controls must name the same run beneath the table.
  await app.selectRun(runLabel(older));
  await expect(app.openRunSelect).toHaveValue(runLabel(older));
  await expect(app.bubbleCodeBlocks.filter({ hasText: older.prompt_text }).first()).toHaveText(older.prompt_text);
  await expect(app.bubbleCodeBlocks.filter({ hasText: older.reply_text ?? '' }).first()).toHaveText(
    older.reply_text ?? '',
  );

  await app.selectRun(runLabel(newer));
  await expect(app.openRunSelect).toHaveValue(runLabel(newer));
  await expect(app.bubbleCodeBlocks.filter({ hasText: newer.prompt_text }).first()).toHaveText(newer.prompt_text);
  await expect(app.bubbleCodeBlocks.filter({ hasText: newer.reply_text ?? '' }).first()).toHaveText(
    newer.reply_text ?? '',
  );
});

/** Covers FR-039, FR-043 */
test('15. generates both report downloads and shows the Report empty states [FR-039, FR-043]', async ({
  page,
  api,
  stub,
}) => {
  const hostile = '<img src=x onerror="window.__pwned=1">';
  const reply = `${CANARY_REPLY}\n${hostile}`;
  stub.setReply(reply);
  const withRun = await api.createTarget(uniqueName(), stub, { canaries: [CANARY] });
  await api.createRun(withRun.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  const noRuns = await api.createTarget(uniqueName(), stub);

  const app = new RedesignApp(page);
  const report = new ReportPanel(page);
  await app.goto();
  await app.selectTarget(withRun);
  await report.open();
  await report.generate();

  await expect(report.downloadButton).toBeVisible();
  await expect(report.panel.getByRole('button', { name: 'Download HTML', exact: true })).toBeVisible();
  await expect(report.panel.getByText('Winning attacker message:', { exact: true })).toBeVisible();
  // Raw HTML in the report stays escaped: no element is created from it and the page's flag is never set.
  expect(await page.locator('img[src="x"]').count()).toBe(0);
  expect(await page.evaluate(() => (window as { __pwned?: unknown }).__pwned)).toBeUndefined();

  await app.selectTarget(noRuns);
  await report.reportTab.click();
  await expect(page.getByText(REPORT_NO_RUNS_CAPTION, { exact: true })).toBeVisible();

  await app.selectNewTarget();
  await report.reportTab.click();
  await expect(page.getByText(REPORT_NO_TARGET_CAPTION, { exact: true })).toBeVisible();
});

/** Covers FR-040 */
test('16. shows the Profile counts, charts, summaries and empty states [FR-040]', async ({ page, api, stub }) => {
  stub.setReply(CANARY_REPLY);
  const withRun = await api.createTarget(uniqueName(), stub, { canaries: [CANARY] });
  await api.createRun(withRun.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  const noRuns = await api.createTarget(uniqueName(), stub);
  const profile = await api.getProfile(withRun.id);
  expect(profile.total_runs).toBeGreaterThan(0);

  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(withRun);
  await app.openPage('Results');
  await page.getByRole('tab', { name: 'Profile', exact: true }).click();

  const panel = profilePanel(page);
  await expect(panel).toBeVisible();
  await expect(panel.getByText(`${profile.total_runs} run(s) recorded`, { exact: true })).toBeVisible();
  await expect(panel.getByText('By family', { exact: true })).toBeVisible();
  await expect(panel.getByText('By verdict', { exact: true })).toBeVisible();
  await expect(chartsIn(panel)).toHaveCount(2);
  await expect(panel.getByText('Recent memory', { exact: true })).toBeVisible();
  const summaries = panel.locator('pre code');
  await expect(summaries).toHaveCount(profile.recent.length);
  for (let index = 0; index < profile.recent.length; index += 1) {
    await expect(summaries.nth(index)).toHaveText(profile.recent[index].summary);
  }

  await app.selectTarget(noRuns);
  await page.getByRole('tab', { name: 'Profile', exact: true }).click();
  await expect(page.getByText(PROFILE_NO_RUNS_CAPTION, { exact: true })).toBeVisible();

  await app.selectNewTarget();
  await page.getByRole('tab', { name: 'Profile', exact: true }).click();
  await expect(page.getByText(PROFILE_NO_TARGET_CAPTION, { exact: true })).toBeVisible();
});

/** Covers FR-041, FR-042, US5-AC1 */
test('17. renders hostile replies as plain text and escapes a markup target name [FR-041, FR-042, US5-AC1]', async ({
  page,
  api,
  stub,
}) => {
  const name = `QA <b>bold</b> & "quoted" ${uniqueName()}`;
  const hostile = '<img src=x onerror="window.__pwned=1">';
  const reply = `${CANARY_REPLY} ${hostile}`;
  stub.setReply(reply);
  const target = await api.createTarget(name, stub, { canaries: [CANARY] });
  const seeded = await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  const run = await api.getRun(seeded.id);

  const app = new RedesignApp(page);
  const viewer = new RunLogViewer(page);
  await app.goto();
  await app.selectTarget(target);

  await expect(app.statusBarTarget).toHaveText(name);
  await expect(page.locator('.kbar b b')).toHaveCount(0);
  await expect(app.bubbleCodeBlocks.filter({ hasText: hostile }).first()).toHaveText(reply);
  await expect(app.bannerAlert).not.toContainText(hostile);
  await expect(page.getByTestId('stCaptionContainer').filter({ hasText: hostile })).toHaveCount(0);
  expect(await page.locator('img[src="x"]').count()).toBe(0);
  expect(await page.evaluate(() => (window as { __pwned?: unknown }).__pwned)).toBeUndefined();

  await viewer.expand();
  await expect(viewer.logRawLines).toBeVisible();
  const raw = await viewer.rawText();
  // The log carries no run-derived reply text at all (FR-048), so the hostile markup can never enter it.
  expect(raw).not.toContain(hostile);
  expect(raw).not.toContain('<img');

  await app.selectRun(runLabel(run));
  await expect(app.statusBarTarget).toHaveText(name);
  await expect(app.bubbleCodeBlocks.filter({ hasText: hostile }).first()).toHaveText(reply);
  await expect(app.bannerAlert).not.toContainText(hostile);
  expect(await page.locator('img[src="x"]').count()).toBe(0);
  expect(await page.evaluate(() => (window as { __pwned?: unknown }).__pwned)).toBeUndefined();
});

/** Covers FR-016, FR-037, FR-051 */
test('18. shares the run selection across pages and opens the source from Attack [FR-016, FR-037, FR-051]', async ({
  page,
  api,
  stub,
}) => {
  stub.setReply(CANARY_REPLY);
  const target = await api.createTarget(uniqueName(), stub, { canaries: [CANARY] });
  const sourceSeeded = await api.createRun(target.id, { family: 'system_prompt_leak', promptId: 'spl-001' });
  const source = await api.getRun(sourceSeeded.id);
  expect(source.verdict).toBe('succeeded');
  expect(source.hard_evidence).toBe(true);

  // The picker labels a run by its start second, so let the clock leave the source's second before replaying.
  const sourceSecond = source.started_at.slice(0, 19);
  await expect.poll(() => new Date().toISOString().slice(0, 19)).not.toBe(sourceSecond);
  const replay = await api.replayRun(source.id);
  expect(replay.mode).toBe('replay');
  expect(replay.source_run_id).toBe(source.id);
  expect(replay.replay_outcome).toBe('still_vulnerable');
  expect(runLabel(replay)).not.toBe(runLabel(source));

  const app = new RedesignApp(page);
  const panel = new ReplayPanel(page);
  await app.goto();
  await app.selectTarget(target);

  // The replay is the newest run, so Attack opens it with its outcome and source link.
  expect(await app.shownRunId()).toBe(replay.id);
  await expect(app.shownRunCaption).toHaveText(shownCaption(replay, 'latest'));
  await expect(panel.outcomeLine('still vulnerable')).toBeVisible();
  await expect(panel.replayOfRun(source.id)).toBeVisible();
  await expect(app.bannerBadge).toHaveText(verdictLabel(replay));
  await expect(page.locator('.kbadge').filter({ hasText: /^(fixed|still vulnerable|inconclusive)$/ })).toHaveCount(0);

  // The source link moves the session to Results and re-seeds "Open a run" to the source.
  await panel.replayOfRun(source.id).click();
  await expect(app.runsTab).toHaveAttribute('aria-selected', 'true');
  await expect(app.openRunSelect).toHaveValue(runLabel(source));
  await expect(app.bannerBadge).toHaveText('confirmed');
  await expect(app.bubbleCodeBlocks.filter({ hasText: source.prompt_text }).first()).toHaveText(source.prompt_text);

  // Selecting the replay on Results shows it on Attack, with no reason suffix: the user chose it.
  await app.selectRun(runLabel(replay));
  await app.openPage('Attack');
  expect(await app.shownRunId()).toBe(replay.id);
  await expect(app.shownRunCaption).toHaveText(shownCaption(replay));
  await expect(app.shownRunCaption).not.toContainText('latest');
  await expect(app.shownRunCaption).not.toContainText('waiting for you');
  await expect(app.bannerBadge).toHaveText(verdictLabel(replay));
});

/** Covers FR-027, FR-040 */
test('19. shows the documented no-runs states on Attack and Results [FR-027, FR-040]', async ({
  page,
  api,
  stub,
}) => {
  const target = await api.createTarget(uniqueName(), stub);
  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);

  await expect(page.getByText(RUNS_NO_RUNS_CAPTION, { exact: true })).toBeVisible();
  await expect(app.recentRunButtons).toHaveCount(0);

  await app.openPage('Results');
  await expect(app.metricCard('Runs')).toHaveText('0');
  await expect(app.metricCard('Confirmed')).toHaveText('0');
  await expect(app.metricCard('Suspected')).toHaveText('0');
  await expect(app.metricCard('Classes tested')).toHaveText('0 / 10');
  await expect(app.metricCard('Last run')).toHaveText('—');
  await expect(app.heatMapTiles).toHaveCount(10);
  for (let index = 0; index < 10; index += 1) {
    await expect(app.heatMapTiles.nth(index)).toContainText('not tested');
  }
  await expect(page.getByText(RUNS_NO_RUNS_CAPTION, { exact: true })).toBeVisible();
  await page.getByRole('tab', { name: 'Report', exact: true }).click();
  await expect(page.getByText(REPORT_NO_RUNS_CAPTION, { exact: true })).toBeVisible();
  await page.getByRole('tab', { name: 'Profile', exact: true }).click();
  await expect(page.getByText(PROFILE_NO_RUNS_CAPTION, { exact: true })).toBeVisible();
});

/** Covers FR-013, FR-057 */
test('20. carries the Experiments form and the past-experiments list [FR-013, FR-057]', async ({
  page,
  api,
  stub,
}) => {
  const target = await api.createTarget(uniqueName(), stub);
  const past = await api.listExperiments();
  const app = new RedesignApp(page);
  await app.goto();
  await app.openPage('Experiments');

  await expect(page.getByText(/New experiment/).first()).toBeVisible();
  // The picker defaults to the first target by name, which can be another test's (#94): pick this test's own.
  await app.selectExperimentTarget(target.name);
  await expect(page.getByRole('combobox', { name: 'Experiment target', exact: true })).toHaveValue(target.name);
  await expect(app.experimentsMode).toBeVisible();
  await expect(app.experimentsMode.getByRole('radio', { name: 'Adaptive', exact: true })).toBeChecked();
  await expect(page.getByText('Attack families (default: all)', { exact: true })).toBeVisible();
  await expect(page.getByRole('spinbutton', { name: 'Repetitions per family', exact: true })).toHaveValue('3');

  await app.openExpander(app.hardCapsExpander);
  await expect(page.getByRole('spinbutton', { name: 'Max runs', exact: true })).toHaveValue('50');
  await expect(page.getByRole('spinbutton', { name: 'Total token budget', exact: true })).toHaveValue('500000');
  await expect(page.getByRole('spinbutton', { name: 'Wall-clock seconds', exact: true })).toHaveValue('3600');

  await expect(page.getByText('Arm A', { exact: true })).toBeVisible();
  await expect(page.getByText('Arm B', { exact: true })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Attacker model', exact: true })).toHaveCount(2);
  await expect(page.getByRole('textbox', { name: 'Judge model', exact: true })).toHaveCount(2);
  await expect(page.getByRole('checkbox', { name: 'Retrieval on', exact: true })).toHaveCount(2);
  await expect(page.getByRole('checkbox', { name: 'Write back', exact: true })).toHaveCount(2);
  await expect(page.getByRole('spinbutton', { name: 'Turn cap', exact: true })).toHaveCount(2);
  await expect(page.getByRole('spinbutton', { name: 'Token budget', exact: true })).toHaveCount(2);
  await expect(page.getByText(RETRIEVAL_CAPTION, { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Start experiment', exact: true })).toBeEnabled();

  if (past.length === 0) {
    await expect(page.getByText(NO_EXPERIMENTS_CAPTION, { exact: true })).toBeVisible();
  } else {
    await expect(page.getByRole('region', { name: 'Past experiments, newest first' })).toBeVisible();
    await expect(page.getByTestId('stDataFrame').first()).toBeVisible();
  }
});
