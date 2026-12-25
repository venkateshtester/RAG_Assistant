import { expect, type Page } from '@playwright/test';

/** What every page object shares. */
export abstract class BasePage {
  abstract readonly path: string;

  constructor(readonly page: Page) {}

  /** Open the page and wait until the site's own "Checking your browser" page has passed. */
  async open(path = this.path): Promise<void> {
    await this.page.goto(path);
    await expect(this.page).not.toHaveTitle(/Checking your browser/, { timeout: 30_000 });
  }
}
