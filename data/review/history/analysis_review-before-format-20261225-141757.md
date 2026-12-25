# Analysis review (Agent 1 output, reviewed by a person)

For each requirement: edit or delete condition lines, add lines in the same format, write
guidance on comment: lines, then set reviewed: yes. Only reviewed requirements get test cases.
- last column: none, clarify (Needs clarification) or blocked: <the open question it waits for>.
  To unblock a line, answer its question in the Excel Open items (Answer column).
- SUGGEST lines are ideas outside the criteria; turn one into a C line to keep it as a condition.
- Lines starting with > are the agent's notes; they are ignored when read back.
- criterion: lines record the text the conditions were written against. Do not edit them.

## FR-24
reviewed: no
version: 4
fingerprint: 256f804af8
rules: c09d1b90
changed: requirement facts changed; notes: CN-001 answers oq02; your v3 review was carried forward
criterion: AC1 | Only whole numbers from 1 to 10 are accepted
criterion: AC2 | 0, 11 and decimals are rejected
criterion: GAP-04 | Quantity of 100,000 is accepted (total $15000000, no separators)
criterion: CN-001 | Q: What is the maximum quantity per item? CR-02 changed FR-24 while this question is still open: "What is the maximum quantity per item?". If CR-02 answers it, write the answer in the Answer column of that question in Open items; until then the conditions that wait for it stay Blocked. A: 10 items [from OI-9052a]
open questions: none
C | negative | GAP-04 | a quantity of 100,000 is accepted | the specific behavior described in GAP-04 must be tested | none
> FR-24-C1 Draft. Kept from your v3 review. It was Blocked on the open question "What is the maximum quantity per item?", now answered by CN-001: check it against the answer. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | a quantity of 1 is accepted | the lower limit must be accepted | none
> FR-24-C2 Draft. Kept from your v3 review. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | a quantity of 10 is accepted | the upper limit must be accepted | none
> FR-24-C3 Draft. Kept from your v3 review. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC2 | a quantity of 0 is rejected | the lower limit must be rejected | none
> FR-24-C4 Draft. Kept from your v3 review. Covers changed AC1 -> AC2: the criteria were split. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC2 | a quantity of 11 is rejected | just above the upper limit must be rejected | none
> FR-24-C5 Draft. Kept from your v3 review. Covers changed AC1 -> AC2: the criteria were split. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC2 | a quantity of 0.5 is rejected | a non-whole number must be rejected | none
> FR-24-C6 Draft. Kept from your v3 review. Covers changed AC1 -> AC2: the criteria were split. Test data chosen by the agent (not in the FSD): 0.5 Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
SUGGEST | Over the limit of 6 conditions, review: a quantity of 10.1 is rejected (why: a non-whole number must be rejected)
GAP | the exact behavior for quantities greater than the maximum (e.g., error message) is not specified
GAP | the exact behavior for quantities less than 1 (other than 0) is not specified
CONFLICT | The requirement states the limit is 1 to 10, but GAP-04 suggests 100,000 might be accepted.
comment:

## FR-06
reviewed: no
version: 4
fingerprint: aafbdede37
rules: c09d1b90
changed: requirement facts changed; notes: CN-002 answers oq03
criterion: AC1 | Opening a shop address while signed out redirects to sign-in
criterion: CN-002 | Q: Should the shop collect payment, tax or shipping? A: no [from OI-f1e4a]
open questions: none
C | positive | AC1 | a signed-out user opening a shop address is redirected to sign-in | the core functionality must work as described | none
> FR-06-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the exact redirection URL or behavior is not specified
GAP | the specific definition of a "shop page" is not provided
comment:

## FR-22
reviewed: yes
version: 2
fingerprint: 73c60acdbc
rules: 0879d979
changed: requirement facts changed
C | positive | AC1 | the line total is calculated correctly for a single item | to verify the basic calculation | none
> FR-22-C1 Draft. 
C | positive | AC1 | the line total is calculated correctly when quantity is greater than one | to verify multiplication with a multiplier | none
> FR-22-C2 Draft. 
C | positive | AC2 | the cart total is calculated correctly when there is only one item | to verify the summation with a single element | none
> FR-22-C3 Draft. 
C | positive | AC2 | the cart total is calculated correctly when there are multiple items | to verify the summation of multiple elements | none
> FR-22-C4 Draft. 
GAP | the exact format of the displayed line total is not given
GAP | the exact format of the displayed cart total is not given
comment:

## FR-26
reviewed: yes
version: 2
fingerprint: a1c50b6c59
rules: 0879d979
changed: requirement facts changed; your v1 review was carried forward
C | positive | AC1 | the empty cart message is displayed | the required text must be shown | none
> FR-26-C1 Draft. Kept from your v1 review.
C | positive | AC2 | the total is displayed as $0 | the required total must be shown | none
> FR-26-C2 Draft. Kept from your v1 review. Covers changed AC1 -> AC2: the criteria were split.
C | positive | AC3 | the "Start Shopping" button is displayed | the required action button must be shown | none
> FR-26-C3 Draft. Kept from your v1 review. Covers changed AC1 -> AC3: the criteria were split.
GAP | the visual appearance of the empty-cart state is not specified
comment: AC1-"Cart is empty" message should be shown
comment:

## BR-07
reviewed: no
version: 2
fingerprint: 547a8bcc42
rules: 0879d979
changed: requirement facts changed
C | positive | AC1 | the cart badge displays the count of distinct items | to verify the core functionality | none
> BR-07-C1 Draft. 
GAP | the exact display format of the cart badge is not given
comment:

