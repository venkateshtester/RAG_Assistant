# Golden test conditions (Agent 1 analysis eval)

Drafted by Claude (not gemma) on 2026-12-24. **The owner corrects and approves each requirement.**
A requirement counts in the eval only once its `reviewed:` line says `yes`.

Format: the same lines the agent writes (rules/analysis.md):

    C | type | covers | condition | why | depends

The status follows from the line:
- `depends` set to an open question id means **Blocked**.
- `<UNDEFINED: ...>` with no open question means **Needs clarification**.
- Anything else is **Draft**.

`GAP` lines are knowledge gaps a tester would raise. Lines starting with `>` are notes to the reviewer, and the eval ignores them.

What the eval will compare (per requirement):
- the criteria covered
- the number of conditions per type
- which conditions are Blocked or Need clarification
- the conditions the agent wrote that are not in the golden set (candidate "unnecessary" cases)

## FR-24
reviewed: no
C | positive | AC1 | quantity 1 is accepted | the lower limit is inside the range | none
C | boundary | AC1 | quantity 0 is rejected | just below the lower limit must fail | none
C | boundary | AC1 | quantity 10 is accepted | the upper limit is inside the range | none
C | boundary | AC1 | quantity 11 is rejected | just above the upper limit must fail | none
C | negative | AC1 | a decimal quantity such as 1.5 is rejected | only whole numbers are allowed | none
C | negative | GAP-04 | quantity 100,000 is rejected | GAP-04 shows it is accepted today; the maximum is 10 | none
GAP | how the user enters the quantity (stepper or text box) is not described
> Updated 2026-12-25: CR-02 and note CN-001 set the maximum to 10, so nothing waits for an answer any more. The old entry was approved while the maximum was undecided. Please check it.
> Check: in the review file you answered "accept 100,000" for FR-24. That contradicts CR-02 (1 to 10). This key follows CR-02.

## FR-06
reviewed: yes
C | positive | AC1 | a signed-out user opening the shop home address is redirected to sign-in | the core rule | none
C | positive | AC1 | a signed-out user opening a deep link (cart, checkout or product page) is redirected to sign-in | the rule covers every shop page, not only the home page | none
C | negative | AC1 | a signed-in user opening the same addresses is not redirected | the rule must not block signed-in users | none
GAP | the full list of shop pages is not given
> Check: the third line has no explicit criterion. It is the other side of the signed-in/signed-out state rule, which is why you said "both, where necessary". Keep it or remove it?

## FR-23
reviewed: no
C | positive | AC1 | changing the quantity updates the line total and cart total at once | the core criterion; increase and decrease are the same flow | none
C | negative | AC2 | a negative quantity is rejected | the criterion forbids negative values | none
C | boundary | AC2 | quantity 0 is <UNDEFINED: accepted, rejected or removes the item> | 0 is the edge of "negative" and its behaviour is not stated | none
> Check: FR-24 says the minimum is 1, but FR-23 is not linked to FR-24 in the document. Should zero follow FR-24 (rejected), or stay a clarification?

## FR-22
reviewed: yes
C | positive | AC1 | each line total equals price × quantity | the core calculation | none
C | positive | AC2 | with two or more items the cart total equals the sum of the line totals | the total must add up across lines | none
> Note: "remove" is in the requirement statement but has no criterion here. FR-25 covers it.

## FR-15
reviewed: no
C | positive | AC1 | the brand filter offers Samsung, LG, Panasonic, Toshiba and Sony | the criterion names five brands | none
C | positive | AC1 | choosing a brand shows only products of that brand | the core filter rule | none
GAP | whether two brands can be chosen together is not stated
> Added 2026-12-25 in place of FR-13, which CR-03 withdrew. Please check it.

## FR-26
reviewed: yes
C | positive | AC1 | an empty cart shows "Your Cart is Empty", total $0 and a Start Shopping button | the criterion lists all three | none
C | positive | AC1 | removing the last item shows the empty-cart state | the state must also appear when the cart becomes empty, not only when it starts empty | none
GAP | where the Start Shopping button leads is not given

## FR-28
reviewed: no
C | positive | AC1 | the order can be submitted with all eight required fields filled | the core criterion | none
C | negative | AC1 | submitting with one required field empty is blocked, checked for each of the eight fields | every field is required | none
C | positive | AC2 | the order can be submitted with the middle name left empty | middle name is optional | none

## FR-29
reviewed: no
C | positive | AC1 | an empty required field shows its message at that field | the message must appear at the field | none
C | positive | AC1 | the message clears as soon as the user types in the field | the criterion says it clears on typing | none
C | negative | AC1 | an invalid PIN shows a message at the PIN field | the requirement covers invalid fields too; addresses are Indian (CN-003), so a PIN has 6 digits (BR-05) | none
GAP | what counts as an invalid value for each field (email, mobile, PIN) is not defined
GAP | the message text for each field is not given
> Updated 2026-12-25: you answered "India only" (CN-003), so the PIN line no longer waits for an answer. Please check it.

## BR-05
reviewed: no
C | positive | AC1 | a 6-digit PIN is accepted for an Indian address | the core rule | none
C | boundary | AC1 | a 5-digit PIN is rejected for an Indian address | just below the required length | none
C | boundary | AC1 | a 7-digit PIN is rejected for an Indian address | just above the required length | none
C | negative | AC1 | a 6-character PIN that contains a letter is rejected for an Indian address | the PIN must be digits only | none
> Updated 2026-12-25: you answered "India only" (CN-003), so the line about non-Indian addresses is gone. Please check it.

## BR-07
reviewed: yes
C | positive | AC1 | with one product at quantity 3 the badge shows 1 | the badge counts lines, not units | none
C | positive | AC1 | with two different products the badge shows 2 | each line counts once | none
