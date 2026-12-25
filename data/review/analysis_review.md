# Analysis review

For each requirement: check the conditions, answer the gaps and questions, then set reviewed: yes.
Only requirements with reviewed: yes get test cases.
- Condition: C1 | type | criterion | condition | none, clarify or blocked: <question>.
  Edit or delete a line, or add one in the same format (C | ...).
- Under each GAP, CONFLICT, IDEA, QUESTION or MISSING item, write your reply after answer:.
  An answer to a QUESTION answers that open question for every requirement it affects.
- comment: lines are guidance for the test cases. Lines starting with > are the agent's notes.

## FR-24 (v4)
reviewed: yes
changed: requirement facts changed; notes: CN-001 (answer); your v3 review was carried forward
C1 | positive | GAP-04 | a quantity of 100,000 is accepted | none
> C1: It was Blocked on the open question "What is the maximum quantity per item?", now answered by CN-001: check it against the answer.
C2 | positive | AC1 | a quantity of 1 is accepted | none
C3 | positive | AC1 | a quantity of 10 is accepted | none
C4 | negative | AC2 | a quantity of 0 is rejected | none
C6 | negative | AC2 | a quantity of 0.5 is rejected | none
> C6: Test data chosen by the agent (not in the FSD): 0.5

IDEA: Over the limit of 6 conditions, review: a quantity of 10.1 is rejected (why: a non-whole number must be rejected)
answer: it should reject decimal
GAP: the exact behavior for quantities greater than the maximum (e.g., error message) is not specified
answer: cart cant handle this much quantity
GAP: the exact behavior for quantities less than 1 (other than 0) is not specified
answer: should not allow
CONFLICT: The requirement states the limit is 1 to 10, but GAP-04 suggests 100,000 might be accepted.
answer: accept 100,000

comment: upto 100000 accepted quantities

## FR-06 (v4)
reviewed: no
changed: requirement facts changed; notes: CN-002 (answer)
C1 | positive | AC1 | a signed-out user opening a shop address is redirected to sign-in | none

GAP: the exact redirection URL or behavior is not specified
answer:
GAP: the specific definition of a "shop page" is not provided
answer:

comment:

## FR-22 (v2)
reviewed: yes
changed: requirement facts changed
C1 | positive | AC1 | the line total is calculated correctly for a single item | none
C2 | positive | AC1 | the line total is calculated correctly when quantity is greater than one | none
C3 | positive | AC2 | the cart total is calculated correctly when there is only one item | none
C4 | positive | AC2 | the cart total is calculated correctly when there are multiple items | none

GAP: the exact format of the displayed line total is not given
answer:
GAP: the exact format of the displayed cart total is not given
answer:

comment:

## FR-26 (v2)
reviewed: yes
changed: requirement facts changed; your v1 review was carried forward
C1 | positive | AC1 | the empty cart message is displayed | none
C2 | positive | AC2 | the total is displayed as $0 | none
C3 | positive | AC3 | the "Start Shopping" button is displayed | none

GAP: the visual appearance of the empty-cart state is not specified
answer:

comment: AC1-"Cart is empty" message should be shown
comment:

## BR-07 (v2)
reviewed: no
changed: requirement facts changed
C1 | positive | AC1 | the cart badge displays the count of distinct items | none

GAP: the exact display format of the cart badge is not given
answer:

comment:

## CR-01 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | applying SAVE10 reduces the total by 10% | none
C2 | positive | AC1 | the reduced total is correctly calculated | none
C3 | negative | AC2 | applying an unknown code displays 'Invalid coupon' | none
C4 | negative | AC2 | the cart total remains unchanged when an unknown code is applied | none

GAP: the exact input field or mechanism to apply the coupon is not specified
answer:
GAP: the behavior when a code is applied but the discount is zero is not specified
answer:

comment:

## FR-13 (v1)
reviewed: yes
changed: first analysis

CHANGE: FR-13 was withdrawn by CR-03. No analysis and no new test cases; any earlier test cases for it are obsolete.
answer:

