# Domain view rules (Agent 2, before and while writing test cases)

The domain file is chosen by DOMAIN in config (see domains/README.md).

## Enforced by code
- **R-D01** [code] The domain checklist is domains/<DOMAIN>.md; a broken point line or a duplicate point ID stops the run.
- **R-D02** [code] Only points whose area words appear in the requirement's section title, or whose area is all, are used for that requirement; at most 10.
- **R-D05** [code] A point ID in a reply that was not sent for this requirement is dropped and logged.

## Sent to the LLM
- **R-D03** [prompt+code] The domain view never adds a test case and never supplies an expected result; domain points are kept out of the sources the verifier checks (R-T07), so an expected result that rests only on a domain point is flagged.
- **R-D04** [prompt+code] A point the sources do not answer (gap) or go against (conflict) becomes an Open item for the PO that names its point ID; covered and not-applicable points add nothing.
- **R-D06** [prompt+code] While writing a test case, the agent may use the matching points to choose test data, preconditions and step wording; the points it used are named in the test case Notes.
- **R-D07** [prompt] When unsure whether a point concerns this requirement, mark it not applicable; ask only about what this requirement itself describes.
