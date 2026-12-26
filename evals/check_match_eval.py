"""Agent 3: does the comparison (R-S32) see that a check is not what the test case expects?

Each pair is one step with a check that is TRUE on the page. SAME: the check fits the expected result.
DIFFERENT: it does not, and a script with it would be green for the wrong reason. "tuned" pairs were used to
word the question; "new" pairs were written afterwards, so their score is the honest one. No browser needed.

The second part (R-S36): an expected result that names several things, and the checks made so far. Does the agent
see which things nothing checks? "missed" is the dangerous mistake: a script that looks complete and is not.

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

# set, action, expected result, page, the checks (kind, what it shows), a word of each thing that nothing checks
PARTS = [
    ("tuned", "Open the product", "Image, name, price and Add to Cart are present", "/product.php?id=21",
     [("text", "Black T-Shirt"), ("text", "$19.99"), ("visible", "Add to Cart")], ["image"]),
    ("tuned", "Open the product", "Image, name, price and Add to Cart are present", "/product.php?id=21",
     [("visible", "img Black T-Shirt"), ("text", "Black T-Shirt"), ("text", "$19.99"), ("visible", "Add to Cart")], []),
    ("tuned", "Open the product", "Image, name, price and Add to Cart are present", "/product.php?id=21",
     [("text", "Black T-Shirt")], ["image", "price", "cart"]),
    ("tuned", "Click the Add to Cart button", "The total and badge update", "/cart.php", [("text", "Total: $19.99")], ["badge"]),
    ("tuned", "Click the Add to Cart button", "The total and badge update", "/cart.php", [("text", "Total: $19.99"), ("text", "Cart 1")], []),
    ("tuned", "Click the logout link", "The user is signed out and returned to the sign-in page", "/index.php", [("url", "/index.php")], []),
    ("tuned", "Click the sign in button", "The shop home page is opened and the user's name is shown", "/shop.php", [("url", "/shop.php")], ["name"]),
    ("tuned", "Submit the order", "The order is confirmed and the cart is emptied", "/order.php", [("text", "Thank you for your order")], ["cart"]),
    ("new", "Open the checkout", "The billing form, the order summary and the Place Order button are shown", "/checkout.php",
     [("visible", "Billing details"), ("visible", "Place Order")], ["summary"]),
    ("new", "Open the checkout", "The billing form, the order summary and the Place Order button are shown", "/checkout.php",
     [("visible", "Billing details"), ("text", "Order summary"), ("visible", "Place Order")], []),
    ("new", "Submit without a first name", "The form is not sent, and a message appears at the field", "/checkout.php",
     [("text", "First name is required")], []),
    ("new", "Click the remove action", "The row disappears and the total becomes zero", "/cart.php", [("text", "Your Cart is Empty")], ["total"]),
    ("new", "Click the remove action", "The row disappears and the total becomes zero", "/cart.php",
     [("text", "Your Cart is Empty"), ("text", "Total: $0")], []),
    ("new", "Select the 'Laptop' filter", "Only laptops are listed, with their name and price", "/electronics.php", [("text", "4 products")], ["name", "price"]),
    ("new", "Open the menu", "Links to Men, Women, Kids and Electronics are visible", "/shop.php",
     [("visible", "Shop Men Fashion"), ("visible", "Shop Women Fashion"), ("visible", "Electronics")], ["kids"]),
    ("new", "Open the menu", "Links to Men, Women, Kids and Electronics are visible", "/shop.php",
     [("visible", "Shop Men Fashion"), ("visible", "Shop Women Fashion"), ("visible", "Shop Kids Fashion"), ("visible", "Electronics")], []),
    ("new", "Click the sign in button with a wrong password", "An error is shown and the user stays on the sign-in page", "/",
     [("text", "Invalid email or password!")], ["sign-in"]),
    ("new", "Click the sign in button with a wrong password", "An error is shown and the user stays on the sign-in page", "/",
     [("text", "Invalid email or password!"), ("url", "/")], []),
]


def a_check(kind: str, path: str, value: str) -> Check:
    return Check(kind, path, "" if kind == "url" else "getByTestId('element')", "" if kind == "visible" else value, shown=value)


def parts(agent: Explorer, runs: int) -> None:
    n = Counter()
    for run in range(runs):
        for group, action, expected, path, made, open_ in PARTS:
            sr = StepRun(CaseStep(1, action, expected), checks=[a_check(kind, path, value) for kind, value in made])
            said = agent.not_checked(sr, Snapshot(agent.site.base_url + path, TITLES.get(path, "Shop"), ()))
            text = " ".join(said).lower()
            missed = [w for w in open_ if w not in text]
            verdict = "missed" if missed else "asked for nothing" if said and not open_ else "right"
            n[group, verdict] += 1
            if verdict != "right":
                print(f"run {run + 1}, {verdict}: {expected!r} with {[v for _, v in made]} should leave {open_}, gave {said}")
    for group in ("tuned", "new"):
        print(f"parts, {group:6}" + ", ".join(f" {v} {n[group, v]}" for v in ("right", "missed", "asked for nothing")))


def main() -> None:
    parser = argparse.ArgumentParser(description="The comparison question of Agent 3 against known pairs.")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--parts", action="store_true", help="only the second part")
    args = parser.parse_args()
    runs = args.runs
    agent = Explorer(make_client(), None, Site.load(AUTOMATION), TestData.load(AUTOMATION))
    if args.parts:
        return parts(agent, runs)
    right, total = Counter(), Counter()
    for n in range(runs):
        for group, answer, action, expected, path, kind, value in PAIRS:
            check = a_check(kind, path, value)
            why = agent.differs(StepRun(CaseStep(1, action, expected), checks=[check]), Snapshot(agent.site.base_url + path, TITLES.get(path, "Shop"), ()))
            total[group, answer] += 1
            right[group, answer] += bool(why) == (answer == "DIFFERENT")
            if bool(why) != (answer == "DIFFERENT"):
                print(f"run {n + 1}, wrong: {expected!r} with {kind} {value!r} should be {answer}. {why}")
    for key in total:
        print(f"{key[0]:6} {key[1]:10} {right[key]}/{total[key]} right")
    parts(agent, runs)


if __name__ == "__main__":
    main()
