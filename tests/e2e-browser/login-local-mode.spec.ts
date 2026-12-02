import { test, expect, uniqueName } from './fixtures/kestrel';
import type { TargetDetail } from './fixtures/kestrel';
import { RedesignApp } from './pages/RedesignApp';

/**
 * Feature 017 (login and per-user targets) leaves local mode exactly as it was. The browser suite runs with
 * KESTREL_MODE=local on both servers (playwright.config.ts), so these scenarios cover the local-mode regression
 * surface only: the hosted login gate, per-user owner checks, the admin view and the demo are covered by the
 * AppTest, API and feature-e2e suites.
 */
const TAGLINE = 'Hunts the weak spots in your AI agent';
const LOGIN_TAGLINE = 'Red-team console for AI agents';
const NO_ACCESS_MESSAGE = 'This account has no access to Kestrel. Contact an administrator.';
const DEMO_BANNER = 'Demo mode: shared demo account';
const DEMO_TARGETS_NOTE =
  "This is a prepared example target. The demo account can't create, edit, test or delete targets.";
const ADMIN_TARGETS_NOTE = "You see all users' targets.";
const EXPERIMENTS_ADMIN_ONLY_NOTE = 'Experiments are available to admins only.';
const NAME_TAKEN = 'Another saved target already has this name.';

/** The labels of `targets` in a picker, restricted to the exact `name · url` shape this test owns. */
function ownSidebarLabels(options: string[], targets: TargetDetail[]): string[] {
  return options.filter((option) => targets.some((target) => option.startsWith(`${target.name} ·`)));
}

