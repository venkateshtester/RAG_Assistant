// Overview: where every requirement stands, and what waits for a person.
import { choice, fill, get, h, head, matches, person, pill, plural, search, STATE } from "../lib.js";

export async function show() {
  const d = await get("/api/overview");
  const filter = { text: "", state: "" };
  const body = h("tbody");
  const count = h("span", { class: "quiet small" });

  function rows() {
    const found = d.requirements.filter((r) => (!filter.state || r.state === filter.state) && matches(filter.text, r.id, r.text, r.section));
    count.textContent = plural(found.length, "requirement");
    fill(body, found.map((r) => h("tr", { test: `requirement-${r.id}` },
      h("td", { class: "id mono" }, r.id),
      h("td", {}, r.text, r.changed_by.length > 0 && h("div", { class: "small quiet" }, `Changed by ${r.changed_by.join(", ")}`)),
      h("td", { class: "quiet" }, r.section), h("td", {}, pill(...STATE[r.state])),
      h("td", { class: "num" }, r.cases || ""), h("td", { class: "num" }, r.open_items || ""),
      h("td", {}, r.next && h("a", { href: r.where === "review" ? `#/cases/review/${r.id}` : `#/cases/${r.where === "items" ? "items" : "list"}/${r.id}` }, r.next)))));
  }
  rows();

  const total = d.stages[0].count || 1;
  return h("div", { class: "stack" },
    head("Overview", "From requirement to automated test. Each stage needs a person's approval before the next one starts."),
    h("section", { class: "card flush stages", "aria-label": "Progress" }, d.stages.map((s) => h("div", {}, h("b", {}, s.count), s.name,
      h("div", { class: "bar" }, h("i", { width: Math.round(100 * s.count / total) }))))),
    d.workbook && h("p", { class: "small quiet" }, `Test cases, scripts and open items are counted in the newest Excel, ${d.workbook}.`),
    todo(d),
    h("section", { class: "stack tight" }, h("div", { class: "row" }, h("h2", {}, "Requirements"), count, h("span", { class: "push" }),
      h("div", {}, search("", (v) => { filter.text = v; rows(); }, "Search requirements")),
      choice([["", "Every state"], ...Object.entries(STATE).map(([k, [text]]) => [k, text])], "", (v) => { filter.state = v; rows(); }, "State")),
    h("div", { class: "card flush scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["ID", "Requirement", "Section", "State"].map((t) => h("th", {}, t)),
      h("th", { class: "num" }, "Test cases"), h("th", { class: "num" }, "Open items"), h("th", {}, "Next step"))), body))));
}

function todo(d) {
  const role = person().role;
  const items = (r) => d.waiting_for[r] && [`${plural(d.waiting_for[r], "open item")} for the ${r === "PO" ? "product owner" : r.toLowerCase()}`, `#/cases/items/for:${r}`, r === role];
  const list = [
    d.mismatches > 0 && [`${plural(d.mismatches, "mismatch")} between the review and the Excel`.replace("mismatchs", "mismatches"), "#/mismatches", true],
    d.to_review > 0 && [`${plural(d.to_review, "analysis").replace("analysiss", "analyses")} to review`, "#/cases/review", role !== "Developer"],
    items("PO"), items("Tester"), items("Developer"),
    d.cases_to_review > 0 && [`${plural(d.cases_to_review, "test case")} nobody has reviewed yet`, "#/cases/list", role === "Tester"],
  ].filter(Boolean).sort((a, b) => b[2] - a[2]);
  if (!list.length) return h("p", { class: "note" }, "Nothing waits for a person right now.");
  return h("section", { class: "stack tight" }, h("h2", {}, "Waiting for a person"), h("div", { class: "card flush list", test: "todo" },
    list.map(([text, address, mine]) => h("div", { class: "row" }, h("a", { href: address }, text), mine && role && pill("For you", "info")))));
}