comment:

## FR-23 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | changing the quantity updates the total immediately | none
C2 | negative | AC2 | entering a negative quantity is rejected | none

GAP: the specific mechanism for updating the total is not described
answer:
GAP: the exact error message for rejecting negative values is not described
answer:

comment:

## FR-25 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | the row is removed from the display | none
C2 | positive | AC2 | the total updates after removal | none
C3 | positive | AC2 | the badge updates after removal | none

GAP: the specific mechanism to remove an item is not described
answer:
GAP: the expected state of the total and badge after removal is not described
answer:

comment:

## FR-27 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | items in the cart are present after a page refresh | none

GAP: the mechanism used to keep the cart state (e.g., session, database) is not specified
answer:

comment:

## FR-01 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | a user with valid email and password opens the shop home | none
C2 | negative | AC2 | a user with an invalid password shows an error | none
C3 | negative | AC2 | a user with an invalid email shows an error | none

GAP: the exact error message shown for invalid details is not specified
answer:

comment:

## FR-02 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | both fields are filled with the published demo account | none

GAP: the specific values of the published demo account are not given
answer:

comment:

## FR-03 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the password visibility toggle shows the password when activated | none
C2 | positive | AC1 | the password visibility toggle masks the password when deactivated | none
C3 | positive | AC2 | a user who selects "Remember me" remains signed in after a system restart | none

GAP: the specific mechanism or criteria for "stays signed in after restart" is not defined
answer:
GAP: the exact behavior when "Remember me" is unchecked is not defined
answer:

comment: not needed
comment:

## FR-04 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | clicking the registration link opens the registration form | none

GAP: the exact text or location of the registration link is not given
answer:

comment:

## FR-05 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | the user is returned to the sign-in page after requesting logout | none
C2 | positive | AC1 | the user's session is terminated after requesting logout | none

GAP: the specific mechanism or state change that constitutes "ending the session" is not defined
answer:

comment:

## FR-07 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | clicking a Shop Now link opens the corresponding category page | none

GAP: the exact behavior when a Shop Now link is clicked (e.g., new tab, same tab) is not specified
answer:
GAP: the content or URL structure of the opened category page is not specified
answer:

comment:

## FR-08 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | the header displays the logo on desktop view | none
C2 | positive | AC1 | the header displays the logo on mobile view | none
C3 | positive | AC1 | the menu is functional on desktop view | none
C4 | positive | AC1 | the menu is functional on mobile view | none
C5 | positive | AC1 | the cart badge is visible on desktop view | none
C6 | positive | AC1 | the cart badge is visible on mobile view | none

IDEA: Over the limit of 6 conditions, review: the logout control is present on desktop view (why: the basic functionality must be verified)
answer:
IDEA: Over the limit of 6 conditions, review: the logout control is present on mobile view (why: the basic functionality must be verified)
answer:
IDEA: Over the limit of 6 conditions, review: the search control is functional on desktop view (why: the basic functionality must be verified)
answer:
IDEA: Over the limit of 6 conditions, review: the search control is functional on mobile view (why: the basic functionality must be verified)
answer:
GAP: the specific behavior of "working" for each control (e.g., menu dropdown, search submission) is not defined
answer:
GAP: the exact visual representation of the header elements (e.g., logo size, cart badge count display) is not defined
answer:

comment:

## FR-09 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | searching for a valid product term returns matching products | none
C2 | negative | AC1 | searching for a non-existent product term returns no results | none
C3 | negative | AC1 | searching with special characters returns no results | none
C4 | negative | AC1 | searching with an empty term returns no results | none

GAP: the expected behavior when a search term matches zero products is not specified
answer:
GAP: the exact mechanism of how the search results are displayed is not specified
answer:
MISSING: GAP-01 of FR-09 has no test condition: Header search for “laptop” leaves the shop and shows no results on the main website. Add a condition in the review file, or write why it needs no test.
answer:

comment:

## FR-10 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | all 85 products are listed with all specified fields | none

GAP: the exact format or display requirements for each field (image, name, price, attributes, category) are not given
answer:

comment:

## FR-11 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | the displayed count matches the number of visible product cards after a search | none
C2 | positive | AC1 | the displayed count matches the number of visible product cards after a filter | none

GAP: the exact mechanism for displaying the count (e.g., location, format) is not specified
answer:

comment:

## FR-12 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | filtering by 'Formal' type shows clothing items | none
C2 | positive | AC1 | filtering by 'Footwear' type shows clothing items | none
C3 | positive | AC2 | filtering by 'Mobile' type shows electronics items | none
C4 | positive | AC2 | filtering by 'Laptop' type shows electronics items | none
C5 | positive | AC2 | filtering by 'Fridge' type shows electronics items | none
C6 | positive | AC2 | filtering by 'TV' type shows electronics items | none

IDEA: Over the limit of 6 conditions, review: filtering by 'Monitor' type shows electronics items (why: to verify the positive path for AC2)
answer:
IDEA: Over the limit of 6 conditions, review: filtering by a type not listed in AC1 yields no results (why: to test invalid input for AC1)
answer:
IDEA: Over the limit of 6 conditions, review: filtering by a type not listed in AC2 yields no results (why: to test invalid input for AC2)
answer:
GAP: the expected behavior when no items match a filter is not specified
answer:
GAP: the exact mechanism or UI for applying the filter is not specified
answer:

comment:

## FR-14 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | filtering by size S is successful | none
C2 | positive | AC1 | filtering by size XXL is successful | none
C3 | negative | AC1 | filtering by a size outside S to XXL is rejected | none
C4 | positive | AC2 | filtering by colour Black is successful | none
C5 | positive | AC2 | filtering by colour Green is successful | none
C6 | negative | AC2 | filtering by a colour not in the list is rejected | none

GAP: the exact mechanism for filtering (e.g., AND/OR logic between size and colour) is not specified
answer:
GAP: the expected behavior when no items match the filter criteria is not specified
answer:

comment:

## FR-15 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | filtering by Samsung returns only Samsung products | none
C2 | positive | AC1 | filtering by LG returns only LG products | none
C3 | positive | AC1 | filtering by Panasonic returns only Panasonic products | none
C4 | positive | AC1 | filtering by Toshiba returns only Toshiba products | none
C5 | positive | AC1 | filtering by Sony returns only Sony products | none

GAP: the exact behavior when no products match the selected brand is not specified
answer:
GAP: the mechanism to select a brand for filtering is not specified
answer:

comment:

## FR-16 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | combining any values from all groups results in a successful search | none

GAP: the definition of a "group" is not provided
answer:
GAP: the expected outcome of a successful search (e.g., a list of results) is not provided
answer:

comment:

## FR-17 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | searching with a term that yields no results shows "No products found" | none
C2 | positive | AC1 | searching with a term that yields zero products shows a count of 0 | none

GAP: the exact mechanism for searching (e.g., exact match, partial match) is not specified
answer:
GAP: the required behavior when a match is found is not specified
answer:

comment:

## FR-18 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | sorting by price in ascending order results in correct order | none
C2 | positive | AC1 | sorting by price in descending order results in correct order | none
C3 | positive | AC1 | sorting by name in ascending order results in correct order | none
C4 | positive | AC1 | sorting by name in descending order results in correct order | none

GAP: the definition of "correct order" is not provided
answer:

comment:

## FR-19 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | the product name matches the listing name | none
C2 | positive | AC1 | the product price matches the listing price | none

GAP: the exact format or constraints for the name and price are not given
answer:
MISSING: GAP-08 of FR-19 has no test condition: The product description checked (Black T-Shirt) is placeholder text. Add a condition in the review file, or write why it needs no test.
answer:

comment:

## FR-20 (v1)
reviewed: yes
changed: first analysis
C1 | positive | AC1 | the cart badge updates when the product is added | none