/** Covers FR-001, US5-AC1 */
test('1. opens the console directly without the login or no-access page [FR-001]', async ({ page }) => {
  const app = new RedesignApp(page);
  await app.goto();

  // The normal Attack page: exactly four pages, the no-target picker state and the disabled Run attack button.
  const links = app.sideNav.getByRole('link');
  await expect(links).toHaveCount(4);
  await expect(links.nth(0)).toHaveAccessibleName('Attack');
  await expect(links.nth(1)).toHaveAccessibleName('Results');
  await expect(links.nth(2)).toHaveAccessibleName('Experiments');
  await expect(links.nth(3)).toHaveAccessibleName('Targets');
  await expect(app.targetSelect).toBeVisible();
  const options = await app.targetOptions();
  expect(options[0]).toBe('New target');
  await expect(app.statusBar).toHaveText('No target selected');
  await expect(app.runButton).toBeVisible();
  await expect(app.runButton).toBeDisabled();

  // Neither the hosted login card nor the no-access page is rendered in local mode.
  await expect(page.getByText(LOGIN_TAGLINE, { exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Try the demo', exact: true })).toHaveCount(0);
  await expect(page.getByText(NO_ACCESS_MESSAGE, { exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Log out', exact: true })).toHaveCount(0);
});

/** Covers FR-017, FR-035, US5-AC1 */
test('2. keeps every page free of the email, Log out and demo banner in local mode [FR-017, FR-035]', async ({
  page,
  api,
  stub,
}) => {
  const target = await api.createTarget(uniqueName(), stub);
  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);

  const pages = [
    { name: 'Attack', marker: app.runButton },
    { name: 'Results', marker: app.runsTab },
    { name: 'Experiments', marker: app.experimentTargetSelect },
    { name: 'Targets', marker: app.displayName },
  ] as const;

  for (const { name, marker } of pages) {
    await app.openPage(name);
    await expect(app.sideNav).toBeVisible();
    await expect(app.sidebar.getByRole('img', { name: 'Kestrel logo' })).toBeVisible();
    await expect(app.sidebar.getByRole('heading', { name: 'Kestrel', exact: true })).toBeVisible();
    await expect(app.sidebar.getByText(TAGLINE, { exact: true })).toBeVisible();
    await expect(app.targetSelect).toBeVisible();
    await expect(app.targetSelect).toHaveValue(`${target.name} · ${target.url}`);

    // The signed-in email is an st.text; local mode has no identity, so the shared sidebar content has none.
    await expect(app.sidebar.getByTestId('stText')).toHaveCount(0);
    await expect(app.sidebar.getByRole('button', { name: 'Log out', exact: true })).toHaveCount(0);
    await expect(page.getByText(DEMO_BANNER, { exact: true })).toHaveCount(0);
    await expect(marker).toBeVisible();
  }
});

/** Covers FR-029, US3-AC8 */
test("3. keeps today's Targets page with no Owner column or admin and demo notes [FR-029]", async ({
  page,
  api,
  stub,
}) => {
  const target = await api.createTarget(uniqueName(), stub);
  const app = new RedesignApp(page);
  await app.goto();
  await app.selectTarget(target);
  await app.openPage('Targets');

  // Today's Targets page: the saved-targets table and the full form, with none of the hosted admin/demo surfaces.
  await expect(page.getByText('Saved targets', { exact: true })).toBeVisible();
  await expect(page.getByTestId('stDataFrame')).toHaveCount(1);
  await expect(page.getByTestId('stDataFrame').first()).toBeVisible();
  await expect(page.getByText(ADMIN_TARGETS_NOTE, { exact: true })).toHaveCount(0);
  await expect(page.getByText(DEMO_TARGETS_NOTE, { exact: true })).toHaveCount(0);
  await expect(page.getByText('Owner', { exact: true })).toHaveCount(0);

  await expect(app.displayName).toBeVisible();
  await expect(app.displayName).toHaveValue(target.name);
  await expect(app.testConnectionButton).toBeVisible();
  await expect(app.saveTargetButton).toBeVisible();
  await expect(app.deleteTargetButton).toBeVisible();
});

/** Covers FR-043, US3-AC8 */
test('4. keeps the plain name and url labels in the picker and Experiments in local mode [FR-043]', async ({
  page,
  api,
  stub,
}) => {
  const first = await api.createTarget(uniqueName(), stub);
  // A second endpoint on the same stub server keeps the two targets' URLs distinct.
  const second = await api.createTarget(uniqueName(), stub, { url: stub.url.replace(/\/chat$/, '/chat-two') });
  const targets = [first, second];
  const app = new RedesignApp(page);
  await app.goto();

  // The sidebar picker keeps the plain `name · url` label: no owner email and no ` · no owner` suffix.
  const options = await app.targetOptions();
  expect(options[0]).toBe('New target');
  expect(ownSidebarLabels(options, targets)).toEqual([
    `${first.name} · ${first.url}`,
    `${second.name} · ${second.url}`,
  ]);
  for (const target of targets) {
    const own = options.filter((option) => option.startsWith(`${target.name} ·`));
    expect(own).toEqual([`${target.name} · ${target.url}`]);
    expect(own[0]).not.toContain('@');
    expect(own[0]).not.toContain(' · no owner');
  }

  // A label never changes between passes: the same two labels come back after a page switch.
  await app.openPage('Results');
  await app.openPage('Attack');
  const afterSwitch = await app.targetOptions();
  for (const target of targets) {
    const own = afterSwitch.filter((option) => option.startsWith(`${target.name} ·`));
    expect(own).toEqual([`${target.name} · ${target.url}`]);
  }

  // The Experiments selectbox keeps today's name-only label, never `name · url` and never an owner extension.
  await app.openPage('Experiments');
  const experimentOptions = await app.experimentTargetOptions();
  for (const target of targets) {
    expect(experimentOptions).toContain(target.name);
    expect(experimentOptions).not.toContain(`${target.name} · ${target.url}`);
    expect(experimentOptions.filter((option) => option.startsWith(`${target.name} ·`))).toHaveLength(0);
  }
});

/** Covers FR-023, US5-AC1 */
test('5. local mode still refuses a duplicate target name [FR-023]', async ({ page, api, stub }) => {
  const target = await api.createTarget(uniqueName(), stub);
  const duplicateCase = target.name.toUpperCase();
  const app = new RedesignApp(page);
  await app.goto();
  await app.openPage('Targets');
  await app.selectNewTarget();

  await app.displayName.fill(duplicateCase);
  await app.endpointUrl.fill(stub.url);
  await app.endpointUrl.blur();
  await app.testConnectionButton.click();
  await expect(app.alerts.filter({ hasText: /Connection works · status 200/ })).toBeVisible();

  await app.setPermission(true);
  await app.saveTargetButton.click();
  await expect(app.alerts.filter({ hasText: NAME_TAKEN })).toBeVisible();
  await expect(app.alerts.filter({ hasText: 'Target saved.' })).toHaveCount(0);

  // No second target was written: the local name rule is global and case-insensitive.
  const matches = (await api.listTargets()).filter(
    (candidate) => candidate.name.toLowerCase() === duplicateCase.toLowerCase(),
  );
  expect(matches).toHaveLength(1);
  expect(matches[0].id).toBe(target.id);
  expect((await api.getTarget(target.id)).name).toBe(target.name);

  // The existing target's picker label is unchanged.
  const options = await app.targetOptions();
  expect(options).toContain(`${target.name} · ${target.url}`);
});

/** Covers FR-030, US3-AC8 */
test('6. keeps Experiments available in local mode with no admin-only note [FR-030]', async ({
  page,
  api,
  stub,
}) => {
  await api.createTarget(uniqueName(), stub);
  const names = (await api.listTargets()).map((target) => target.name);
  const app = new RedesignApp(page);
  await app.goto();
  await app.openPage('Experiments');

  await expect(page.getByText(/New experiment/).first()).toBeVisible();
  await expect(app.experimentTargetSelect).toBeVisible();
  await expect(app.experimentsMode).toBeVisible();
  await expect(app.experimentsMode.getByRole('radio', { name: 'Adaptive', exact: true })).toBeChecked();
  await expect(page.getByRole('spinbutton', { name: 'Repetitions per family', exact: true })).toBeVisible();

  // The target picker keeps today's name-only label in local mode.
  const selected = await app.experimentTargetSelect.inputValue();
  expect(names).toContain(selected);
  expect(selected).not.toContain(' · ');
  await expect(page.getByRole('button', { name: 'Start experiment', exact: true })).toBeEnabled();

  await expect(page.getByText(EXPERIMENTS_ADMIN_ONLY_NOTE, { exact: true })).toHaveCount(0);
});
