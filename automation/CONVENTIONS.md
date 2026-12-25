# Script conventions

Agent 3 follows these, and so should people who edit its scripts.

- **One file per test case:** `tests/<area>/<test-case-id>.spec.ts`. The test title starts with the test case ID.
- **One `test.step` per manual step,** with the same number and words, so a failure points to the Excel row.
- **Page objects** in `pages/<Name>Page.ts` hold locators. The agent adds locators above the marker line and changes nothing else, so your own methods are safe.
- **Fixtures** in `fixtures/test.ts` give each test its page objects. This file is generated: do not edit it.
- **Locators:** `getByTestId` first, then role and name. CSS only when Playwright finds nothing better; it lowers the confidence score.
- **Test data** by name from `data/test-data.json`. Login details come from `.env`. No password in code.
- **Checks:** `expect` with auto-wait. No `waitForTimeout`.
- **Clean-up:** each test gets a fresh browser, and the shop keeps its cart in the browser, so nothing is left behind. A script that creates data on the server (registration, order) is flagged for the reviewer.
