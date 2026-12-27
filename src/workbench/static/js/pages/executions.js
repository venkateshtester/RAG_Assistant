// Agent 3: test execution. The list shows what is marked and its result; the detail shows each step with its screenshot.
import { environmentPicker, api, attempt, choice, dialog, empty, enc, fill, get, h, head, matches, needPerson, pill, plural, run, search } from "../lib.js";

const PENDING = "Pending Result Verification";
const TONE = { Pass: "good", Fail: "bad", [PENDING]: "warn" };
const MEANING = {
  Pass: "Every step was done, and the page showed every part of every expected result.",
  Fail: "The page contradicts an expected result, also after a second look. Defect, or wrong test case? A person decides.",
  [PENDING]: "The agent could not decide. The reason is below: check that part by hand.",
  "Not run": "The site, the browser or the model did not work. This says nothing about the application.",
};
const result = (r) => pill(r || "No result yet", TONE[r] || "");
let chosen = "";

const change = async (book, id, body, done) => { if (await needPerson() && await attempt(() => api("PATCH", `/api/workbook/${enc(book)}/cases/${enc(id)}`, body), done)) dispatchEvent(new Event("refresh")); };

export async function show([id]) {
  if (id) return detail(id);
  let d;
  try { d = await get(`/api/executions?name=${enc(chosen)}`); } catch (e) {
    if (e.status !== 404) throw e;
    return h("div", { class: "stack" }, head("Test execution", ""), empty("No test cases yet", "The agent executes the test cases in the Excel.", h("a", { class: "btn main", href: "#/cases" }, "Go to Test cases")));
  }
  const marked = d.cases.filter((c) => c.marked);
  const ready = marked.filter((c) => !c.problem);
  const filter = { text: "", which: marked.length ? "marked" : "all" };
  const body = h("tbody");
  const count = h("span", { class: "small quiet" });
  const row = (c) => h("tr", { test: `execution-${c.id}` },
    h("td", {}, h("input", { type: "checkbox", checked: c.marked, disabled: Boolean(d.missing) || !c.has_steps, "aria-label": `Execute ${c.id}`, onchange: async (e) => { const want = e.target.checked; e.target.checked = !want; await change(d.workbook, c.id, { execute: want }); } })),
    h("td", { class: "id mono" }, c.id), h("td", {}, c.title, (c.problem || !c.has_steps) && h("div", { class: "small quiet" }, c.problem || "Has no steps yet")),
    h("td", {}, result(c.result), c.date && h("div", { class: "small quiet" }, `${c.date.slice(0, 10)}, ${c.by_agent ? `by the agent${c.environment && ` on ${c.environment}`}` : "by a person"}`)),
    h("td", {}, c.review ? pill(c.review, "good") : c.result && c.by_agent ? pill("Needs your review", "warn") : ""),
    h("td", {}, c.has_run && h("a", { href: `#/execution/${c.id}` }, "Open")));
  function draw() {
    const found = d.cases.filter((c) => (filter.which === "all" || (filter.which === "marked" ? c.marked : c.by_agent && !c.review)) && matches(filter.text, c.id, c.title, c.requirement, c.area));
    count.textContent = plural(found.length, "test case");
    fill(body, found.map(row), !found.length && h("tr", {}, h("td", { colspan: 6, class: "quiet" }, "No test case matches.")));
  }
  draw();
  async function execute() {
    if (await dialog(`Execute ${plural(ready.length, "test case")}`, "The agent does every step in the chosen environment, takes a screenshot of each one and writes the results into the Excel. This can take a minute per test case. A result a person entered is never replaced.", "Execute")) run("execute", { workbook: d.workbook });
  }
  return h("div", { class: "stack" },
    head("Test execution", "Mark the test cases that are fine to execute. The agent runs them in a real browser. Only a Pass you accepted here goes on to the test scripts.",
      h("button", { class: "btn main", disabled: !ready.length, onclick: execute, test: "execute" }, ready.length ? `Execute ${plural(ready.length, "test case")}` : "Mark a test case first")),
    await environmentPicker(),
    d.missing && h("p", { class: "note warn" }, d.missing),
    h("div", { class: "row" }, h("div", { class: "grow" }, search("", (v) => { filter.text = v; draw(); }, "Search test cases")),
      choice([["marked", "Marked"], ["review", "Needs your review"], ["all", "All test cases"]], filter.which, (v) => { filter.which = v; draw(); }, "Show"),
      choice(d.all.map((n) => [n, n]), d.workbook, (v) => { chosen = v; dispatchEvent(new Event("refresh")); }, "Excel file"), count),
    h("div", { class: "card flush scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["Execute", "ID", "Test case", "Result", "Your review", ""].map((t) => h("th", {}, t)))), body)));
}

async function detail(id) {
  const c = await get(`/api/executions/${enc(id)}?name=${enc(chosen)}`);
  const r = c.run;
  const link = (f) => `/api/evidence/${enc(r.run)}/${f.split("/").map(enc).join("/")}`;
  const review = (body, done) => () => change(c.workbook, id, body, done);
  return h("div", { class: "stack" }, h("a", { href: "#/execution" }, "All test cases"),
    head(`${c.id} ${c.title}`, "", c.marked && !c.problem && h("button", { class: "btn main", test: "execute-again", onclick: () => run("execute", { workbook: c.workbook, cases: [id] }) }, r ? "Execute again" : "Execute")),
    await environmentPicker(),
    !r ? empty("Not executed yet", "Mark the test case and execute it.") : [
      h("div", { class: "card stack" }, h("div", { class: "row" }, result(r.status), h("span", { class: "small quiet" }, `Run ${r.at.replace("T", " ").slice(0, 16)}, ${Math.round(r.seconds)} s${r.env ? `, on ${r.env}` : ""}`), c.in_excel && c.result !== r.status && h("span", {}, "Changed by a person to ", result(c.result))),
        h("p", {}, MEANING[r.status]), r.reason && h("p", { class: "note warn" }, r.reason),
        c.outdated && h("p", { class: "note warn" }, "The test case changed after this run. Execute it again."),
        r.look.length > 0 && h("div", {}, h("h3", {}, "Look here first"), h("ul", {}, r.look.map((x) => h("li", {}, x)))),
        (r.prepared || []).length > 0 && h("p", { class: "small quiet" }, `Set up by the agent before step 1: ${r.prepared.join("; ")}`)),
      c.in_excel && !c.outdated && h("div", { class: "card stack", test: "execution-review" }, h("h2", {}, "Your review of this result"), h("p", { class: "quiet" }, "Look at the screenshots first. The test scripts need an accepted Pass."),
        h("div", { class: "row" }, h("button", { class: "btn", "aria-pressed": String(c.review === "Accepted"), test: "accept-result", onclick: review({ execution_review: "Accepted" }, "Result accepted") }, `Accept ${c.result}`),
          ["Pass", "Fail", PENDING].filter((s) => s !== c.result).map((s) => h("button", { class: "btn", onclick: review({ execution_result: s }, "Result changed") }, `Change to ${s.split(" ")[0]}`)), c.review && pill(c.review, "good"))),
      h("div", { class: "card flush scroll" }, h("table", { test: "execution-steps" }, h("thead", {}, h("tr", {}, ["Step", "Test case says", "What the agent did", "What it saw", "Result", "Evidence"].map((t) => h("th", {}, t)))),
        h("tbody", {}, r.steps.map((s) => h("tr", {}, h("td", {}, s.no), h("td", {}, s.action, h("div", { class: "small quiet" }, `Expected: ${s.expected}`)), h("td", { class: "pre mono" }, s.did), h("td", {}, s.saw || s.reason), h("td", {}, result(s.status)),
          h("td", {}, [...s.shots, ...(s.files || []).map((f) => f.file)].map((f) => h("div", {}, h("a", { href: link(f), target: "_blank" }, f.split("/").pop())))))))))],
    c.history.length > 1 && h("details", { class: "card" }, h("summary", {}, h("h2", {}, "Earlier runs")), h("ul", {}, c.history.map((x) => h("li", {}, `${x.at.replace("T", " ").slice(0, 16)}: ${x.status}`)))));
}