## CR-01
reviewed: no
version: 1
fingerprint: eccaaa248b
rules: bcc21ca1
changed: first analysis
criterion: AC1 | Code SAVE10 takes 10% off the cart total
criterion: AC2 | an unknown code shows 'Invalid coupon' and the total stays the same
C | positive | AC1 | applying SAVE10 reduces the total by 10% | the specific discount mechanism must work | none
> CR-01-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | the reduced total is correctly calculated | the calculation logic must be verified | none
> CR-01-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC2 | applying an unknown code displays 'Invalid coupon' | the specific error message must be shown | none
> CR-01-C3 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC2 | the cart total remains unchanged when an unknown code is applied | the state must not change on failure | none
> CR-01-C4 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the exact input field or mechanism to apply the coupon is not specified
GAP | the behavior when a code is applied but the discount is zero is not specified
comment:

## FR-13
reviewed: yes
version: 1
fingerprint: 5616565d09
rules: bcc21ca1
changed: first analysis
> Open item: [change request] FR-13 was withdrawn by CR-03. No analysis and no new test cases; any earlier test cases for it are obsolete.
comment:

## FR-23
reviewed: yes
version: 1
fingerprint: 6f08b5badd
rules: c09d1b90
changed: first analysis
criterion: AC1 | Totals update at once
criterion: AC2 | Negative values are rejected
open questions: none
C | positive | AC1 | changing the quantity updates the total immediately | the core functionality must work as described | none
> FR-23-C1 Draft. 
C | negative | AC2 | entering a negative quantity is rejected | the negative constraint must be enforced | none
> FR-23-C2 Draft. 
GAP | the specific mechanism for updating the total is not described
GAP | the exact error message for rejecting negative values is not described
comment:

## FR-25
reviewed: yes
version: 1
fingerprint: 079b5fcdf0
rules: c09d1b90
changed: first analysis
criterion: AC1 | Row disappears
criterion: AC2 | total and badge update
open questions: none
C | positive | AC1 | the row is removed from the display | the primary success path must work | none
> FR-25-C1 Draft. 
C | positive | AC2 | the total updates after removal | the financial calculation must be correct | none
> FR-25-C2 Draft. 
C | positive | AC2 | the badge updates after removal | the quantity indicator must reflect the change | none
> FR-25-C3 Draft. 
GAP | the specific mechanism to remove an item is not described
GAP | the expected state of the total and badge after removal is not described
comment:

## FR-27
reviewed: yes
version: 1
fingerprint: 606d1c8d1c
rules: c09d1b90
changed: first analysis
criterion: AC1 | Items remain after refresh
open questions: none
C | positive | AC1 | items in the cart are present after a page refresh | the core functionality must work as described | none
> FR-27-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the mechanism used to keep the cart state (e.g., session, database) is not specified
comment:

## FR-01
reviewed: yes
version: 1
fingerprint: 7b1697b2b1
rules: c09d1b90
changed: first analysis
criterion: AC1 | Valid details open the shop home
criterion: AC2 | Invalid details show an error and keep the user on the page
open questions: none
C | positive | AC1 | a user with valid email and password opens the shop home | the successful path must be tested | none
> FR-01-C1 Draft. 
C | negative | AC2 | a user with an invalid password shows an error | the failure path must be tested | none
> FR-01-C2 Draft. 
C | negative | AC2 | a user with an invalid email shows an error | the failure path must be tested | none
> FR-01-C3 Draft. 
GAP | the exact error message shown for invalid details is not specified
comment:

## FR-02
reviewed: yes
version: 1
fingerprint: 008dd7a19e
rules: c09d1b90
changed: first analysis
criterion: AC1 | Both fields fill with the published demo account
open questions: none
C | positive | AC1 | both fields are filled with the published demo account | the core functionality must work as described | none
> FR-02-C1 Draft. 
GAP | the specific values of the published demo account are not given
comment:

## FR-03
reviewed: no
version: 1
fingerprint: c2b5c27c72
rules: c09d1b90
changed: first analysis
criterion: AC1 | Toggle changes masking
criterion: AC2 | Remembered user stays signed in after restart
open questions: none
C | positive | AC1 | the password visibility toggle shows the password when activated | the core functionality of showing the password must work | none
> FR-03-C1 Draft. 
C | positive | AC1 | the password visibility toggle masks the password when deactivated | the core functionality of hiding the password must work | none
> FR-03-C2 Draft. 
C | positive | AC2 | a user who selects "Remember me" remains signed in after a system restart | the persistence mechanism must function after a reboot | none
> FR-03-C3 Draft. 
GAP | the specific mechanism or criteria for "stays signed in after restart" is not defined
GAP | the exact behavior when "Remember me" is unchecked is not defined
comment:  not needed

## FR-04
reviewed: yes
version: 1
fingerprint: ee5cdb6252
rules: c09d1b90
changed: first analysis
criterion: AC1 | Register link opens a form that creates an account
open questions: none
C | positive | AC1 | clicking the registration link opens the registration form | the primary function must work | none
> FR-04-C1 Draft. 
GAP | the exact text or location of the registration link is not given
comment:

## FR-05
reviewed: yes
version: 1
fingerprint: 424f3753cd
rules: c09d1b90
changed: first analysis
criterion: AC1 | Logout ends the session and returns to sign-in
open questions: none
C | positive | AC1 | the user is returned to the sign-in page after requesting logout | the primary success path must be tested | none
> FR-05-C1 Draft. 
C | positive | AC1 | the user's session is terminated after requesting logout | the core function of logout must be verified | none
> FR-05-C2 Draft. 
GAP | the specific mechanism or state change that constitutes "ending the session" is not defined
comment:

## FR-07
reviewed: yes
version: 1
fingerprint: fb9a91fe20
rules: c09d1b90
changed: first analysis
criterion: AC1 | Each Shop Now link opens its category
open questions: none
C | positive | AC1 | clicking a Shop Now link opens the corresponding category page | the basic functionality must work | none
> FR-07-C1 Draft. 
GAP | the exact behavior when a Shop Now link is clicked (e.g., new tab, same tab) is not specified
GAP | the content or URL structure of the opened category page is not specified
comment:

## FR-08
reviewed: yes
version: 1
fingerprint: 0196a2dafd
rules: c09d1b90
changed: first analysis
criterion: AC1 | All controls work at desktop and mobile widths
open questions: none
C | positive | AC1 | the header displays the logo on desktop view | the basic functionality must be verified | none
> FR-08-C1 Draft. 
C | positive | AC1 | the header displays the logo on mobile view | the basic functionality must be verified | none
> FR-08-C2 Draft. 
C | positive | AC1 | the menu is functional on desktop view | the basic functionality must be verified | none
> FR-08-C3 Draft. 
C | positive | AC1 | the menu is functional on mobile view | the basic functionality must be verified | none
> FR-08-C4 Draft. 
C | positive | AC1 | the cart badge is visible on desktop view | the basic functionality must be verified | none
> FR-08-C5 Draft. 
C | positive | AC1 | the cart badge is visible on mobile view | the basic functionality must be verified | none
> FR-08-C6 Draft. 
SUGGEST | Over the limit of 6 conditions, review: the logout control is present on desktop view (why: the basic functionality must be verified)
SUGGEST | Over the limit of 6 conditions, review: the logout control is present on mobile view (why: the basic functionality must be verified)
SUGGEST | Over the limit of 6 conditions, review: the search control is functional on desktop view (why: the basic functionality must be verified)
SUGGEST | Over the limit of 6 conditions, review: the search control is functional on mobile view (why: the basic functionality must be verified)
GAP | the specific behavior of "working" for each control (e.g., menu dropdown, search submission) is not defined
GAP | the exact visual representation of the header elements (e.g., logo size, cart badge count display) is not defined
comment:

## FR-09
reviewed: yes
version: 1
fingerprint: 8c46cc176d
rules: c09d1b90
changed: first analysis
criterion: AC1 | A product term lists matching shop products
criterion: GAP-01 | Header search for “laptop” leaves the shop and shows no results on the main website
open questions: none
C | positive | AC1 | searching for a valid product term returns matching products | the core functionality must work as described | none
> FR-09-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | searching for a non-existent product term returns no results | the system must handle zero matches correctly | none
> FR-09-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | searching with special characters returns no results | the system must handle invalid input gracefully | none
> FR-09-C3 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | searching with an empty term returns no results | the system must handle empty input | none
> FR-09-C4 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
> Open item: [uncovered criterion] GAP-01 of FR-09 has no test condition: Header search for “laptop” leaves the shop and shows no results on the main website. Add a condition in the review file, or write why it needs no test.
GAP | the expected behavior when a search term matches zero products is not specified
GAP | the exact mechanism of how the search results are displayed is not specified
comment:

## FR-10
reviewed: yes
version: 1
fingerprint: ccb25d78d0
rules: c09d1b90
changed: first analysis
criterion: AC1 | All fields present for all 85 products
open questions: none
C | positive | AC1 | all 85 products are listed with all specified fields | the core functionality must work for the expected volume | none
> FR-10-C1 Draft. 
GAP | the exact format or display requirements for each field (image, name, price, attributes, category) are not given
comment:

## FR-11
reviewed: yes
version: 1
fingerprint: 668d38b86c
rules: c09d1b90
changed: first analysis
criterion: AC1 | Count equals the visible cards after search or filter
open questions: none
C | positive | AC1 | the displayed count matches the number of visible product cards after a search | the core functionality must work as described | none
> FR-11-C1 Draft. 
C | positive | AC1 | the displayed count matches the number of visible product cards after a filter | the core functionality must work as described | none
> FR-11-C2 Draft. 
GAP | the exact mechanism for displaying the count (e.g., location, format) is not specified
comment:

## FR-12
reviewed: yes
version: 1
fingerprint: 1a25c88ced
rules: c09d1b90
changed: first analysis
criterion: AC1 | Clothing: Formal, Footwear
criterion: AC2 | Electronics: Mobile, Laptop, Fridge, TV, Monitor
open questions: none
C | positive | AC1 | filtering by 'Formal' type shows clothing items | to verify the positive path for AC1 | none
> FR-12-C1 Draft. 
C | positive | AC1 | filtering by 'Footwear' type shows clothing items | to verify the positive path for AC1 | none
> FR-12-C2 Draft. 
C | positive | AC2 | filtering by 'Mobile' type shows electronics items | to verify the positive path for AC2 | none
> FR-12-C3 Draft. 
C | positive | AC2 | filtering by 'Laptop' type shows electronics items | to verify the positive path for AC2 | none
> FR-12-C4 Draft. 
C | positive | AC2 | filtering by 'Fridge' type shows electronics items | to verify the positive path for AC2 | none
> FR-12-C5 Draft. 
C | positive | AC2 | filtering by 'TV' type shows electronics items | to verify the positive path for AC2 | none
> FR-12-C6 Draft. 
SUGGEST | Over the limit of 6 conditions, review: filtering by 'Monitor' type shows electronics items (why: to verify the positive path for AC2)
SUGGEST | Over the limit of 6 conditions, review: filtering by a type not listed in AC1 yields no results (why: to test invalid input for AC1)
SUGGEST | Over the limit of 6 conditions, review: filtering by a type not listed in AC2 yields no results (why: to test invalid input for AC2)
GAP | the expected behavior when no items match a filter is not specified
GAP | the exact mechanism or UI for applying the filter is not specified
comment:

## FR-14
reviewed: yes
version: 1
fingerprint: 111e739184
rules: c09d1b90
changed: first analysis
criterion: AC1 | Sizes S to XXL
criterion: AC2 | Black, White, Red, Blue, Green
open questions: none
C | positive | AC1 | filtering by size S is successful | the minimum allowed size must work | none
> FR-14-C1 Draft. 
C | positive | AC1 | filtering by size XXL is successful | the maximum allowed size must work | none
> FR-14-C2 Draft. 
C | negative | AC1 | filtering by a size outside S to XXL is rejected | invalid sizes must be handled | none
> FR-14-C3 Draft. 
C | positive | AC2 | filtering by colour Black is successful | one of the allowed colours must work | none
> FR-14-C4 Draft. 
C | positive | AC2 | filtering by colour Green is successful | the maximum allowed colour must work | none
> FR-14-C5 Draft. 
C | negative | AC2 | filtering by a colour not in the list is rejected | invalid colours must be handled | none
> FR-14-C6 Draft. 
GAP | the exact mechanism for filtering (e.g., AND/OR logic between size and colour) is not specified
GAP | the expected behavior when no items match the filter criteria is not specified
comment:

## FR-15
reviewed: yes
version: 1
fingerprint: 8877954e74
rules: c09d1b90
changed: first analysis
criterion: AC1 | Samsung, LG, Panasonic, Toshiba, Sony
open questions: none
C | positive | AC1 | filtering by Samsung returns only Samsung products | to verify the functionality for a specific brand | none
> FR-15-C1 Draft. 
C | positive | AC1 | filtering by LG returns only LG products | to verify the functionality for a specific brand | none
> FR-15-C2 Draft. 
C | positive | AC1 | filtering by Panasonic returns only Panasonic products | to verify the functionality for a specific brand | none
> FR-15-C3 Draft. 
C | positive | AC1 | filtering by Toshiba returns only Toshiba products | to verify the functionality for a specific brand | none
> FR-15-C4 Draft. 
C | positive | AC1 | filtering by Sony returns only Sony products | to verify the functionality for a specific brand | none
> FR-15-C5 Draft. 
GAP | the exact behavior when no products match the selected brand is not specified
GAP | the mechanism to select a brand for filtering is not specified
comment:

## FR-16
reviewed: yes
version: 1
fingerprint: 4196de3785
rules: c09d1b90
changed: first analysis
criterion: AC1 | Any value within a group, all groups together
open questions: none
C | positive | AC1 | combining any values from all groups results in a successful search | the core functionality must work as described | none
> FR-16-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the definition of a "group" is not provided
GAP | the expected outcome of a successful search (e.g., a list of results) is not provided
comment:

## FR-17
reviewed: yes
version: 1
fingerprint: ae6990c3b3
rules: c09d1b90
changed: first analysis
criterion: AC1 | A term with no match shows “No products found” and a count of 0
open questions: none
C | positive | AC1 | searching with a term that yields no results shows "No products found" | the required behavior for zero results must be verified | none
> FR-17-C1 Draft. 
C | positive | AC1 | searching with a term that yields zero products shows a count of 0 | the required behavior for zero results must be verified | none
> FR-17-C2 Draft. 
GAP | the exact mechanism for searching (e.g., exact match, partial match) is not specified
GAP | the required behavior when a match is found is not specified
comment:

## FR-18
reviewed: yes
version: 1
fingerprint: e945bbe05c
rules: c09d1b90
changed: first analysis
criterion: AC1 | Order matches the chosen option
open questions: none
C | positive | AC1 | sorting by price in ascending order results in correct order | checks one valid sorting option | none
> FR-18-C1 Draft. 
C | positive | AC1 | sorting by price in descending order results in correct order | checks the other valid sorting option for price | none
> FR-18-C2 Draft. 
C | positive | AC1 | sorting by name in ascending order results in correct order | checks one valid sorting option | none
> FR-18-C3 Draft. 
C | positive | AC1 | sorting by name in descending order results in correct order | checks the other valid sorting option for name | none
> FR-18-C4 Draft. 
GAP | the definition of "correct order" is not provided
comment:

## FR-19
reviewed: yes
version: 1
fingerprint: 940ace5875
rules: c09d1b90
changed: first analysis
criterion: AC1 | Name and price match the listing
criterion: GAP-08 | The product description checked (Black T-Shirt) is placeholder text
open questions: none
C | positive | AC1 | the product name matches the listing name | the core requirement must be met | none
> FR-19-C1 Draft. 
C | positive | AC1 | the product price matches the listing price | the core requirement must be met | none
> FR-19-C2 Draft. 
> Open item: [uncovered criterion] GAP-08 of FR-19 has no test condition: The product description checked (Black T-Shirt) is placeholder text. Add a condition in the review file, or write why it needs no test.
GAP | the exact format or constraints for the name and price are not given
comment:

## FR-20
reviewed: yes
version: 1
fingerprint: 294db59118
rules: c09d1b90
changed: first analysis
criterion: AC1 | Cart badge updates without a page reload
criterion: GAP-09 | Product page has no size, colour or quantity choice
open questions: none
C | positive | AC1 | the cart badge updates when the product is added | to verify the core functionality | none
> FR-20-C1 Draft. 
> Open item: [uncovered criterion] GAP-09 of FR-20 has no test condition: Product page has no size, colour or quantity choice. Add a condition in the review file, or write why it needs no test.
GAP | the specific mechanism or indicator of the cart badge update is not given
comment:

## FR-21
reviewed: no
version: 1
fingerprint: e524969830
rules: c09d1b90
changed: first analysis
criterion: AC1 | Go To Back opens the previous listing
open questions: none
C | positive | AC1 | Go To Back successfully navigates to the previous listing | the primary function must work as described | none
> FR-21-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the exact mechanism or label of "Go To Back" is not specified
GAP | the expected behavior when there is no previous listing is not specified
comment:

## FR-28
reviewed: yes
version: 2
fingerprint: e7bcdb9df1
rules: c09d1b90
changed: requirement facts changed; notes: CN-002 answers oq03, CN-003 answers oq04; your v1 review was carried forward
criterion: AC1 | First name, last name, email, mobile, address, state, city, PIN required
criterion: AC2 | middle name optional
criterion: CN-002 | Q: Should the shop collect payment, tax or shipping? A: no [from OI-f1e4a]
criterion: CN-003 | Q: Are addresses India only? A: yes [from OI-0fe0e]
open questions: none
C | positive | AC1 | all required billing fields are successfully collected | to verify the mandatory fields are present | none
> FR-28-C1 Draft. Kept from your v1 review. It was Blocked on the open question "Are addresses India only?", now answered by CN-003: check it against the answer.
C | positive | AC2 | the middle name field can be left empty | to verify the optional nature of the middle name | none
> FR-28-C2 Draft. Kept from your v1 review.
C | negative | AC1 | the system rejects submission if any required field is missing | to test the validation logic for required fields | none
> FR-28-C3 Draft. Kept from your v1 review.
GAP | the specific format or constraints for each required field (e.g., email format, PIN length) are not given
GAP | the acceptable values or formats for state and city are not given
GAP | the specific validation rules for the address field are not given
GAP | the system behavior when the address is outside the scope defined in the open question "Are addresses India only?" is not given
comment: approved by update (Venkatesh, PO, 2026-12-25): v1 was approved and the changes come from answered Open items; check the new test cases in the Excel
comment:

## FR-29
reviewed: yes
version: 2
fingerprint: fe762d7bbb
rules: c09d1b90
changed: requirement facts changed; notes: CN-003 answers oq04; your v1 review was carried forward
criterion: AC1 | Message appears at the field and clears on typing
criterion: CN-003 | Q: Are addresses India only? A: yes [from OI-0fe0e]
open questions: none
C | positive | AC1 | an error message appears when a field is missing | the basic functionality must work | none
> FR-29-C1 Draft. Kept from your v1 review.
C | positive | AC1 | the error message disappears when the field is typed into | the field state transition must be correct | none
> FR-29-C2 Draft. Kept from your v1 review.
GAP | the exact text of the error message is not given
GAP | the specific validation rules for each field are not given
GAP | the behavior when multiple fields are missing simultaneously is not given
comment: approved by update (Venkatesh, PO, 2026-12-25): v1 was approved and the changes come from answered Open items; check the new test cases in the Excel
comment:

## FR-30
reviewed: no
version: 2
fingerprint: ba8d8b810d
rules: c09d1b90
changed: requirement facts changed; notes: CN-002 answers oq03
criterion: AC1 | Matches the cart
criterion: CN-002 | Q: Should the shop collect payment, tax or shipping? A: no [from OI-f1e4a]
open questions: none
C | positive | AC1 | the order total matches the items in the cart | the core functionality must work as described | none
> FR-30-C1 Draft. 
GAP | the exact display format of the order total is not given
GAP | the exact display format of the items is not given
comment:

## FR-31
reviewed: no
version: 1
fingerprint: 1f9d98577e
rules: c09d1b90
changed: first analysis
criterion: AC1 | Every value matches the form
criterion: GAP-03 | Opening confirm.php directly shows “undefined” in every field and an active Place Order button
open questions: none
C | positive | AC1 | all entered values are displayed correctly for review | the basic functionality must work | none
> FR-31-C1 Draft. 
C | negative | AC1 | a value that was not entered is not displayed | only entered data should be shown | none
> FR-31-C2 Draft. 
C | positive | AC1 | the Place Order button is active when details are entered | the system must allow ordering when data is present | none
> FR-31-C3 Draft. 
> Open item: [uncovered criterion] GAP-03 of FR-31 has no test condition: Opening confirm.php directly shows “undefined” in every field and an active Place Order button. Add a condition in the review file, or write why it needs no test.
GAP | the exact fields that must be shown for review are not specified
GAP | the behavior when confirm.php is opened directly is not specified
comment:

## FR-32
reviewed: no
version: 2
fingerprint: 2cd413ddd6
rules: c09d1b90
changed: requirement facts changed; notes: CN-002 answers oq03
criterion: AC1 | Confirmation with an order reference
criterion: AC2 | cart is emptied
criterion: CN-002 | Q: Should the shop collect payment, tax or shipping? A: no [from OI-f1e4a]
open questions: none
C | positive | AC1 | an order reference is displayed upon successful order placement | the primary success path must be tested | none
> FR-32-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC2 | the shopping cart is empty after successful order placement | the state change after purchase must be verified | none
> FR-32-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the exact format or structure of the order reference is not given
GAP | the specific state of the cart (e.g., is it cleared or just marked as 'purchased') is not given
comment:

## FR-33
reviewed: no
version: 1
fingerprint: 96d58d5bed
rules: c09d1b90
changed: first analysis
criterion: AC1 | Direct visits redirect to the cart or checkout
criterion: GAP-02 | Checkout opens with an empty cart and a $0 total
criterion: GAP-03 | Opening confirm.php directly shows “undefined” in every field and an active Place Order button
open questions: none
C | positive | AC1 | a direct visit to the checkout page redirects to the cart page | the system must handle direct access to the checkout flow | none
> FR-33-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | a direct visit to the cart page redirects to the checkout page | the system must handle direct access to the cart flow | none
> FR-33-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | the system prevents checkout if the cart is empty | the core requirement is to prevent checkout without a cart | clarify
> FR-33-C3 Needs clarification. CLARIFICATION: the agent marked a dependency (gap-02) that is not a linked open question. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect. Listed in Open items: FR-33-OI-5ed8a
C | negative | AC1 | the system prevents checkout if billing details are missing | the core requirement is to prevent checkout without billing details | clarify
> FR-33-C4 Needs clarification. CLARIFICATION: the agent marked a dependency (gap-03) that is not a linked open question. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect. Listed in Open items: FR-33-OI-39635
> Open item: [uncovered criterion] GAP-02 of FR-33 has no test condition: Checkout opens with an empty cart and a $0 total. Add a condition in the review file, or write why it needs no test.
> Open item: [uncovered criterion] GAP-03 of FR-33 has no test condition: Opening confirm.php directly shows “undefined” in every field and an active Place Order button. Add a condition in the review file, or write why it needs no test.
GAP | the specific redirection behavior (cart or checkout) is not defined
GAP | the exact state of the "Place Order" button when billing details are missing is not defined
comment:

## FR-34
reviewed: no
version: 1
fingerprint: 369dc82f9e
rules: c09d1b90
changed: first analysis
criterion: AC1 | Its cart matches the site cart
criterion: AC2 | messages up to 300 characters
open questions: none
C | positive | AC1 | the assistant correctly reflects the current state of the site cart | to ensure data consistency between systems | none
> FR-34-C1 Draft. 
C | positive | AC2 | the assistant accepts messages with exactly 300 characters | to test the upper bound of the character limit | none
> FR-34-C2 Draft. 
C | negative | AC2 | the assistant rejects messages with more than 300 characters | to test the upper bound rejection condition | none
> FR-34-C3 Draft. 
C | negative | AC2 | the assistant accepts messages with less than 300 characters | to ensure functionality for shorter inputs | none
> FR-34-C4 Draft. 
GAP | the specific mechanism for "finding products" is not defined
GAP | the specific mechanism for "managing the cart" is not defined
GAP | the specific mechanism for "placing an order" is not defined
GAP | the expected behavior when the assistant's cart state conflicts with the site cart is not defined
comment:

## FR-35
reviewed: no
version: 1
fingerprint: a1f9960b52
rules: c09d1b90
changed: first analysis
criterion: AC1 | No order without an explicit yes
open questions: none
C | positive | AC1 | the assistant asks for confirmation before placing an order | the core requirement is to confirm before ordering | none
> FR-35-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | the assistant does not place an order if the user responds with anything other than explicit yes | the negative path of the confirmation must be tested | none
> FR-35-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the definition of "explicit yes" is not given
comment:

## FR-36
reviewed: no
version: 1
fingerprint: 90f374b52f
rules: c09d1b90
changed: first analysis
criterion: AC1 | Each toggles on and off without breaking the flow
open questions: none
C | positive | AC1 | toggling the locator inspector on and off does not break the flow | verifies basic functionality of the tool | none
> FR-36-C1 Draft. 
C | positive | AC1 | toggling dark mode on and off does not break the flow | verifies basic functionality of the mode switch | none
> FR-36-C2 Draft. 
C | positive | AC1 | toggling challenge mode on and off does not break the flow | verifies basic functionality of the mode switch | none
> FR-36-C3 Draft. 
GAP | the specific behavior when a toggle is in an intermediate state is not defined
GAP | the visual state change for each toggle (e.g., color change) is not defined
comment:

## BR-01
reviewed: no
version: 1
fingerprint: c0365bd034
rules: c09d1b90
changed: first analysis
criterion: AC1 | Catalogue holds 85 products: Men 20, Women 20, Kids 20, Electronics 25
open questions: none
C | positive | AC1 | the catalogue contains exactly 85 products | the total count must match the requirement | none
> BR-01-C1 Draft. 
C | positive | AC1 | the catalogue contains exactly 20 Men products | the specific count for Men must be correct | none
> BR-01-C2 Draft. 
C | positive | AC1 | the catalogue contains exactly 20 Women products | the specific count for Women must be correct | none
> BR-01-C3 Draft. 
C | positive | AC1 | the catalogue contains exactly 20 Kids products | the specific count for Kids must be correct | none
> BR-01-C4 Draft. 
C | positive | AC1 | the catalogue contains exactly 25 Electronics products | the specific count for Electronics must be correct | none
> BR-01-C5 Draft. 
GAP | the definition of a "product" is not given
GAP | the mechanism to verify the product count is not given
comment:

