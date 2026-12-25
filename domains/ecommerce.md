# E-commerce (online shop)

Generic points an experienced e-commerce tester checks. First version written 2026-12-25;
add your own at the end (format in README.md).

## Cart and stock
- **D-EC01** [cart, checkout] Stock can change between adding to the cart and paying: what happens when an item sells out while it waits in the cart?
- **D-EC02** [cart] Quantity input edge values: zero, negative, decimal, letters, empty, leading zeros, a very large number.
- **D-EC03** [cart, session, sign-in] Cart persistence: what happens to the cart on refresh, a new tab, sign-out, sign-in and session expiry?
- **D-EC04** [cart, checkout, order] Totals: line total = price x quantity, cart total = sum of lines, 2 decimals, the same rounding everywhere.
- **D-EC05** [product, catalogue, cart, checkout] The same price is shown on the listing, the product page, the cart and the order summary.
- **D-EC06** [cart, checkout] Discounts, shipping and tax: if they exist, in which order are they applied and how are they rounded?

## Checkout and order
- **D-EC07** [checkout, order] Submitting the order twice (double click, refresh, back button) must not create two orders.
- **D-EC08** [checkout] Address and contact fields: required fields, format (email, phone, postcode), maximum length, leading and trailing spaces.
- **D-EC09** [checkout, order] Order confirmation: a unique order number, a summary that matches the cart, and the cart state after the order.
- **D-EC10** [checkout] A failed or cancelled payment leaves the user in a safe state: no order, and the cart is not lost.

## Catalogue and search
- **D-EC11** [search, filter, sort] Search with no results, special characters, extra spaces and mixed case; filters and sort combined; filter state after going back.
- **D-EC12** [catalogue, product, search] Product states: out of stock, missing image, very long name, missing or zero price.

## Account and session
- **D-EC13** [sign-in, session] A sign-in error does not reveal whether the account exists; protected pages opened by direct URL when signed out.

## Every area
- **D-EC14** [all] Browser back, refresh or a second tab in the middle of a flow does not leave data in a broken state.
- **D-EC15** [all] Error messages are clear, consistent and shown next to the field or action they concern.
