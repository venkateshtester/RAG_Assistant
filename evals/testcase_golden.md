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
reviewed: yes
C | positive | AC1 | quantity 1 is accepted | the lower limit is inside the range | none
C | boundary | AC1 | quantity 0 is rejected | just below the lower limit must fail | none
C | boundary | AC1 | a quantity equal to the maximum is accepted | the upper limit is inside the range | oq02
C | boundary | AC1 | a quantity one above the maximum is rejected | just above the upper limit must fail | oq02
C | negative | AC1 | a decimal quantity such as 1.5 is rejected | only whole numbers are allowed | none
C | negative | GAP-04 | quantity 100,000 is rejected | GAP-04 shows it is accepted today; whether it breaks the limit depends on the maximum | oq02
GAP | how the user enters the quantity (stepper or text box) is not described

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

## FR-13
reviewed: no
C | positive | AC1 | the filter offers five price bands covering $0 to $500 | the criterion names five bands | none
C | positive | AC2 | choosing a band shows only products priced inside it | the core filter rule | none
C | boundary | AC2 | a product priced exactly on a band edge appears in <UNDEFINED: which band> | band edges are not defined | none
GAP | the five band ranges are not listed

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
reviewed: yes
C | positive | AC1 | an empty required field shows its message at that field | the message must appear at the field | none
C | positive | AC1 | the message clears as soon as the user types in the field | the criterion says it clears on typing | none
C | negative | AC1 | an invalid PIN shows a message at the PIN field | what counts as a valid PIN depends on whether addresses are Indian | oq04
GAP | what counts as an invalid value for each field (email, mobile, PIN) is not defined
GAP | the message text for each field is not given

## BR-05
reviewed: yes
C | positive | AC1 | a 6-digit PIN is accepted for an Indian address | the core rule | none
C | boundary | AC1 | a 5-digit PIN is rejected for an Indian address | just below the required length | none
C | boundary | AC1 | a 7-digit PIN is rejected for an Indian address | just above the required length | none
C | negative | AC1 | a 6-character PIN that contains a letter is rejected for an Indian address | the PIN must be digits only | none
C | positive | AC1 | a PIN for a non-Indian address is <UNDEFINED: checked or not> | the rule covers only Indian addresses | oq04
> Check: my view is that lines 1–4 are testable whatever oq04's answer is, because they all use an Indian address. Gemma Blocks them. Under your rule R-A14, mark them oq04 if you find them questionable.

## BR-07
reviewed: yes
C | positive | AC1 | with one product at quantity 3 the badge shows 1 | the badge counts lines, not units | none
C | positive | AC1 | with two different products the badge shows 2 | each line counts once | none
