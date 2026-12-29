# Test design rules

These rules make the agents behave like an experienced tester. Both agents load them on
every run, so a new rule takes effect on the next run without any code change.

| File | Applies to |
|---|---|
| `analysis.md` | Agent 1, Requirement Analysis: which test conditions to write |
| `test_cases.md` | Agent 2, Test Case: how to write steps and expected results |
| `execution.md` | Agent 3, Functional Execution: how a test case gets Pass, Fail or Pending |
| `scripts.md` | Agent 4, Test Script: how to turn a test case into a Playwright script |
| `files.md` | Agents 3 and 4: how a downloaded file is compared with the application |
| `screenshots.md` | Agents 1 and 2, and the assistant: how a screenshot in a requirements document is read and used |
| `use_cases.md` | Agents 1 and 2: documents whose requirements are use cases, views or batch jobs |
| `test_data.md` | Agents 1 and 2: records from the test database |
| `team.md` | All agents. **Add your team's rules here.** |

## Rule format
One rule per line, exactly like this:

```
- **R-X01** [kind] The rule, in one plain sentence.
```

- **ID:** a unique ID. Team rules use `R-TEAM01`, `R-TEAM02` and so on. A duplicate ID stops the agent at start-up.
- **kind** says who enforces the rule:
  - `[prompt]`: the rule is sent to the LLM with every request. The verifier and the evals check that the LLM followed it.
  - `[code]`: Python code enforces it, so the LLM cannot skip it. A test fails until code that names the rule ID exists. Ask a developer before you add one.
  - `[prompt+code]`: both.
- **(planned):** you can write it after the kind, for example `[code] (planned)`. It marks a rule for a step that is not built yet. Planned rules are listed but not yet applied.

A line that starts like a rule but breaks this format stops the agent with an error, so a typo is never ignored without notice.

## Keep rules short
Every `[prompt]` rule is sent with every requirement. Long rule lists slow the model down and can crowd out the requirement text. If the prompt grows too large, `LLMClient` refuses it with an error.

Rules are configuration, reviewed in git like code. Documents and context notes are different: they are untrusted data, and no instruction inside them is ever followed (R-A26).
