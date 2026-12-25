# Domain view

A domain file holds what an experienced tester of that business domain checks without being
told. Agent 2 uses it in two ways (rules in `rules/domain.md`):

1. **Domain check.** Before writing test cases for an approved requirement, gemma compares
   the requirement with the matching points. A point the FSD does not answer (gap), or goes
   against (conflict), becomes an **Open item for the PO**, naming the point's ID.
2. **Domain flavor.** The same points go to Agent 2 while it writes the test cases, so test
   data, preconditions and step wording read like a domain tester wrote them. The points the
   agent used are named in the test case Notes.

The domain view **never adds a test case outside the requirements** and **never supplies an
expected result**. Expected results still come only from the FSD, notes and reviewer comments.

## Which file is used
`DOMAIN` in `src/rag_assistant/config.py` (default `ecommerce`), the `RAG_DOMAIN`
environment variable, or `--domain` on the command line. `--domain none` switches it off.
A new project (for example banking) only needs a new file here, `domains/banking.md`.

## Point format
One point per line:

```
- **D-EC01** [cart, checkout] The point, in one plain sentence.
```

- **ID:** unique within the file. A broken line or a duplicate ID stops the run.
- **Areas** in brackets: words that are matched against the FSD section title of the
  requirement (`cart` matches "3.5 Cart"). `all` matches every requirement. Use the words of
  your own FSD's section titles.
- Write what to **think about**, not the answer. "What happens to the cart on sign-out" is
  good. "The cart is kept on sign-out" is an assumption: the FSD or the PO decides that.

## Adding your own expertise
Add a line at the end with the next free ID, and put your initials in a comment line above
it if you like. Keep points short: every matching point is sent with every requirement.
Generic, public knowledge only. Never copy an employer's or client's documents here.
