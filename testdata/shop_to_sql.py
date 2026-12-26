"""The demo shop's public product list as a MySQL script, so the test database matches the site.

    curl -s https://shop.qaautomationlabs.com/js/products.js -o /tmp/products.js
    uv run python testdata/shop_to_sql.py /tmp/products.js > testdata/demo_shop.sql

The site stores the brand of an electronics product in its "size" field; here it gets its own column.
"""

import re
import sys
from datetime import date
from pathlib import Path

TABLE = """CREATE DATABASE IF NOT EXISTS demo_shop CHARACTER SET utf8mb4;
USE demo_shop;
DROP TABLE IF EXISTS products;
CREATE TABLE products (
  id       INT PRIMARY KEY,
  name     VARCHAR(100) NOT NULL,
  category VARCHAR(20)  NOT NULL,
  type     VARCHAR(20)  NOT NULL,
  size     VARCHAR(5),
  brand    VARCHAR(20),
  colour   VARCHAR(20)  NOT NULL,
  price    INT          NOT NULL
);"""


def products(js: str) -> list[dict[str, str]]:
    blocks = re.findall(r"\{(.*?)\}", js.split("window.PRODUCTS", 1)[1], re.DOTALL)
    return [{k: text or number for k, text, number in re.findall(r'(\w+):\s*(?:"([^"]*)"|(\d+))', b)} for b in blocks]


def text(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"


def row(p: dict[str, str]) -> str:
    electronics = p["category"] == "Electronics"
    size, brand = ("NULL", text(p["size"])) if electronics else (text(p["size"]), "NULL")
    return (f"({int(p['id'])}, {text(p['name'])}, {text(p['category'])}, {text(p['subcategory'])}, "
            f"{size}, {brand}, {text(p['color'])}, {int(p['price'])})")


if __name__ == "__main__":
    found = products(Path(sys.argv[1]).read_text())
    if len(found) != 85:  # BR-01
        sys.exit(f"Expected 85 products, found {len(found)}: has the site changed its file?")
    print(f"-- The {len(found)} products of shop.qaautomationlabs.com, read {date.today()} by shop_to_sql.py.")
    print(TABLE)
    print("INSERT INTO products (id, name, category, type, size, brand, colour, price) VALUES")
    print(",\n".join(map(row, found)) + ";")
