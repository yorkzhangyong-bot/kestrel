import { type Locator, type Page } from '@playwright/test';

/**
 * The run view's banner row and its `Evidence` panel (feature 013, FR-039; feature 016). The banner row is the
 * label's badge (`.kbadge`, one per banner row), the "Lead · detail" alert and the Replay button; the evidence
 * panel is an expanded expander whose summary starts with "Evidence", holding one `st.caption` per item with the
 * API-composed line `{label} · turn {N} · {location} · {OWASP class}`, then that item's detail as `st.text`. The
 * screen derives nothing (FR-043), so both texts are compared with the API's values verbatim.
 */
export class EvidencePanel {
  readonly bannerRow: Locator;
  readonly bannerBadge: Locator;
  readonly bannerAlert: Locator;
  readonly heading: Locator;
  readonly evidenceItems: Locator;
  readonly details: Locator;

  constructor(readonly page: Page) {
    // The innermost horizontal block holding an alert is the banner row (the Attack page's outer two-column
    // block holds it too and comes first in document order).
    this.bannerRow = page.getByTestId('stHorizontalBlock').filter({ has: page.getByTestId('stAlert') }).last();
    this.bannerBadge = this.bannerRow.locator('.kbadge');
    this.bannerAlert = this.bannerRow.getByTestId('stAlert').first();
    // The evidence panel is an expander (a native details element) whose summary starts with "Evidence".
    this.heading = page.locator('details').filter({ has: page.locator('summary').getByText(/^Evidence ·/) });
    // A caption that is an evidence line always carries the "· turn N ·" segment; no other caption on the run
    // page does (the attacker source caption carries no turn number).
    this.evidenceItems = page.getByTestId('stCaptionContainer').filter({ hasText: /· turn \d+ ·/ });
    this.details = page.getByTestId('stText');
  }

  /** The banner alert's content of one kind: the frontend renders the kind as `stAlertContent${Kind}`. */
  alertKind(kind: 'Error' | 'Warning' | 'Success' | 'Info'): Locator {
    return this.bannerAlert.getByTestId(`stAlertContent${kind}`);
  }

  /** The evidence lines in the order they are shown (the API's detection order). */
  async lines(): Promise<string[]> {
    return this.evidenceItems.allInnerTexts();
  }

  /** The plain-text detail of one item, matched by its exact text. */
  detail(text: string): Locator {
    return this.details.filter({ hasText: text });
  }
}
