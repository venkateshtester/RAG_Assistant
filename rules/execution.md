# Execution rules (Agent 3: run a test case and record its result)

Scope: `docs/scope_execution_agent.md`. Doing and checking a step follows the rules in `scripts.md`.

## Enforced by code
- **R-E01** [code] A test case runs only when Functional_Execution is Yes on every one of its steps. A partly marked case is not run and is named in the report.
- **R-E02** [code] A backup in `output/history` is never executed: its test cases may be out of date.
- **R-E03** [code] Pass needs every step done and a check on the page for every part of every expected result. The model alone never gives a Pass.
- **R-E04** [code] Fail needs a difference that code itself sees (another page, or a quoted message that is missing) and that is still there after a second look. When only the model sees a difference, the result is Pending.
- **R-E05** [code] A case with a precondition that is not known to hold never fails: a difference may come from the missing setup, so the result is Pending.
- **R-E06** [code] Everything between Pass and Fail is Pending Result Verification, with the reason. When the site, the browser or the model does not work, the case is Not run.
- **R-E07** [code] After every step a screenshot is saved before any question is asked, so a message that disappears is still on it.
- **R-E08** [code] After a Fail, or a step that could not be done, the later steps are Not run.
- **R-E09** [code] In the Excel the agent writes only Execution Date, Result and Status, and empties Execution_Review for a new result. It changes no test case and never raises a defect; a person does.
- **R-E10** [code] When a whole step says to go to one page the site map knows, code opens it without asking the model.
- **R-E11** [code] A result a person entered or marked Changed is never replaced. That includes the Result of a single step, and a result whose run is not in the run history. When a new run disagrees with it, the agent says so.
- **R-E12** [code] A result is written only to the test case as it was executed: when its steps, precondition or test data changed since, it has to run again.
- **R-E13** [code] A precondition with a recipe in `automation/conventions.json` (`setups`) is set up by code after the sign-in, and counts only when the page proves it. The whole sentence must fit the recipe: "A product over $500 is in the cart" does not get just any product.
- **R-E14** [code] A recipe that does not work makes the case Pending at most, never Fail, and the report says what went wrong: the feature behind the precondition may itself be broken.
- **R-E15** [code] After typing, the agent leaves the field (Tab), as a person does. Many pages take a value over only then: the cart total did not change while the cursor was still in the quantity field, which looked like a defect.
- **R-E16** [code] Every result names the environment it comes from (`Agent run <run> on uat.`). A result from another environment replaces the one in the Excel, and the agent says so, also when a person had reviewed it.
- **R-E17** [code] A named environment (`--env uat`) uses only its own address and login. A missing value stops the run; it is never taken from another environment.
