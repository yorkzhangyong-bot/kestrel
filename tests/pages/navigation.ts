import { type Locator, type Page, expect } from '@playwright/test';

/** The four pages of Kestrel's screen (feature 016), by the title `st.navigation` renders in the sidebar. */
export type PageName = 'Attack' | 'Results' | 'Experiments' | 'Targets';

/**
 * The sidebar navigation link of a page. Streamlit renders the page icon as an `aria-hidden` material icon, so
 * the link's accessible name is the page title alone, and it marks the active page with `aria-current="page"`.
 */
export function navLink(page: Page, name: PageName): Locator {
  return page.getByTestId('stSidebarNav').getByRole('link', { name, exact: true });
}

/**
 * An element each page renders on every pass, whatever the session holds: the link's `aria-current` flips as soon
 * as the navigation starts, before the page's own script has drawn anything, so a helper that reads the page
 * right after the click has to wait for this marker too.
 */
function pageMarker(page: Page, name: PageName): Locator {
  switch (name) {
    case 'Attack':
      return page.getByRole('button', { name: 'Run attack', exact: true });
    case 'Results':
      return page.getByRole('tab', { name: 'Runs', exact: true });
    case 'Experiments':
      // The result card and the form fields depend on the session; the Mode radio group is keyed `exp_mode`
      // and Streamlit puts the key on its container, present whenever a saved target exists.
      return page.locator('.st-key-exp_mode');
    case 'Targets':
      return page.getByRole('textbox', { name: 'Display name', exact: true });
  }
}

/**
 * Open a page through its sidebar link and wait until Streamlit marks it active and has drawn it. Already on that
 * page (and drawn): nothing is clicked, so the session's widgets keep their state and no extra rerun is triggered.
 */
export async function openPage(page: Page, name: PageName): Promise<void> {
  const link = navLink(page, name);
  const marker = pageMarker(page, name);
  await expect(link).toBeVisible();
  if ((await link.getAttribute('aria-current')) !== 'page') {
    await link.click();
    await expect(link).toHaveAttribute('aria-current', 'page');
  }
  await expect(marker).toBeVisible();
}
