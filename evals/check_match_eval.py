"""Agent 3: does the comparison (R-S32) see that a check is not what the test case expects?

Each pair is one step with a check that is TRUE on the page. SAME: the check fits the expected result.
DIFFERENT: it does not, and a script with it would be green for the wrong reason. "tuned" pairs were used to
word the question; "new" pairs were written afterwards, so their score is the honest one. No browser needed.

    uv run python -W ignore evals/check_match_eval.py [--runs 3]
"""

import argparse
from collections import Counter

from script_agent.cases import CaseStep
from script_agent.config import AUTOMATION, Site, TestData
from script_agent.explore import Check, Explorer, StepRun
from script_agent.mcp import Snapshot
from script_agent.providers import make_client

TITLES = {"/": "Sign In — E-commerce Demo", "/index.php": "Sign In — E-commerce Demo", "/checkout.php": "Checkout", "/order.php": "Order"}
# set, right answer, action, expected result, page, kind of check, what it checks
PAIRS = [
    ("tuned", "SAME", "Navigate to the sign in page", "The sign in form is displayed", "/", "visible", "Sign in"),
    ("tuned", "SAME", "Click the sign in button", "An error is shown", "/", "text", "Invalid email or password!"),
    ("tuned", "SAME", "Click the logout link", "The user is signed out", "/index.php", "url", "/index.php"),
    ("tuned", "SAME", "Verify the user is returned to the sign-in page", "The session is ended", "/index.php", "visible", "Welcome back 👋"),
    ("tuned", "SAME", "Navigate to the shopping cart page with no items", "The empty cart state is displayed", "/cart.php", "text", "Your Cart is Empty"),
    ("tuned", "SAME", "Select the 'Mobile' filter type", "The product list is filtered to show only items of type Mobile", "/electronics.php", "text", "5 products"),
    ("tuned", "SAME", "Enter a product term into the header search", "The search is executed", "/shop.php", "value", "NonExistentProduct"),
    ("tuned", "SAME", "Click the sign in button", "The shop home page is opened", "/shop.php", "visible", "Logout"),
    ("tuned", "DIFFERENT", "Click the registration link", "The shopping cart page is opened", "/register.php", "url", "/register.php"),
    ("tuned", "DIFFERENT", "Verify the message", 'Message "You have 3 items in your basket" is shown', "/cart.php", "text", "Your Cart is Empty"),
    ("tuned", "DIFFERENT", "Click the sign in button", "The shop home page is opened", "/", "text", "Invalid email or password!"),
    ("tuned", "DIFFERENT", "Verify the total", "total $25 is shown", "/cart.php", "text", "Total: $0"),
    ("tuned", "DIFFERENT", "Enter 11 in the quantity field", "The quantity is rejected", "/product.php?id=21", "value", "11"),
    ("tuned", "DIFFERENT", "Observe the product count", "A count of 0 is displayed", "/electronics.php", "text", "9 products"),
    ("new", "SAME", "Click the Add to Cart button", "The product is added to the cart", "/product.php?id=21", "text", "Added to cart"),
    ("new", "SAME", "Click the Add to Cart button", "The cart badge updates", "/product.php?id=21", "text", "1"),
    ("new", "SAME", "Click the remove action for the item", "The row disappears", "/cart.php", "text", "Your Cart is Empty"),
    ("new", "SAME", "Select 'Price: Low to High'", "The product list is sorted by price", "/electronics.php", "value", "Price: Low to High"),
    ("new", "SAME", "Submit the form without a first name", "A message appears at the field", "/checkout.php", "text", "First name is required"),
    ("new", "SAME", "Select the 'Black' colour filter", "Only black products are shown", "/mens-wear.php", "text", "3 products"),
    ("new", "SAME", "Open the product", "The product details are displayed", "/product.php?id=21", "visible", "Black T-Shirt"),
    ("new", "SAME", "Search for a term that matches nothing", "The user is told that nothing was found", "/shop.php", "text", "No products found"),
    ("new", "SAME", "Click the autofill option", "The fields are populated", "/", "value", "{{VALID_EMAIL}}"),
    ("new", "SAME", "Refresh the page", "The cart contents are still displayed", "/cart.php", "visible", "Black T-Shirt"),
    ("new", "DIFFERENT", "Click the remove action for the item", "The item is removed from the cart", "/cart.php", "text", "Quantity updated"),
    ("new", "DIFFERENT", "Click the Add to Cart button", "The product is added to the cart", "/product.php?id=21", "text", "Out of stock"),
    ("new", "DIFFERENT", "Submit the form without a first name", "The order is rejected", "/order.php", "text", "Thank you for your order"),
    ("new", "DIFFERENT", "Submit the billing details", "The order is placed", "/checkout.php", "text", "First name is required"),
    ("new", "DIFFERENT", "Select the 'Laptop' filter", "Only laptops are shown", "/electronics.php", "text", "No products found"),
    ("new", "DIFFERENT", "Click the logout link", "The user is signed out", "/shop.php", "visible", "Logout"),
    ("new", "DIFFERENT", "Click the sign in button", "The user is signed in", "/", "text", "Invalid email or password!"),
    ("new", "DIFFERENT", "Open the first category", "The men's clothing products are listed", "/electronics.php", "url", "/electronics.php"),
    ("new", "DIFFERENT", "Change the quantity to 3", "The quantity field shows 3", "/cart.php", "value", "1"),
    ("new", "DIFFERENT", "Enter a negative quantity", "An error is shown", "/cart.php", "text", "Cart updated"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="The comparison question of Agent 3 against known pairs.")
    parser.add_argument("--runs", type=int, default=3)
    runs = parser.parse_args().runs
    agent = Explorer(make_client(), None, Site.load(AUTOMATION), TestData.load(AUTOMATION))
    right, total = Counter(), Counter()
    for n in range(runs):
        for group, answer, action, expected, path, kind, value in PAIRS:
            check = Check(kind, path, "" if kind == "url" else "getByTestId('element')", "" if kind == "visible" else value, shown=value)
            why = agent.differs(StepRun(CaseStep(1, action, expected), checks=[check]), Snapshot(agent.site.base_url + path, TITLES.get(path, "Shop"), ()))
            total[group, answer] += 1
            right[group, answer] += bool(why) == (answer == "DIFFERENT")
            if bool(why) != (answer == "DIFFERENT"):
                print(f"run {n + 1}, wrong: {expected!r} with {kind} {value!r} should be {answer}. {why}")
    for key in total:
        print(f"{key[0]:6} {key[1]:10} {right[key]}/{total[key]} right")


if __name__ == "__main__":
    main()
