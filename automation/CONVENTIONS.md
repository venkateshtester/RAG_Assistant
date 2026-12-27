# Script conventions

Agent 4 follows these, and so should people who edit its scripts.

- **One feature file per module:** `features/<module>.feature`. **Each test case is its own scenario** in it. The scenario name starts with the test case ID. `# Step 3` is step 3 in the Excel.
- **Words of the test case:** `When` is the test step, `Then` is its expected result. No code and no locators in a feature.
- **Tags:** requirement, type, module and test case, for example `@FR-01 @positive @sign-in-and-session @TC-FR01-01`.
- **Step definitions** in `steps/<module>.steps.ts`. Two scenarios with the same words share one definition. If the same words need other code, the new step gets the test case behind it: `Click Add (TC-FR05-02, step 1)`.
- **Page classes** in `pages/<Name>Page.ts` hold locators. The agent adds locators above the marker line and changes nothing else, so your own methods are safe.
- **World and hooks** in `support/`: `world.ts` gives each step its page classes (generated: do not edit it), `hooks.ts` opens a fresh browser per scenario.
- **Locators:** `getByTestId` first, then role and name. CSS only when Playwright finds nothing better; it lowers the confidence score.
- **Test data** by name from `data/test-data.json`. Login details and the address come from `.env`, or from `.env.uat` with `TEST_ENV=uat`. No password in code.
- **Checks:** `expect` with auto-wait. No `waitForTimeout`.
- **Clean-up:** each test gets a fresh browser, and the shop keeps its cart in the browser, so nothing is left behind. A script that creates data on the server (registration, order) is flagged for the reviewer.
- **Downloaded files:** `this.files.arrived("orders.csv")` takes the file of the step, `this.files.matchesPage({ columns: [...], key: "Order ID" })` compares it with the table on the page. The comparison is the Python code in `src/file_check`, so the machine needs `uv`. Files of a run are in `test-results/<test case>-files/`.
