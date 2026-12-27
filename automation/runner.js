/**
 * Test runner, like TestRunner.java with @CucumberOptions.
 * Set the tags below, save, then run:   npm run runner
 * Or give the tags in the command:      npm run runner -- "@TC-FR01-01"
 */
const options = {
  // '@TC-FR01-01'                    one test case
  // '@TC-FR01-01 or @TC-FR01-02'     several test cases
  // '@FR-01 and @negative'           only scenarios with both tags
  // ''                               everything
  tags: '@TC-FR01-01',
  headed: true, // true = show the browser
  env: '', // 'dev', 'sit', 'uat': uses .env.dev, .env.sit, .env.uat. '' = .env
};

// ---- nothing to change below this line ----

async function main() {
  process.chdir(__dirname); // so it also works from the editor's Run button
  process.env.TEST_ENV ||= options.env; // TEST_ENV=uat npm run runner  goes before the line above
  const { loadConfiguration, loadSources, runCucumber } = await import('@cucumber/cucumber/api');

  const tags = process.argv.slice(2).join(' ') || options.tags;
  const { runConfiguration } = await loadConfiguration({
    profiles: options.headed ? ['default', 'headed'] : ['default'], // from cucumber.js
    provided: { tags },
  });

  // Cucumber calls a run with no scenarios a success. A mistyped tag must not look like a pass.
  const { plan, errors } = await loadSources(runConfiguration.sources);
  if (errors.length) throw new Error(errors.map((e) => `${e.uri}: ${e.message}`).join('\n'));
  if (!plan.length) throw new Error(`No scenario has the tags: ${tags || '(none given)'}`);

  console.log(`Environment: ${process.env.TEST_ENV || 'automation/.env'} (${process.env.BASE_URL})\nTags: ${tags || 'all'}`);
  for (const { name } of plan) console.log(`  ${name}`);

  const { success } = await runCucumber(runConfiguration);
  console.log(`\n${success ? 'PASSED' : 'FAILED'}. Report: npm run report`);
  process.exitCode = success ? 0 : 1;
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
