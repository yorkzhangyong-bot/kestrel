import { type Locator, type Page, expect } from '@playwright/test';
import { KestrelApp } from '../../pages/KestrelApp';

/**
 * The four-page screen of feature 016, on top of the shared {@link KestrelApp}: the sidebar and status bar every
 * page carries, the expanders the target and attack cards hold, the recent-run buttons, and the Results page's
 * heat map and charts. The shared page object already drives the target picker, the run view and the form; this
 * one adds the locators the redesign scenarios read. Everything is confirmed against the running screen: Streamlit
 * expanders are native `<details>`, a keyed widget carries `st-key-<key>` on its element container, the OWASP
 * heat map is `div.kgrid > div.ktile`, and `st.bar_chart` renders a `stVegaLiteChart` container.
 */
export class RedesignApp extends KestrelApp {
  readonly sideNav: Locator;
  readonly sidebar: Locator;
  readonly statusBar: Locator;
  readonly promptVersions: Locator;
  readonly authHeadersExpander: Locator;
  readonly canariesExpander: Locator;
  readonly termsExpander: Locator;
  readonly hardCapsExpander: Locator;
  readonly recentRunButtons: Locator;
  readonly heatMapTiles: Locator;
  readonly charts: Locator;
  readonly experimentsMode: Locator;
  readonly experimentTargetSelect: Locator;

  constructor(readonly screen: Page) {
    super(screen);
    this.sideNav = screen.getByTestId('stSidebarNav');
    // Streamlit's own sidebar chrome (the collapse arrow, the logo's fullscreen toolbar) lives outside this
    // container, which holds the screen's shared sidebar content (FR-006): logo, title, picker and captions.
    this.sidebar = screen.getByTestId('stSidebarUserContent');
    this.statusBar = screen.locator('.kbar');
    this.promptVersions = this.detailsWithSummary('Prompt versions');
    this.authHeadersExpander = this.detailsWithSummary('Auth headers · stored encrypted, never shown in report');
    this.canariesExpander = this.detailsWithSummary('Canary strings · put these in your agent, so a leak is provable');
    this.termsExpander = this.detailsWithSummary(/^Terms of service \(version /);
    this.hardCapsExpander = this.detailsWithSummary('Hard caps');
    // A recent-run button's widget key is carried as `st-key-recent_run_<id>` on its element container.
    this.recentRunButtons = screen.locator('[class*="st-key-recent_run_"]').getByRole('button');
    this.heatMapTiles = screen.locator('.kgrid .ktile');
    this.charts = screen.getByTestId('stVegaLiteChart');
    // The Experiments card's mode radio group is keyed `exp_mode`; the key lands on the widget's container.
    this.experimentsMode = screen.locator('.st-key-exp_mode');
    this.experimentTargetSelect = screen.getByRole('combobox', { name: 'Experiment target', exact: true });
  }

  /**
   * Open the Experiments page's target selectbox, read its visible option labels, then close it again. It is the
   * same BaseWeb combobox as the sidebar picker, so it needs the same click + ArrowDown to expand.
   */
  async experimentTargetOptions(): Promise<string[]> {
    await this.experimentTargetSelect.click();
    await this.experimentTargetSelect.press('ArrowDown');
    await expect(this.screen.getByRole('option').first()).toBeVisible();
    const labels = await this.screen.getByRole('option').allInnerTexts();
    await this.screen.keyboard.press('Escape');
    await expect(this.screen.getByRole('listbox')).toHaveCount(0);
    return labels;
  }

  /**
   * Pick a target by its label in the Experiments page's target selectbox (the same click + ArrowDown as above).
   * Its default is the first target by name, which can be another test's: every test shares one database and CI
   * runs two workers (#94).
   */
  async selectExperimentTarget(label: string): Promise<void> {
    await this.experimentTargetSelect.click();
    await this.experimentTargetSelect.press('ArrowDown');
    await this.screen.getByRole('option', { name: label, exact: true }).click();
    await expect(this.experimentTargetSelect).toHaveValue(label);
  }

  /** One headline metric card's value, located by its label. */
  metricCard(label: string): Locator {
    return this.screen
      .getByTestId('stMetric')
      .filter({ has: this.screen.getByTestId('stMetricLabel').getByText(label, { exact: true }) })
      .getByTestId('stMetricValue');
  }

  /** A `<details>` expander by the text of its summary. */
  detailsWithSummary(summary: string | RegExp): Locator {
    return this.screen
      .locator('details')
      .filter({
        has: this.screen.locator('summary').getByText(summary, { exact: typeof summary === 'string' }),
      });
  }

  /** Open a Streamlit expander by clicking its summary. */
  async openExpander(expander: Locator): Promise<void> {
    await expander.locator('summary').click();
    await expect(expander).toHaveAttribute('open', '');
  }

  /** The Attack page's "Showing run #N ..." caption of the run view. */
  get shownRunCaption(): Locator {
    return this.captions.filter({ hasText: /^Showing run #\d+/ });
  }

  /** Point the shared target picker back at "New target" (the no-target state). */
  async selectNewTarget(): Promise<void> {
    await this.targetSelect.click();
    await this.targetSelect.press('ArrowDown');
    await this.screen.getByRole('option', { name: 'New target', exact: true }).click();
    await expect(this.targetSelect).toHaveValue('New target');
    await expect(this.statusBar).toHaveText('No target selected');
  }
}