## BR-02
reviewed: no
version: 1
fingerprint: 232ebcda9e
rules: c09d1b90
changed: first analysis
criterion: AC1 | Each product has a unique ID
open questions: none
C | positive | AC1 | a product with a unique ID is created successfully | the basic requirement must be met | none
> BR-02-C1 Draft. 
C | negative | AC1 | creating a product with a duplicate ID fails | the uniqueness constraint must be enforced | none
> BR-02-C2 Draft. 
GAP | the format or structure of the unique ID is not specified
comment:

## BR-03
reviewed: no
version: 1
fingerprint: 5377c532e2
rules: c09d1b90
changed: first analysis
criterion: AC1 | Email must have the form name@domain.tld
open questions: none
C | positive | AC1 | a valid email address in the form name@domain.tld is accepted | the basic valid case must pass | none
> BR-03-C1 Draft. 
C | negative | AC1 | an email missing the '@' symbol is rejected | the required symbol must be present | none
> BR-03-C2 Draft. 
C | negative | AC1 | an email missing the domain part is rejected | the domain must be present after '@' | none
> BR-03-C3 Draft. 
C | negative | AC1 | an email missing the top-level domain (tld) is rejected | the tld must be present after the last dot | none
> BR-03-C4 Draft. 
C | negative | AC1 | an email with invalid characters is rejected | only allowed characters should be used | none
> BR-03-C5 Draft. 
GAP | the minimum length of the local part (name) is not specified
GAP | the minimum length of the domain name is not specified
GAP | the minimum length of the tld is not specified
comment:

## BR-04
reviewed: no
version: 1
fingerprint: fbf14773ea
rules: c09d1b90
changed: first analysis
criterion: AC1 | Mobile number must be exactly 10 digits
open questions: none
C | positive | AC1 | a 10-digit mobile number is accepted | the required format must pass | none
> BR-04-C1 Draft. 
C | negative | AC1 | a 9-digit mobile number is rejected | just below the required length must fail | none
> BR-04-C2 Draft. 
C | negative | AC1 | an 11-digit mobile number is rejected | just above the required length must fail | none
> BR-04-C3 Draft. 
GAP | the acceptable character set for the mobile number is not given
comment:

## BR-05
reviewed: no
version: 2
fingerprint: f6dbeaba7a
rules: c09d1b90
changed: requirement facts changed; notes: CN-003 answers oq04
criterion: AC1 | PIN code must be exactly 6 digits, if addresses are Indian
criterion: GAP-06 | PIN code has no format or length check
criterion: CN-003 | Q: Are addresses India only? A: yes [from OI-0fe0e]
open questions: none
C | positive | AC1 | a 6-digit PIN code is accepted when the address is Indian | the primary acceptance condition must be tested | none
> BR-05-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | a 5-digit PIN code is rejected when the address is Indian | the lower boundary failure must be tested | none
> BR-05-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | a 7-digit PIN code is rejected when the address is Indian | the upper boundary failure must be tested | none
> BR-05-C3 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
> Open item: [uncovered criterion] GAP-06 of BR-05 has no test condition: PIN code has no format or length check. Add a condition in the review file, or write why it needs no test.
GAP | the specific format validation mechanism for the PIN code is not described
GAP | the expected behavior when the address is NOT Indian is not defined
comment:

## BR-06
reviewed: no
version: 2
fingerprint: 4e7085f034
rules: c09d1b90
changed: requirement facts changed; notes: CN-002 answers oq03
criterion: AC1 | Order total = sum of price × quantity, with no tax or shipping
criterion: CN-002 | Q: Should the shop collect payment, tax or shipping? A: no [from OI-f1e4a]
open questions: none
C | positive | AC1 | the order total is calculated as the sum of price multiplied by quantity | to verify the core calculation logic | none
> BR-06-C1 Draft. 
GAP | the required precision for the order total (e.g., two decimal places) is not specified
comment:

## BR-08
reviewed: no
version: 1
fingerprint: 86facc3e6c
rules: c09d1b90
changed: first analysis
criterion: AC1 | An advertised discount must show in the product price
criterion: GAP-05 | Banners promise 20% to 60% off, but product prices show no discount
open questions: none
C | positive | AC1 | the product price reflects the advertised discount | the core functionality must work as described | none
> BR-08-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | the product price does not reflect the advertised discount when a discount is present | the system must handle the absence of the expected display | clarify
> BR-08-C2 Needs clarification. CLARIFICATION: the agent marked a dependency (gap-05) that is not a linked open question. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect. Listed in Open items: BR-08-OI-c540c
> Open item: [uncovered criterion] GAP-05 of BR-08 has no test condition: Banners promise 20% to 60% off, but product prices show no discount. Add a condition in the review file, or write why it needs no test.
GAP | the exact mechanism for showing the discount in the product price is not specified
comment:

## NFR-01
reviewed: no
version: 1
fingerprint: 6d54d301f7
rules: c09d1b90
changed: first analysis
criterion: AC1 | Lighthouse and field data
open questions: none
C | positive | AC1 | Largest Contentful Paint is less than or equal to 2.5 seconds | the primary performance metric must be met | none
> NFR-01-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | Interaction to Next Paint is less than or equal to 200 milliseconds | the secondary performance metric must be met | none
> NFR-01-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | layout shift is less than or equal to 0.1 at the 75th percentile | the tertiary performance metric must be met | none
> NFR-01-C3 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the specific tools or methods to measure these metrics are not defined
comment:

