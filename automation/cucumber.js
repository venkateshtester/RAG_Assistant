const path = require('path');

// Before any step file is loaded: the login details and BASE_URL.
require('dotenv').config({ path: path.resolve(__dirname, '.env'), quiet: true });

const common = {
  requireModule: ['tsx/cjs'], // runs TypeScript directly
  require: ['support/*.ts', 'steps/*.steps.ts'],
  retry: 0, // a flaky script must show up as failing, not be hidden by a retry
  parallel: 0, // the shop is a shared public demo site: one browser at a time
};

module.exports = {
  default: { ...common, format: ['progress', 'html:cucumber-report/index.html'] },
  headed: { worldParameters: { headed: true } }, // together with default: -p default -p headed
  agent: common, // Agent 3's own test runs: they leave your report alone
};
