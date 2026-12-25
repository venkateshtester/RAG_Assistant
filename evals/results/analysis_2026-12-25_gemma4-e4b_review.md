# Analysis eval 2026-12-25: gemma4:e4b (raw) vs golden

Check each match by hand: is it really the same condition?


## FR-24  (golden 6, agent 5)
- MATCH 1.0: golden «quantity 0 is rejected» = agent «a quantity of 0 is rejected»
- MATCH 1.0: golden «quantity 1 is accepted» = agent «a quantity of 1 is accepted»
- MATCH 0.5: golden «a decimal quantity such as 1.5 is rejected» = agent «a decimal quantity is rejected»
- MATCH 0.4: golden «a quantity one above the maximum is rejected» = agent «a quantity of 11 is rejected»   ⚠ status golden Blocked / agent Draft
- MATCH 0.4: golden «a quantity equal to the maximum is accepted» = agent «a quantity of 10 is accepted»   ⚠ status golden Blocked / agent Draft
- MISSED: «quantity 100,000 is rejected» (Blocked)

## FR-06  (golden 3, agent 1)
- MATCH 0.88: golden «a signed-out user opening the shop home address is redirected to sign-in» = agent «a signed-out user opening a shop address is redirected to sign-in»
- MISSED: «a signed-out user opening a deep link (cart, checkout or product page) is redirected to sign-in» (Draft)
- MISSED: «a signed-in user opening the same addresses is not redirected» (Draft)

## FR-22  (golden 2, agent 2)
- MISSED: «each line total equals price × quantity» (Draft)
- MISSED: «with two or more items the cart total equals the sum of the line totals» (Draft)
- EXTRA: «the line total is calculated correctly for a single item» (Draft; why: to verify the basic calculation)
- EXTRA: «the cart total is calculated correctly when there are multiple items» (Draft; why: to verify the summation logic)

## FR-26  (golden 2, agent 3)
- MATCH 0.3: golden «an empty cart shows "Your Cart is Empty", total $0 and a Start Shopping button» = agent «the empty cart message is "Your Cart is Empty"»
- MISSED: «removing the last item shows the empty-cart state» (Draft)
- EXTRA: «the total displayed is $0» (Draft; why: to verify the exact required total)
- EXTRA: «the "Start Shopping" button is visible» (Draft; why: to verify the required action element is present)

## FR-29  (golden 3, agent 2)
- MATCH 0.38: golden «an invalid PIN shows a message at the PIN field» = agent «an error message appears when a field is missing or invalid»   ⚠ status golden Blocked / agent Draft
- MISSED: «an empty required field shows its message at that field» (Draft)
- MISSED: «the message clears as soon as the user types in the field» (Draft)
- EXTRA: «the error message disappears when the field is modified» (Draft; why: the field state transition must be correct)

## BR-05  (golden 5, agent 4)
- MATCH 0.86: golden «a 6-digit PIN is accepted for an Indian address» = agent «a 6-digit PIN code is accepted when the address is Indian»
- MATCH 0.62: golden «a 7-digit PIN is rejected for an Indian address» = agent «a PIN code with 7 digits is rejected when the address is Indian»
- MATCH 0.62: golden «a 5-digit PIN is rejected for an Indian address» = agent «a PIN code with 5 digits is rejected when the address is Indian»
- MATCH 0.36: golden «a PIN for a non-Indian address is <UNDEFINED: checked or not>» = agent «a PIN code with non-digit characters is rejected when the address is Indian»   ⚠ status golden Blocked / agent Draft
- MISSED: «a 6-character PIN that contains a letter is rejected for an Indian address» (Draft)

## BR-07  (golden 2, agent 1)
- MISSED: «with one product at quantity 3 the badge shows 1» (Draft)
- MISSED: «with two different products the badge shows 2» (Draft)
- EXTRA: «the cart badge displays the count of distinct items» (Draft; why: to verify the core functionality)
