# Analysis eval 2026-12-24: gemma (raw) vs golden

Check each match by hand: is it really the same condition?


## FR-24  (golden 6, agent 5)
- MATCH 1.0: golden «quantity 0 is rejected» = agent «a quantity of 0 is rejected»
- MATCH 1.0: golden «quantity 1 is accepted» = agent «a quantity of 1 is accepted»
- MATCH 0.75: golden «a quantity equal to the maximum is accepted» = agent «a quantity of the maximum is accepted»
- MATCH 0.5: golden «a quantity one above the maximum is rejected» = agent «a quantity one greater than the maximum is rejected»
- MISSED: «a decimal quantity such as 1.5 is rejected» (Draft)
- MISSED: «quantity 100,000 is rejected» (Blocked)
- EXTRA: «a non-whole number quantity is rejected» (Draft; why: the type constraint must be enforced)

## FR-06  (golden 3, agent 1)
- MATCH 0.88: golden «a signed-out user opening the shop home address is redirected to sign-in» = agent «a signed-out user opening a shop address is redirected to sign-in»
- MISSED: «a signed-out user opening a deep link (cart, checkout or product page) is redirected to sign-in» (Draft)
- MISSED: «a signed-in user opening the same addresses is not redirected» (Draft)

## FR-22  (golden 2, agent 6)
- MATCH 0.44: golden «each line total equals price × quantity» = agent «the line total is calculated correctly when price or quantity is negative»
- MISSED: «with two or more items the cart total equals the sum of the line totals» (Draft)
- EXTRA: «the line total is calculated correctly when price and quantity are positive» (Draft; why: to verify the basic calculation logic)
- EXTRA: «the line total is calculated correctly when price or quantity is zero» (Draft; why: to check zero value handling in the multiplication)
- EXTRA: «the cart total is calculated correctly when there is only one item» (Draft; why: to verify the summation logic with a single item)
- EXTRA: «the cart total is calculated correctly when there are multiple items» (Draft; why: to verify the summation logic with multiple items)
- EXTRA: «the cart total is zero when the cart is empty» (Draft; why: to verify the base case for the summation)

## FR-26  (golden 2, agent 3)
- MATCH 0.3: golden «an empty cart shows "Your Cart is Empty", total $0 and a Start Shopping button» = agent «the "Start Shopping" button is displayed»
- MISSED: «removing the last item shows the empty-cart state» (Draft)
- EXTRA: «the empty cart message is displayed» (Draft; why: the required text must be shown)
- EXTRA: «the total is displayed as $0» (Draft; why: the required total must be shown)

## FR-29  (golden 3, agent 2)
- MATCH 0.38: golden «the message clears as soon as the user types in the field» = agent «the error message clears when the field is typed into»
- MISSED: «an empty required field shows its message at that field» (Draft)
- MISSED: «an invalid PIN shows a message at the PIN field» (Blocked)
- EXTRA: «an error message appears when a field is missing» (Draft; why: the basic functionality must work)

## BR-05  (golden 5, agent 4)
- MATCH 0.86: golden «a 7-digit PIN is rejected for an Indian address» = agent «a 7-digit PIN code is rejected when the address is Indian»   ⚠ status golden Draft / agent Blocked
- MATCH 0.86: golden «a 5-digit PIN is rejected for an Indian address» = agent «a 5-digit PIN code is rejected when the address is Indian»   ⚠ status golden Draft / agent Blocked
- MATCH 0.86: golden «a 6-digit PIN is accepted for an Indian address» = agent «a 6-digit PIN code is accepted when the address is Indian»   ⚠ status golden Draft / agent Blocked
- MATCH 0.45: golden «a 6-character PIN that contains a letter is rejected for an Indian address» = agent «a non-digit character is rejected in the PIN code when the address is Indian»   ⚠ status golden Draft / agent Blocked
- MISSED: «a PIN for a non-Indian address is <UNDEFINED: checked or not>» (Blocked)

## BR-07  (golden 2, agent 1)
- MISSED: «with one product at quantity 3 the badge shows 1» (Draft)
- MISSED: «with two different products the badge shows 2» (Draft)
- EXTRA: «the cart badge displays the count of distinct items» (Draft; why: to verify the core functionality of the badge)
