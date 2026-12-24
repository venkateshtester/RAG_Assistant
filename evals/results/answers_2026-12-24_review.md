# Hand check: 10 answers

**Owner verdict (2026-12-24): all 10 answers correct.**

For each answer write: correct / partly / wrong, and why. A local model judging
itself is weak evidence; this sample is the real check (CLAUDE.md, Testing rules).

## q49 (out_of_scope): Which database does the backend use?

**Status:** out_of_scope  **Cited:** none  **Expected:** refusal  **Verifier:** None

> This question is outside the available knowledge base.

**Your verdict:** 

## q31 (plain): Which TV and appliance makers can I filter on?

**Status:** answered  **Cited:** FR-15  **Expected:** FR-15  **Verifier:** True

> You can filter electronics by the following brands: Samsung, LG, Panasonic, Toshiba, and Sony [FR-15].

**Your verdict:** 

## q11 (id): gap-3 severity

**Status:** answered  **Cited:** GAP-03  **Expected:** GAP-03  **Verifier:** True

> The severity of GAP-03 is High [GAP-03].

**Your verdict:** 

## q33 (plain): Which parts of the app were never actually tried out when this document was written?

**Status:** answered  **Cited:** p07  **Expected:** p07  **Verifier:** True

> The following items were not exercised when this document was written: signing in or out, registration, placing an order, submitting the checkout form, filter combinations, sort order, the chat assistant, and the practice toggles [p07].

**Your verdict:** 

## q06 (id): fr 33 acceptance criteria

**Status:** answered  **Cited:** FR-33  **Expected:** FR-33  **Verifier:** True

> The acceptance criteria for FR-33 is that direct visits redirect to the cart or checkout [FR-33]. Note: FR-33 is proposed, not observed in the app.

**Your verdict:** 

## q12 (id): What is the basis for FR-21 and why?

**Status:** answered  **Cited:** FR-21  **Expected:** FR-21  **Verifier:** True

> The basis for FR-21 is Proposed [FR-21]. This is because the link opens the shop home [FR-21].

**Your verdict:** 

## q44 (open_question): Which of the gaps are deliberate defects left for practice?

**Status:** undecided  **Cited:** oq01  **Expected:** oq01, p05  **Verifier:** True

> The document leaves it undecided which gaps are intentional practice defects [oq01].

**Your verdict:** 

## q45 (prose): What does it mean when a requirement's basis is Proposed?

**Status:** answered  **Cited:** FR-16, FR-35, BR-08, BR-05  **Expected:** t01-r07  **Verifier:** False

> When a requirement's basis is Proposed, it means the item is expected, not observed in the application [FR-16, FR-35, BR-08, BR-05].

**Your verdict:** 

## q15 (plain): Can people reach the shop pages without logging in?

**Status:** answered  **Cited:** FR-06  **Expected:** FR-06  **Verifier:** False

> No, the system shall block every shop page from signed-out users [FR-06]. The acceptance criteria for this is that opening a shop address while signed out redirects to sign-in [FR-06]. Note: FR-06 is proposed, not observed in the app.

**Your verdict:** 

## q20 (plain): What happens when I type laptop into the search box at the top of the page?

**Status:** out_of_scope  **Cited:** none  **Expected:** GAP-01, FR-09  **Verifier:** None

> This question is outside the available knowledge base.

**Your verdict:** 