GAP: the specific mechanism or indicator of the cart badge update is not given
answer:
MISSING: GAP-09 of FR-20 has no test condition: Product page has no size, colour or quantity choice. Add a condition in the review file, or write why it needs no test.
answer:

comment:

## FR-21 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | Go To Back successfully navigates to the previous listing | none

GAP: the exact mechanism or label of "Go To Back" is not specified
answer:
GAP: the expected behavior when there is no previous listing is not specified
answer:

comment:

## FR-28 (v2)
reviewed: yes
changed: requirement facts changed; notes: CN-002 (answer), CN-003 (answer); your v1 review was carried forward
C1 | positive | AC1 | all required billing fields are successfully collected | none
> C1: It was Blocked on the open question "Are addresses India only?", now answered by CN-003: check it against the answer.
C2 | positive | AC2 | the middle name field can be left empty | none
C3 | negative | AC1 | the system rejects submission if any required field is missing | none

GAP: the specific format or constraints for each required field (e.g., email format, PIN length) are not given
answer:
GAP: the acceptable values or formats for state and city are not given
answer:
GAP: the specific validation rules for the address field are not given
answer:
GAP: the system behavior when the address is outside the scope defined in the open question "Are addresses India only?" is not given
answer:

comment: approved by update (Venkatesh, PO, 2026-12-25): v1 was approved and the changes come from answered Open items; check the new test cases in the Excel
comment:

## FR-29 (v2)
reviewed: yes
changed: requirement facts changed; notes: CN-003 (answer); your v1 review was carried forward
C1 | positive | AC1 | an error message appears when a field is missing | none
C2 | positive | AC1 | the error message disappears when the field is typed into | none

GAP: the exact text of the error message is not given
answer:
GAP: the specific validation rules for each field are not given
answer:
GAP: the behavior when multiple fields are missing simultaneously is not given
answer:

comment: approved by update (Venkatesh, PO, 2026-12-25): v1 was approved and the changes come from answered Open items; check the new test cases in the Excel
comment:

## FR-30 (v2)
reviewed: no
changed: requirement facts changed; notes: CN-002 (answer)
C1 | positive | AC1 | the order total matches the items in the cart | none

GAP: the exact display format of the order total is not given
answer:
GAP: the exact display format of the items is not given
answer:

comment:

## FR-31 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | all entered values are displayed correctly for review | none
C2 | negative | AC1 | a value that was not entered is not displayed | none
C3 | positive | AC1 | the Place Order button is active when details are entered | none

GAP: the exact fields that must be shown for review are not specified
answer:
GAP: the behavior when confirm.php is opened directly is not specified
answer:
MISSING: GAP-03 of FR-31 has no test condition: Opening confirm.php directly shows “undefined” in every field and an active Place Order button. Add a condition in the review file, or write why it needs no test.
answer:

comment:

## FR-32 (v2)
reviewed: no
changed: requirement facts changed; notes: CN-002 (answer)
C1 | positive | AC1 | an order reference is displayed upon successful order placement | none
C2 | positive | AC2 | the shopping cart is empty after successful order placement | none

GAP: the exact format or structure of the order reference is not given
answer:
GAP: the specific state of the cart (e.g., is it cleared or just marked as 'purchased') is not given
answer:

comment:

## FR-33 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | a direct visit to the checkout page redirects to the cart page | none
C2 | positive | AC1 | a direct visit to the cart page redirects to the checkout page | none
C3 | negative | AC1 | the system prevents checkout if the cart is empty | clarify
> C3: CLARIFICATION: the agent marked a dependency (gap-02) that is not a linked open question.
C4 | negative | AC1 | the system prevents checkout if billing details are missing | clarify
> C4: CLARIFICATION: the agent marked a dependency (gap-03) that is not a linked open question.

