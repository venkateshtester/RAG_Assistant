// Step definitions of the module "Sign-in and session". Agent 3 adds them; two scenarios with the same words share one.
import { Given, Then, When } from '@cucumber/cucumber';
import { expect } from '@playwright/test';
import { testData } from '../data/testData';
import type { ShopWorld } from '../support/world';

When("Navigate to the sign in page", async function (this: ShopWorld) {
  await this.signInPage.open();
});

Then("The sign in form is displayed", async function (this: ShopWorld) {
  await expect(this.page).toHaveURL((url) => url.pathname + url.search === "/");
});

When("Enter the valid email and password", async function (this: ShopWorld) {
  await this.signInPage.loginEmailInput.fill(testData.VALID_EMAIL);
  await this.signInPage.loginPasswordInput.fill(testData.VALID_PASSWORD);
});

Then("The system accepts the input", async function (this: ShopWorld) {
  await expect(this.signInPage.loginEmailInput).toHaveValue(testData.VALID_EMAIL);
  await expect(this.signInPage.loginPasswordInput).toHaveValue(testData.VALID_PASSWORD);
});

When("Click the sign in button", async function (this: ShopWorld) {
  await this.signInPage.loginSubmitBtn.click();
});

Then("The shop home page is opened", async function (this: ShopWorld) {
  await expect(this.page).toHaveURL((url) => url.pathname + url.search === "/shop.php");
});

When("Enter a valid email address", async function (this: ShopWorld) {
  await this.signInPage.loginEmailInput.fill(testData.VALID_EMAIL);
});

Then("The email field accepts input", async function (this: ShopWorld) {
  await expect(this.signInPage.loginEmailInput).toHaveValue(testData.VALID_EMAIL);
});

When("Enter an incorrect password", async function (this: ShopWorld) {
  await this.signInPage.loginPasswordInput.fill(testData.WRONG_PASSWORD);
});

Then("The password field accepts input", async function (this: ShopWorld) {
  await expect(this.signInPage.loginPasswordInput).toHaveValue(testData.WRONG_PASSWORD);
});

Then("An error is shown", async function (this: ShopWorld) {
  await expect(this.signInPage.loginErrorMessage).toContainText("Invalid email or password!");
});

Then("The user is still on the sign-in page", async function (this: ShopWorld) {
  await expect(this.page).toHaveURL((url) => url.pathname + url.search === "/");
});
