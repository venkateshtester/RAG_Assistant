# Test case rules (Agent 2: how to write steps and expected results)

## Enforced by code
- **R-T01** [code] Every test step has exactly one action and one expected result; a step line without both is dropped and logged.
- **R-T02** [code] Every step is tagged FSD, NOTE CN-x (a real note of this requirement), REVIEW or ASSUMED; any other tag becomes ASSUMED.
- **R-T03** [code] ASSUMED steps get the note: not in the current FSD; upload the earlier FSD or user guide for this area to confirm. They are listed in one Open item per requirement, for the Tester.
- **R-T06** [code] Every test case carries the Why of its condition, so the reviewer knows why it exists.
- **R-T08** [code] Text in quotes in a step must appear word for word in the requirement, a linked row, a note or a reviewer comment; otherwise the test case Needs clarification.
- **R-T09** [code] A condition that is Blocked or Needs clarification gets no steps: only a placeholder row that names its Open item. Steps are written once the item is answered and the requirement is re-approved.
- **R-T10** [code] A number in a step that is not in the sources and not a boundary next to a source number is flagged as test data chosen by the agent.
- **R-T11** [code] If a test case comes back without a title or steps, retry once; if there is still none, raise an Open item so a person writes it.
- **R-T16** [code] A test case the reviewer marked Accepted or Edited is reused for the same condition (same requirement, criterion and text) and not regenerated; Rejected is rewritten with the reviewer comment in the prompt; Unnecessary is not written again, and an Open item asks to delete the condition.
- **R-T17** [code] Open items keep a stable ID and live in data/open_items_register.jsonl across runs; a resolved item stays resolved, and a new answer for the same ID is imported as a correction, never dropped.
- **R-T18** [code] A step tagged FSD on a test case for a criterion that a change request wrote (a changed requirement's own criteria, or a CR-added requirement) is cited as that change request, for example CR-02, never as FSD. Steps resting on linked rows or notes keep their own tag.
- **R-T19** [code] Every open question of the document is one Open item (ID OQ02), at the top of the list: its Requirement ID column lists every requirement it affects, Blocks lists every condition it holds up, a change request that may answer it is said on the same row, and a question that affects no requirement is still listed. An answer becomes one note for all its requirements.

## Sent to the LLM
- **R-T04** [prompt+code] When in doubt, write a CLARIFY line instead of guessing; the test case becomes Needs clarification and the question goes to Open items.
- **R-T05** [prompt+code] Never write steps from an assumption. A conflict between the FSD and a note or reviewer comment becomes a CONFLICT line and an Open item, with no steps for that part.
- **R-T07** [prompt+code] Expected results come only from the acceptance criteria, linked rows, notes or reviewer comments; a second LLM call checks every non-ASSUMED step, and an unsupported one makes the test case Needs clarification.
- **R-T12** [prompt] Earlier steps set up the test; only the last steps check the condition. Keep each step to one action. The expected result of a setup step says only what that step itself shows; it never predicts the result being tested.
- **R-T14** [prompt+code] An ASSUMED step is not in the FSD, but its expected result must not contradict it; a second LLM call checks every ASSUMED step, and a contradiction makes the test case Needs clarification.
- **R-T15** [prompt+code] A second LLM call checks that each Draft test case's last step checks its condition; if not, the case Needs clarification and an Open item goes to the Tester; a case that also checks other things gets a note to split it.
- **R-T13** [prompt] Use the exact texts the sources give (messages, button names, totals); never paraphrase them.
