// Step definitions of the module "Common". Agent 3 adds them; two scenarios with the same words share one.
import { Given, Then, When } from '@cucumber/cucumber';
import { expect } from '@playwright/test';
import { testData } from '../data/testData';
import type { ShopWorld } from '../support/world';

Given("the application is open", async function (this: ShopWorld) {
  await this.signInPage.open();
});
