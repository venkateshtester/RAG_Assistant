import { After, Before, setDefaultTimeout, Status } from '@cucumber/cucumber';
import { chromium, devices } from '@playwright/test';
import type { ShopWorld } from './world';

setDefaultTimeout(60_000);

/** Every scenario gets its own fresh browser, so no scenario depends on another one. */
Before(async function (this: ShopWorld) {
  this.browser = await chromium.launch({ headless: !this.parameters.headed });
  this.context = await this.browser.newContext({ ...devices['Desktop Chrome'], baseURL: process.env.BASE_URL });
  await this.context.tracing.start({ screenshots: true, snapshots: true });
  this.page = await this.context.newPage();
});

/** A failed scenario leaves a screenshot in the report and a trace in test-results/. */
After(async function (this: ShopWorld, { pickle, result }) {
  try {
    if (this.page && result?.status !== Status.PASSED) {
      this.attach(await this.page.screenshot(), 'image/png');
      await this.context.tracing.stop({ path: `test-results/${pickle.name.split(' ')[0]}-trace.zip` });
    }
  } finally {
    await this.browser?.close();
  }
});
