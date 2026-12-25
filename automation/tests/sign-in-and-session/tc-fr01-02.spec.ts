// agent-hash: 2d98af42d65e6d31
import { testData } from '../../data/testData';
import { test, expect } from '../../fixtures/test';

// TC-FR01-02 from testcases-2026-12-25-1328.xlsx, written by Agent 3.
// Condition: a user with an invalid password shows an error

test.describe("FR-01 Sign-in and session", () => {
  test("TC-FR01-02 Verify invalid password shows an error", { tag: ["@FR-01", "@negative"] }, async ({ signInPage, page }) => {
    await test.step("Setup: open the shop", async () => {
      await signInPage.open();
    });
    await test.step("1. Enter a valid email address", async () => {
      await signInPage.loginEmailInput.fill(testData.VALID_EMAIL);
      await expect(signInPage.loginEmailInput).toHaveValue(testData.VALID_EMAIL);
    });
    await test.step("2. Enter an incorrect password", async () => {
      await signInPage.loginPasswordInput.fill(testData.WRONG_PASSWORD);
      await expect(signInPage.loginPasswordInput).toHaveValue(testData.WRONG_PASSWORD);
    });
    await test.step("3. Click the sign in button", async () => {
      await signInPage.loginSubmitBtn.click();
      await expect(signInPage.loginErrorMessage).toContainText("Invalid email or password!");
    });
    await test.step("4. Verify the user remains on the sign-in page", async () => {
      await expect(page).toHaveURL((url) => url.pathname + url.search === "/");
    });
  });
});