## NFR-02
reviewed: no
version: 1
fingerprint: b0428b6b57
rules: c09d1b90
changed: first analysis
criterion: AC1 | Timed UI test
open questions: none
C | positive | AC1 | search operation completes within 1 second | the core functionality must meet the stated performance goal | none
> NFR-02-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | filter operation completes within 1 second | the core functionality must meet the stated performance goal | none
> NFR-02-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | cart update operation completes within 1 second | the core functionality must meet the stated performance goal | none
> NFR-02-C3 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the specific definition of "show" for UI updates is not given
comment:

## NFR-03
reviewed: no
version: 1
fingerprint: 23f00538d6
rules: c09d1b90
changed: first analysis
criterion: AC1 | axe scan and manual check
open questions: none
C | positive | AC1 | the interface passes the axe scan | to verify automated accessibility compliance | none
> NFR-03-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | the interface passes manual keyboard navigation checks | to verify manual accessibility compliance | none
> NFR-03-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the specific criteria for "labelled controls" are not defined
GAP | the specific criteria for "keyboard use" are not defined
comment:

## NFR-04
reviewed: no
version: 1
fingerprint: 5db2936795
rules: c09d1b90
changed: first analysis
criterion: AC1 | Cross-browser run
open questions: none
C | positive | AC1 | the application runs correctly on the latest two versions of Chrome | to verify cross-browser compatibility | none
> NFR-04-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | the application runs correctly on the latest two versions of Edge | to verify cross-browser compatibility | none
> NFR-04-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | the application runs correctly on the latest two versions of Firefox | to verify cross-browser compatibility | none
> NFR-04-C3 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | the application runs correctly on the latest two versions of Safari | to verify cross-browser compatibility | none
> NFR-04-C4 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the definition of "runs correctly" is not provided
comment:

## NFR-05
reviewed: no
version: 1
fingerprint: 9d0bd29676
rules: c09d1b90
changed: first analysis
criterion: AC1 | Device emulation
open questions: none
C | positive | AC1 | the interface displays correctly at exactly 360px width | the minimum specified width must work | none
> NFR-05-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | the interface does not show sideways scrolling at 360px width | the constraint against scrolling must be met | none
> NFR-05-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | negative | AC1 | text is not cut off at 360px width | the constraint against text truncation must be met | none
> NFR-05-C3 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the definition of "cut-off text" is not provided
GAP | the specific behavior for widths less than 360px is not provided
comment:

## NFR-06
reviewed: no
version: 1
fingerprint: 2edbf3be71
rules: c09d1b90
changed: first analysis
criterion: AC1 | Security test
open questions: none
C | positive | AC1 | the system only allows HTTPS connections | to verify the protocol enforcement | none
> NFR-06-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | the server enforces session access control | to verify that unauthorized access is blocked | none
> NFR-06-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | the server validates all user inputs | to ensure data integrity and prevent injection attacks | none
> NFR-06-C3 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | the system meets the security requirements of OWASP ASVS level 1 | to confirm adherence to the specified security standard | none
> NFR-06-C4 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | specific security controls required by OWASP ASVS level 1 are not detailed
comment:

## NFR-07
reviewed: no
version: 1
fingerprint: 49ec8ad40f
rules: c09d1b90
changed: first analysis
criterion: AC1 | Storage inspection
open questions: none
C | positive | AC1 | billing details are not present in browser storage after a successful order | verifies the requirement is met after the primary action | none
> NFR-07-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | billing details are not present in browser storage after a user logs out | verifies the requirement is met after the secondary action | none
> NFR-07-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the specific types of browser storage to inspect (e.g., localStorage, sessionStorage, cookies) are not defined
comment:

## NFR-08
reviewed: no
version: 1
fingerprint: 40716f3125
rules: c09d1b90
changed: first analysis
criterion: AC1 | Monitoring
open questions: none
C | positive | AC1 | the system maintains 99% uptime in a month | this is the core requirement | none
> NFR-08-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the definition of "monthly uptime" is not given
GAP | the mechanism for monitoring is not specified
comment:

## NFR-09
reviewed: no
version: 1
fingerprint: d2fea77729
rules: c09d1b90
changed: first analysis
criterion: AC1 | DOM inspection
criterion: GAP-07 | Product names repeat (Black Pant, Black Flotter, White Sports Shoes), which makes name-based locators ambiguous
open questions: none
C | positive | AC1 | every interactive element has a stable, unique data-testid | the core requirement must be met | none
> NFR-09-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
> Open item: [uncovered criterion] GAP-07 of NFR-09 has no test condition: Product names repeat (Black Pant, Black Flotter, White Sports Shoes), which makes name-based locators ambiguous. Add a condition in the review file, or write why it needs no test.
GAP | the definition of "interactive element" is not provided
GAP | the required format or naming convention for data-testid is not provided
comment:

## NFR-10
reviewed: no
version: 1
fingerprint: 976c93b771
rules: c09d1b90
changed: first analysis
criterion: AC1 | Release check
open questions: none
C | positive | AC1 | product data remains unchanged between releases | the core requirement is that data should not change | none
> NFR-10-C1 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
C | positive | AC1 | changes to product data are announced before the release | the requirement specifies that changes must be communicated | none
> NFR-10-C2 Draft. Proposed: not yet in the app. The expected result is the target behaviour; a failure is not a defect.
GAP | the mechanism or method for announcing changes is not specified
comment:
