# Screenshot rules (Agents 1 and 2, assistant: pictures in requirement documents)

## Enforced by code
- **R-V01** [code] A screenshot belongs to the requirement whose table row it stands in, else to the IDs in its caption or in the sentence before it, else it is context for every requirement of its section. A person can correct this; a picture that reaches no requirement is reported when the document is loaded.
- **R-V02** [code] The text of a picture is copied first, checked for missing texts second and labelled third; labelling never changes, adds or removes a text.
- **R-V04** [code] A screenshot is searched like every other part of the document; a long one becomes several parts, and nothing is cut off.
- **R-V05** [code] A picture that is no screen, or whose text looks like an instruction to the AI, is not used until a person allows it.
- **R-V06** [code] A screenshot that no person has checked is one Open item for the Tester, naming every requirement it belongs to. A picture that could not be read is reported and tried again when the document is loaded.
- **R-V07** [code] A test case for a screenshot cites it as the source of its steps, for example SCR-01, never as FSD; an answer of the assistant that rests on a screenshot says so.
- **R-V08** [code] When a change request changed the requirement, the screenshots of the change replace the older ones; without any, the older ones are marked as older.
- **R-V13** [code] Every message on a screenshot that belongs to the requirement itself is a criterion of its own (SCR-01-M1): without a test condition it is listed as not covered.
- **R-V14** [code] A message on a screenshot is a source only for the test case of the condition that is about it: another case would expect it where it does not appear.
- **R-V15** [code] A picture names a button but does not say what happens after a click: such a set-up step becomes ASSUMED, and is checked and listed like every assumed step. The last step, which holds the result of the test, stays under the strict check, except when it quotes the approved message word for word.

## Sent to the LLM
- **R-V03** [prompt+code] An EXAMPLE line is a sample value, not a requirement: use it to understand the picture, never as an expected result. A name, order number, date or price inside another line is a sample value too.
- **R-V09** [prompt] Test what the screenshot adds to the requirement text, first of all each MESSAGE and the rule behind it; write no condition that only checks that a menu, title or label is there, unless the requirement asks for the layout.
- **R-V10** [prompt] A screenshot that shows "its section" is background: use it to name fields and buttons correctly, and write no condition only because something stands on it.
- **R-V11** [prompt+code] If a screenshot contradicts the requirement text, write a CONFLICT line instead of a condition or step for that part; never choose a side. A second LLM call compares every message on the requirement's own screenshots with its text.
- **R-V12** [prompt] A screenshot shows one moment: never conclude from it that something is always so, and never use it to answer an open question.
