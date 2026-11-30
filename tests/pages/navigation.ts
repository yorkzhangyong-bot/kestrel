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
 * Open a page through its sidebar link and wait until Streamlit marks it active. Already on that page: nothing
 * is clicked, so the session's widgets keep their state and no extra rerun is triggered.
 */
export async function openPage(page: Page, name: PageName): Promise<void> {
  const link = navLink(page, name);
  await expect(link).toBeVisible();
  if ((await link.getAttribute('aria-current')) === 'page') {
    return;
  }
  await link.click();
  await expect(link).toHaveAttribute('aria-current', 'page');
}
