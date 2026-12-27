// Draws the test pictures of evals/screenshot_eval.py from HTML, so their exact text is known. All content is invented.
//   node evals/screenshots/make.cjs        (needs npm install in automation/)
const path = require("path"), fs = require("fs");
const { chromium } = require(path.join(__dirname, "../../automation/node_modules/playwright"));

const CSS = `body{font:15px/1.4 Arial;margin:0;background:#f5f6f8;color:#222}header{background:#1f3a5f;color:#fff;padding:14px 24px;display:flex;gap:28px}
main{padding:24px;max-width:1100px}label{display:block;margin-top:14px;font-weight:600}input,select{padding:8px;width:320px;border:1px solid #aaa;border-radius:4px;display:block;margin-top:4px}
.err{color:#b00020;font-size:13px}.bad{border-color:#b00020}button{margin-top:20px;padding:10px 18px;border:0;border-radius:4px;background:#1f6feb;color:#fff;font-size:15px}button.sec{background:#ddd;color:#222}button[disabled]{background:#b9c7da}
table{border-collapse:collapse;width:100%;background:#fff}td,th{border:1px solid #ddd;padding:10px;text-align:left}.box{background:#fdecea;border:1px solid #b00020;padding:12px;margin:12px 0}`;
const top = "<header><b>Demo Shop</b><span>Shop</span><span>Cart (2)</span><span>Logout</span></header><main>";
const row = (...c) => `<tr>${c.map((x) => `<td>${x}</td>`).join("")}</tr>`, heads = (...c) => `<tr>${c.map((x) => `<th>${x}</th>`).join("")}</tr>`;

const PAGES = {
  // the prompts were written with these three
  address: [1280, 800, `${top}<h2>Delivery address</h2><label>Full name *</label><input value="Asha Kumar"><label>Street and house number *</label><input class=bad><div class=err>Enter your street and house number</div>
    <label>Postal code *</label><input class=bad value="12AB"><div class=err>Postal code must be 6 digits</div><label>Country *</label><select><option>India</select><label>Phone (optional)</label><input>
    <button disabled>Continue to payment</button> <button class=sec>Back to cart</button>`],
  cartlimit: [1280, 800, `${top}<h2>Your cart</h2><div class=box>You can order at most 5 gift cards per order</div><table>${heads("Product", "Price", "Quantity", "Total", "")}${row("Gift Card", "$25.00", "6", "$150.00", "Remove")}${row("Black T-Shirt", "$150.00", "1", "$150.00", "Remove")}</table>
    <p><b>Subtotal: $300.00</b></p><button disabled>Proceed to checkout</button> <button class=sec>Continue shopping</button>`],
  orders: [1280, 800, `${top}<h2>My orders</h2><label>Status</label><select><option>All</select><table style="margin-top:16px">${heads("Order number", "Date", "Status", "Total", "Actions")}${row("ORD-1042", "12 Dec 2026", "Delivered", "$82.50", "View details | Return items")}${row("ORD-1057", "20 Dec 2026", "Shipped", "$19.99", "View details | Track parcel")}${row("ORD-1063", "26 Dec 2026", "Processing", "$240.00", "View details | Cancel order")}</table>
    <p>Showing 3 of 3 orders</p><p style="font-size:12px;color:#666">Orders can be returned within 30 days of delivery.</p>`],
  // new to the prompts
  dialog: [700, 420, `<body style="background:#111;color:#eee"><div style="margin:50px auto;width:480px;background:#23272f;border-radius:10px;padding:24px"><h3>Cancel order ORD-1063?</h3><p>The order is refunded to your card within 5 working days.</p>
    <label>Reason *</label><select style="background:#111;color:#eee"><option>Ordered by mistake</select><p style="color:#ffb4a9">Orders that are already shipped cannot be cancelled.</p><button class=sec>Keep order</button> <button style="background:#c62828">Cancel order</button></div>`],
  phone: [390, 844, `<div style="padding:16px"><h2>Create account</h2><label>Email</label><input style="width:330px" class=bad value="asha@example"><div class=err>Enter a valid email address</div><label>Password</label><input style="width:330px" class=bad type=password value="abc"><div class=err>Use at least 10 characters and one number</div>
    <label>Repeat password</label><input style="width:330px" type=password><p><input type=checkbox style="display:inline;width:auto"> I accept the terms of use</p><button style="width:350px" disabled>Create account</button><p style="text-align:center;color:#1f6feb">I already have an account</p>`],
  coupon: [1280, 800, `${top}<div style="display:flex;gap:30px"><div style="flex:2"><h2>Payment</h2><label>Card number</label><input value="4111 1111 1111 1111"><label>Expiry date</label><input value="12/28"><label>Security code</label><input placeholder="3 digits"><p>Your card is charged when the order is shipped.</p><button>Pay now</button></div>
    <div style="flex:1;background:#fff;padding:18px"><h3>Order summary</h3><p>Subtotal <b>$300.00</b></p><p>Shipping <b>$0.00</b></p><p style="color:#1b7f3b">Free shipping from $200</p><label>Coupon code</label><input style="width:200px" class=bad value="SAVE20"><div class=err>This coupon has expired</div><button class=sec>Apply</button><p>Total <b>$300.00</b></p></div></div>`],
  stock: [1440, 900, `<header style="background:#fff;color:#222;border-bottom:1px solid #ccc"><b>Shop Admin</b><span>Products</span><span>Stock</span><span>Reports</span><span>Users</span></header><main style="max-width:1400px;font-size:12px"><h2>Stock levels</h2><div style="display:flex;gap:20px"><div><label>Warehouse</label><select><option>Chennai</select></div><div><label>Below minimum only</label><input type=checkbox style="width:auto"></div></div><button>Export to Excel</button>
    <table style="margin-top:14px">${heads("SKU", "Product", "In stock", "Reserved", "Minimum", "Next delivery", "State")}${row("TS-001", "Black T-Shirt", "42", "3", "20", "04 Jan 2027", "OK")}${row("TS-002", "White T-Shirt", "8", "6", "20", "04 Jan 2027", "Low")}${row("GC-025", "Gift Card", "0", "0", "50", "-", "Sold out")}${row("HP-110", "Headphones", "15", "1", "10", "11 Jan 2027", "OK")}${row("MN-270", "Monitor 27 inch", "4", "4", "5", "18 Jan 2027", "Low")}</table><p>5 products, 2 below minimum</p><p>A product at 0 is hidden in the shop after 24 hours.</p>`],
};

(async () => {
  const browser = await chromium.launch(), page = await browser.newPage();
  for (const [name, [width, height, html]] of Object.entries(PAGES)) {
    await page.setViewportSize({ width, height });
    await page.setContent(`<style>${CSS}</style>${html}`);
    await page.screenshot({ path: path.join(__dirname, `${name}.png`) });
  }
  await page.setViewportSize({ width: 300, height: 160 });  // no screen: must not be used
  await page.setContent('<body style="margin:0"><svg width=300 height=160><circle cx=80 cy=80 r=55 fill=orange /><path d="M120 120 L200 30 L280 120Z" fill=teal /></svg>');
  await page.screenshot({ path: path.join(__dirname, "logo.png") });
  await browser.close();
})();
