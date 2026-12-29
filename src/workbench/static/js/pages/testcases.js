// Agent 2: review what to test, generate test cases into the team's Excel, answer the open items.
import { api, attempt, caseStatus, choice, dialog, empty, enc, fill, get, h, head, matches, needPerson, person, pill, plural, run, search } from "../lib.js";
import { review } from "./review.js";

let chosen = "";  // which Excel; "" = the newest

export async function show([tab = "list", detail = ""]) {
  let book = null;
  try { book = await get(`/api/workbook?name=${enc(chosen)}`); } catch (e) { if (e.status !== 404) throw e; chosen = ""; }
  const open = book ? book.items.filter((i) => i.status === "Open" && i.type !== "awaiting review").length : 0;
  const tabs = [["review", "1. Review the analysis"], ["list", `2. Test cases${book ? ` (${book.cases.length})` : ""}`], ["items", `3. Open items${book ? ` (${open})` : ""}`]];
  return h("div", { class: "stack" },
    head("Test cases", "First approve what to test. Then the agent writes the test cases into your Excel, and puts everything it is unsure about in Open items.",
      book && h("a", { class: "btn main", href: `/api/files/${enc(book.name)}`, download: "", test: "download-excel" }, "Download Excel"),
      book?.coverage && h("a", { class: "btn", href: `/api/files/${enc(book.coverage)}`, download: "", test: "download-coverage" }, "Download coverage")),
    h("div", { class: "tabs" }, tabs.map(([id, name]) => h("a", { href: `#/cases/${id}`, "aria-current": id === tab && "page", test: `tab-${id}` }, name))),
    tab === "review" ? await review(detail) : [book && bookBar(book, detail), !book ? nothing() : tab === "items" ? items(book, detail) : cases(book, detail)]);
}

const nothing = () => empty("No test cases yet", "Approve at least one requirement in step 1. Then generate its test cases.",
  h("button", { class: "btn main", onclick: () => generate(), test: "generate" }, "Generate test cases"));

function bookBar(book, detail) {
  const { answers, reviews } = book.to_apply;
  const news = [answers.length && plural(answers.length, "answer"), reviews.length && `${plural(reviews.length, "changed review")} (${reviews.slice(0, 6).join(", ")}${reviews.length > 6 ? ", ..." : ""})`].filter(Boolean);
  return h("div", { class: "stack" }, h("div", { class: "row" },
    h("label", { class: "row small quiet" }, "Excel file", choice(book.all.map((n) => [n, n]), book.name, (v) => { chosen = v; dispatchEvent(new Event("refresh")); }, "Excel file")),
    book.name !== book.all[0] && pill("Older file", "warn"),
    h("button", { class: "btn push", onclick: () => generate(detail), test: "generate" }, "Generate a new Excel")),
  book.open_in_excel && h("p", { class: "note warn" }, `${book.name} is open in Excel. Save and close it there before you change something here.`),
  news.length > 0 && h("div", { class: "note row", test: "to-apply" }, h("span", { class: "grow" }, `${news.join(" and ")} not yet in the test cases.`),
    h("button", { class: "btn main", disabled: !book.can_update, test: "update", onclick: async () => { if (await needPerson()) run("update", { workbook: book.name }); } }, "Update test cases")));
}

async function generate(id = "") {  // id: the requirement the person came from
  const target = h("input", { type: "text", value: /^[A-Z]+-[A-Z0-9-]+$/.test(id) ? id : "", placeholder: "FR-01 FR-24, or 3.5 Cart", test: "target" });
  const fresh = h("input", { type: "checkbox" });
  const ok = await dialog("Generate test cases", h("div", { class: "stack" },
    h("p", {}, "A new Excel is made with only the approved requirements you choose. Your earlier files stay as they are."),
    h("label", { class: "field" }, "Only these requirements or this section (empty: every approved one)", target),
    h("label", { class: "check" }, fresh, "Ask the model again, also where nothing changed")), "Generate");
  if (ok && await run("generate", { target: target.value.trim() || "all", fresh: fresh.checked })) chosen = "";
}

// ---- test cases ------------------------------------------------------------------------------------------------

const REVIEW_TONE = { Accepted: "good", Edited: "info", Rejected: "bad", Unnecessary: "" };

function cases(book, detail) {
  const filter = { text: detail, status: "", review: "" };
  const list = h("div", { class: "card flush list", test: "cases" });
  const count = h("span", { class: "small quiet" });
  function draw() {
    const found = book.cases.filter((c) => (!filter.status || c.status === filter.status) && matches(filter.text, c.id, c.requirement, c.title, c.area, c.condition)
      && (!filter.review || (filter.review === "none" ? !c.review : c.review === filter.review)));
    count.textContent = plural(found.length, "test case");
    fill(list, found.map((c) => one(book, c)), !found.length && h("div", { class: "quiet" }, "No test case matches these filters."));
  }
  draw();
  return h("div", { class: "stack" }, h("div", { class: "row" }, h("div", { class: "grow" }, search(filter.text, (v) => { filter.text = v; draw(); }, "Search test cases")),
    choice([["", "Every status"], ["Draft", "Ready"], ["Needs clarification", "Needs clarification"], ["Blocked", "Blocked"]], "", (v) => { filter.status = v; draw(); }, "Status"),
    choice([["", "Every review"], ["none", "Not reviewed"], ...Object.keys(REVIEW_TONE).map((r) => [r, r])], "", (v) => { filter.review = v; draw(); }, "Review"), count), list);
}

function one(book, c) {
  const box = h("details", { test: `case-${c.id}` });
  const url = `/api/workbook/${enc(book.name)}/cases/${enc(c.id)}`;
  async function change(what, done) {
    if (!await needPerson()) return draw();
    const saved = await attempt(() => api("PATCH", url, what), done);
    if (saved) Object.assign(c, saved);
    return draw();
  }
  function draw() { fill(box, summary(), box.open && body()); }
  const summary = () => h("summary", {}, h("b", { class: "mono" }, c.id), h("span", { class: "grow" }, c.title), pill(c.type), caseStatus(c.status),
    c.review && pill(c.review, REVIEW_TONE[c.review]), c.automate && pill("Automate", "info"));

  function body(editing = false) {
    const fields = c.steps.map((s) => ({ action: h("textarea", { "aria-label": "Action", value: s.action }), expected: h("textarea", { "aria-label": "Expected result", value: s.expected }) }));
    const comment = h("textarea", { rows: 1, value: c.comment, "aria-label": "Reviewer comment", placeholder: "What should change? The agent uses this next time.", onchange: (e) => change({ comment: e.target.value }, "Comment saved") });
    return h("div", { class: "stack" },
      h("dl", { class: "facts" }, h("dt", {}, "Tests"), h("dd", {}, c.condition), h("dt", {}, "Requirement"), h("dd", {}, h("a", { href: `#/cases/review/${c.requirement}` }, c.requirement), ` ${c.covers}`),
        h("dt", {}, "Why"), h("dd", {}, c.why), c.preconditions && [h("dt", {}, "Before you start"), h("dd", { class: "pre" }, c.preconditions)],
        c.basis === "Proposed" && [h("dt", {}, "Basis"), h("dd", {}, "Proposed: not in the app yet, so a failure is not a defect.")]),
      c.steps.length ? h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["Step", "Action", "Expected result", "Based on"].map((t) => h("th", {}, t)))),
        h("tbody", {}, c.steps.map((s, n) => h("tr", {}, h("td", {}, n + 1), h("td", {}, editing ? fields[n].action : s.action),
          h("td", {}, editing ? fields[n].expected : s.expected, s.note && h("div", { class: "small quiet" }, s.note)), h("td", {}, basis(s.source))))))) : h("p", { class: "note warn" }, "No steps yet: this test case waits for an answer in Open items."),
      c.notes && h("details", {}, h("summary", {}, "Notes from the agent"), h("p", { class: "pre small" }, c.notes)),
      editing ? h("div", { class: "row" }, h("button", { class: "btn main", test: "steps-save", onclick: () => change({ steps: fields.map((f) => ({ action: f.action.value, expected: f.expected.value })) }, `${c.id} saved as Edited`) }, "Save steps"),
        h("button", { class: "btn", onclick: draw }, "Cancel"))
        : h("div", { class: "row" }, ["Accepted", "Rejected", "Unnecessary"].map((r) => h("button", { class: "btn", "aria-pressed": String(c.review === r), test: `review-${r.toLowerCase()}`,
          onclick: () => change({ review: c.review === r ? "" : r }) }, { Accepted: "Accept", Rejected: "Reject", Unnecessary: "Not needed" }[r])),
        c.steps.length > 0 && h("button", { class: "btn", test: "steps-edit", onclick: () => fill(box, summary(), body(true)) }, "Edit steps"),
        h("label", { class: "check push" }, h("input", { type: "checkbox", checked: c.automate, disabled: Boolean(c.not_ready), test: "automate", onchange: (e) => change({ automate: e.target.checked }) }), "Write a script for this")),
      c.not_ready && h("p", { class: "small quiet" }, `Cannot be automated yet: ${c.not_ready}`),
      h("label", { class: "field" }, "Reviewer comment", comment));
  }
  box.addEventListener("toggle", (e) => { if (e.target === box) draw(); });
  draw();
  return box;
}

const SOURCE = { FSD: "Requirement", REVIEW: "Your review", ASSUMED: "Assumed by the agent" };
const basis = (s) => s === "ASSUMED" ? pill(SOURCE[s], "warn") : h("span", { class: "quiet" }, SOURCE[s] || s);

// ---- open items --------------------------------------------------------------------------------------------------------

const FOR = { PO: "Product owner", Tester: "Tester", Developer: "Developer" };

function items(book, detail) {
  const mine = person().role;
  const all = book.items.filter((i) => i.type !== "awaiting review");  // those are step 1
  const filter = { text: detail.startsWith("for:") ? "" : detail, status: "Open", for: detail.startsWith("for:") ? detail.slice(4) : detail || !all.some((i) => i.for === mine) ? "" : mine, type: "" };
  const list = h("div", { class: "card flush list", test: "items" });
  const count = h("span", { class: "small quiet" });
  function draw() {
    const found = all.filter((i) => (!filter.status || i.status === filter.status) && (!filter.for || i.for === filter.for) && (!filter.type || i.type === filter.type)
      && matches(filter.text, i.id, i.text, i.requirements.join(" "), i.cases));
    count.textContent = plural(found.length, "item");
    fill(list, found.map((i) => item(book, i)), !found.length && h("div", { class: "quiet" }, "Nothing here for these filters."));
  }
  draw();
  const types = [...new Set(all.map((i) => i.type))].sort();
  return h("div", { class: "stack" }, h("p", { class: "quiet" }, "The agent does not guess. Answer what you know, then choose Update test cases to have it used."),
    h("div", { class: "row" }, h("div", { class: "grow" }, search(filter.text, (v) => { filter.text = v; draw(); }, "Search open items")),
      choice([["", "For everyone"], ...Object.entries(FOR)], filter.for, (v) => { filter.for = v; draw(); }, "Raised for"),
      choice([["Open", "Open"], ["Resolved", "Answered"], ["", "Open and answered"]], "Open", (v) => { filter.status = v; draw(); }, "Status"),
      choice([["", "Every type"], ...types.map((t) => [t, t[0].toUpperCase() + t.slice(1)])], "", (v) => { filter.type = v; draw(); }, "Type"), count), list);
}

function item(book, i) {
  const box = h("div", { class: "stack tight", test: `item-${i.id}` });
  const url = `/api/workbook/${enc(book.name)}/items/${enc(i.id)}`;
  function draw() {
    const answer = h("textarea", { rows: 1, value: i.answer, "aria-label": `Answer to ${i.id}`, placeholder: "Your answer", maxlength: 600, test: "answer" });
    fill(box, h("div", { class: "row small quiet" }, i.requirements.map((r) => h("a", { class: "mono", href: `#/cases/review/${r}` }, r)), pill(i.type), h("span", {}, `For: ${FOR[i.for] || i.for}`), i.since && h("span", {}, `Since ${i.since}`)),
      h("p", {}, i.text), h("div", { class: "row" }, h("div", { class: "grow" }, answer), h("button", { class: "btn", test: "answer-save", onclick: async () => {
        if (!await needPerson()) return;
        const saved = await attempt(() => api("PATCH", url, { answer: answer.value }), answer.value.trim() ? "Answer saved in the Excel" : "Answer removed, the item is open again");
        if (saved) { Object.assign(i, saved); draw(); }
      } }, i.status === "Resolved" ? "Change answer" : "Save answer"), i.status === "Resolved" && pill("Answered", "good")));
  }
  draw();
  return box;
}

