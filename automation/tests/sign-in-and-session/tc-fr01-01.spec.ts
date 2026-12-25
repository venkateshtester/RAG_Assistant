// agent-hash: af360e800c9c62bc
import { testData } from '../../data/testData';
import { test, expect } from '../../fixtures/test';

// TC-FR01-01 from testcases-2026-12-25-1328.xlsx, written by Agent 3.
// Condition: a user with valid email and password opens the shop home

test.describe("FR-01 Sign-in and session", () => {
  test("TC-FR01-01 Verify sign in with valid credentials opens shop home", { tag: ["@FR-01", "@positive"] }, async ({ signInPage, page }) => {
    await test.step("Setup: open the shop", async () => {
      await signInPage.open();
    });
    await test.step("1. Navigate to the sign in page", async () => {
      await signInPage.open();
      await expect(page).toHaveURL((url) => url.pathname + url.search === "/");
    });
    await test.step("2. Enter the valid email and password", async () => {
      await signInPage.loginEmailInput.fill(testData.VALID_EMAIL);
      await signInPage.loginPasswordInput.fill(testData.VALID_PASSWORD);
      await expect(signInPage.loginEmailInput).toHaveValue(testData.VALID_EMAIL);
      await expect(signInPage.loginPasswordInput).toHaveValue(testData.VALID_PASSWORD);
    });
    await test.step("3. Click the sign in button", async () => {
      await signInPage.loginSubmitBtn.click();
      await expect(page).toHaveURL((url) => url.pathname + url.search === "/shop.php");
    });
  });
});