GAP: the specific redirection behavior (cart or checkout) is not defined
answer:
GAP: the exact state of the "Place Order" button when billing details are missing is not defined
answer:
MISSING: GAP-02 of FR-33 has no test condition: Checkout opens with an empty cart and a $0 total. Add a condition in the review file, or write why it needs no test.
answer:
MISSING: GAP-03 of FR-33 has no test condition: Opening confirm.php directly shows “undefined” in every field and an active Place Order button. Add a condition in the review file, or write why it needs no test.
answer:

comment:

## FR-34 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the assistant correctly reflects the current state of the site cart | none
C2 | positive | AC2 | the assistant accepts messages with exactly 300 characters | none
C3 | negative | AC2 | the assistant rejects messages with more than 300 characters | none
C4 | negative | AC2 | the assistant accepts messages with less than 300 characters | none

GAP: the specific mechanism for "finding products" is not defined
answer:
GAP: the specific mechanism for "managing the cart" is not defined
answer:
GAP: the specific mechanism for "placing an order" is not defined
answer:
GAP: the expected behavior when the assistant's cart state conflicts with the site cart is not defined
answer:

comment:

## FR-35 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the assistant asks for confirmation before placing an order | none
C2 | negative | AC1 | the assistant does not place an order if the user responds with anything other than explicit yes | none

GAP: the definition of "explicit yes" is not given
answer:

comment:

## FR-36 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | toggling the locator inspector on and off does not break the flow | none
C2 | positive | AC1 | toggling dark mode on and off does not break the flow | none
C3 | positive | AC1 | toggling challenge mode on and off does not break the flow | none

GAP: the specific behavior when a toggle is in an intermediate state is not defined
answer:
GAP: the visual state change for each toggle (e.g., color change) is not defined
answer:

comment:

## BR-01 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the catalogue contains exactly 85 products | none
C2 | positive | AC1 | the catalogue contains exactly 20 Men products | none
C3 | positive | AC1 | the catalogue contains exactly 20 Women products | none
C4 | positive | AC1 | the catalogue contains exactly 20 Kids products | none
C5 | positive | AC1 | the catalogue contains exactly 25 Electronics products | none

GAP: the definition of a "product" is not given
answer:
GAP: the mechanism to verify the product count is not given
answer:

comment:

## BR-02 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | a product with a unique ID is created successfully | none
C2 | negative | AC1 | creating a product with a duplicate ID fails | none

GAP: the format or structure of the unique ID is not specified
answer:

comment:

## BR-03 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | a valid email address in the form name@domain.tld is accepted | none
C2 | negative | AC1 | an email missing the '@' symbol is rejected | none
C3 | negative | AC1 | an email missing the domain part is rejected | none
C4 | negative | AC1 | an email missing the top-level domain (tld) is rejected | none
C5 | negative | AC1 | an email with invalid characters is rejected | none

GAP: the minimum length of the local part (name) is not specified
answer:
GAP: the minimum length of the domain name is not specified
answer:
GAP: the minimum length of the tld is not specified
answer:

comment:

## BR-04 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | a 10-digit mobile number is accepted | none
C2 | negative | AC1 | a 9-digit mobile number is rejected | none
C3 | negative | AC1 | an 11-digit mobile number is rejected | none

GAP: the acceptable character set for the mobile number is not given
answer:

comment:

## BR-05 (v2)
reviewed: no
changed: requirement facts changed; notes: CN-003 (answer)
C1 | positive | AC1 | a 6-digit PIN code is accepted when the address is Indian | none
C2 | negative | AC1 | a 5-digit PIN code is rejected when the address is Indian | none
C3 | negative | AC1 | a 7-digit PIN code is rejected when the address is Indian | none

GAP: the specific format validation mechanism for the PIN code is not described
answer:
GAP: the expected behavior when the address is NOT Indian is not defined
answer:
MISSING: GAP-06 of BR-05 has no test condition: PIN code has no format or length check. Add a condition in the review file, or write why it needs no test.
answer:

comment:

## BR-06 (v2)
reviewed: no
changed: requirement facts changed; notes: CN-002 (answer)
C1 | positive | AC1 | the order total is calculated as the sum of price multiplied by quantity | none

GAP: the required precision for the order total (e.g., two decimal places) is not specified
answer:

comment:

## BR-08 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the product price reflects the advertised discount | none
C2 | negative | AC1 | the product price does not reflect the advertised discount when a discount is present | clarify
> C2: CLARIFICATION: the agent marked a dependency (gap-05) that is not a linked open question.

GAP: the exact mechanism for showing the discount in the product price is not specified
answer:
MISSING: GAP-05 of BR-08 has no test condition: Banners promise 20% to 60% off, but product prices show no discount. Add a condition in the review file, or write why it needs no test.
answer:

comment:

## NFR-01 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | Largest Contentful Paint is less than or equal to 2.5 seconds | none
C2 | positive | AC1 | Interaction to Next Paint is less than or equal to 200 milliseconds | none
C3 | positive | AC1 | layout shift is less than or equal to 0.1 at the 75th percentile | none

GAP: the specific tools or methods to measure these metrics are not defined
answer:

comment:

## NFR-02 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | search operation completes within 1 second | none
C2 | positive | AC1 | filter operation completes within 1 second | none
C3 | positive | AC1 | cart update operation completes within 1 second | none

GAP: the specific definition of "show" for UI updates is not given
answer:

comment:

## NFR-03 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the interface passes the axe scan | none
C2 | positive | AC1 | the interface passes manual keyboard navigation checks | none

GAP: the specific criteria for "labelled controls" are not defined
answer:
GAP: the specific criteria for "keyboard use" are not defined
answer:

comment:

## NFR-04 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the application runs correctly on the latest two versions of Chrome | none
C2 | positive | AC1 | the application runs correctly on the latest two versions of Edge | none
C3 | positive | AC1 | the application runs correctly on the latest two versions of Firefox | none
C4 | positive | AC1 | the application runs correctly on the latest two versions of Safari | none

GAP: the definition of "runs correctly" is not provided
answer:

comment:

## NFR-05 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the interface displays correctly at exactly 360px width | none
C2 | negative | AC1 | the interface does not show sideways scrolling at 360px width | none
C3 | negative | AC1 | text is not cut off at 360px width | none

GAP: the definition of "cut-off text" is not provided
answer:
GAP: the specific behavior for widths less than 360px is not provided
answer:

comment:

## NFR-06 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the system only allows HTTPS connections | none
C2 | positive | AC1 | the server enforces session access control | none
C3 | positive | AC1 | the server validates all user inputs | none
C4 | positive | AC1 | the system meets the security requirements of OWASP ASVS level 1 | none

GAP: specific security controls required by OWASP ASVS level 1 are not detailed
answer:

comment:

## NFR-07 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | billing details are not present in browser storage after a successful order | none
C2 | positive | AC1 | billing details are not present in browser storage after a user logs out | none

GAP: the specific types of browser storage to inspect (e.g., localStorage, sessionStorage, cookies) are not defined
answer:

comment:

## NFR-08 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | the system maintains 99% uptime in a month | none

GAP: the definition of "monthly uptime" is not given
answer:
GAP: the mechanism for monitoring is not specified
answer:

comment:

## NFR-09 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | every interactive element has a stable, unique data-testid | none

GAP: the definition of "interactive element" is not provided
answer:
GAP: the required format or naming convention for data-testid is not provided
answer:
MISSING: GAP-07 of NFR-09 has no test condition: Product names repeat (Black Pant, Black Flotter, White Sports Shoes), which makes name-based locators ambiguous. Add a condition in the review file, or write why it needs no test.
answer:

comment:

## NFR-10 (v1)
reviewed: no
changed: first analysis
C1 | positive | AC1 | product data remains unchanged between releases | none
C2 | positive | AC1 | changes to product data are announced before the release | none

GAP: the mechanism or method for announcing changes is not specified
answer:

comment:
