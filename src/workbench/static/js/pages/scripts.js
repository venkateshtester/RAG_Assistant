// Agent 4: Cucumber scripts. The list shows what is marked and how it went; the detail shows what a script really proves.
import { environmentPicker, api, attempt, caseStatus, choice, dialog, empty, enc, fill, get, h, head, matches, needPerson, pill, plural, resultPill, run, search } from "../lib.js";

const MEANING = {
  Passing: "The script passed twice and every step is checked. When the test case does something, the script was also shown to fail without its last action.", Incomplete: "The script runs, but part of an expected result has no check, or it would miss a broken feature. Do not rely on it yet.",
  Failing: "The script was written but fails.", Clarification: "The agent has a question. Answer it below, then generate again.", "Possible defect": "The app did not do what the test case expects. Check it by hand: defect, or wrong test case?",
  "Edited by a person": "Someone changed this script, so the agent leaves it alone.", "Not run": "The browser or the model had an error. Generate again.",
};
let chosen = "";

export async function show([id]) {
  if (id) return detail(id);
  let d;
  try { d = await get(`/api/scripts?name=${enc(chosen)}`); } catch (e) {
    if (e.status !== 404) throw e;
    return h("div", { class: "stack" }, head("Test scripts", ""), empty("No test cases yet", "Scripts are written from the test cases in the Excel.", h("a", { class: "btn main", href: "#/cases" }, "Go to Test cases")));
  }
  const marked = d.cases.filter((c) => c.marked);
  const filter = { text: "", which: marked.length ? "marked" : "all" };
  const body = h("tbody");
  const count = h("span", { class: "small quiet" });
  function draw() {
    const found = d.cases.filter((c) => (filter.which === "all" || (filter.which === "marked" ? c.marked : c.has_script)) && matches(filter.text, c.id, c.title, c.requirement, c.area));
    count.textContent = plural(found.length, "test case");
    fill(body, found.map(row), !found.length && h("tr", {}, h("td", { colspan: 6, class: "quiet" }, "No test case matches.")));
  }
  const row = (c) => h("tr", { test: `script-${c.id}` }, h("td", {}, h("input", { type: "checkbox", checked: c.marked, disabled: Boolean(c.not_ready) && !c.marked, "aria-label": `Automate ${c.id}`, title: c.not_ready, onchange: async (e) => {
    const want = e.target.checked;
    if (await needPerson() && await attempt(() => api("PATCH", `/api/workbook/${enc(d.workbook)}/cases/${enc(c.id)}`, { automate: want }))) dispatchEvent(new Event("refresh"));
    else e.target.checked = !want;
  } })), h("td", { class: "id mono" }, c.id), h("td", {}, c.title, c.not_ready && h("div", { class: "small quiet" }, `Not ready: ${c.not_ready}`), c.marked && c.waiting && h("div", { class: "small quiet" }, `Waits: ${c.waiting}`)), h("td", {}, caseStatus(c.case_status)),
  h("td", {}, resultPill(c.edited ? "Edited by a person" : c.result), c.outdated && h("div", { class: "small quiet" }, "Test case changed since"), c.tag && h("div", { class: "small quiet" }, `Reviewed: ${c.tag}`)),
  h("td", {}, (c.has_script || c.result) && h("a", { href: `#/scripts/${c.id}` }, "Open")));
  draw();
  const ready = marked.filter((c) => !c.not_ready && !c.waiting).length;

  async function generate() {
    const headed = h("input", { type: "checkbox" });
    const fresh = h("input", { type: "checkbox" });
    
    if (await dialog(`Generate ${plural(ready, "script")}`, h("div", { class: "stack" }, h("p", {}, "The agent runs each marked test case in the chosen environment, then writes a Playwright script and tests it. This can take a minute per test case."),
      h("label", { class: "check" }, headed, "Show the browser while it works"), h("label", { class: "check" }, fresh, "Write every script anew, also for unchanged test cases")), "Generate")) run("scripts", { workbook: d.workbook, headed: headed.checked, fresh: fresh.checked });
  }
  return h("div", { class: "stack" },
    head("Test scripts", "Mark the test cases you want automated. Only a test case with an accepted Pass (page Test execution) is automated. The agent tries each one in a real browser and writes a Cucumber scenario with step definitions that proves the expected result.",
      h("button", { class: "btn main", disabled: !ready, onclick: generate, test: "generate-scripts" }, ready ? `Generate ${plural(ready, "script")}` : marked.length ? "Accept a Pass first" : "Mark a test case first"),
      h("a", { class: "btn", href: "/api/automation.zip", download: "", test: "download-project" }, "Download project")),
    await environmentPicker(),
    h("div", { class: "row" }, h("div", { class: "grow" }, search("", (v) => { filter.text = v; draw(); }, "Search test cases")), choice([["marked", "Marked"], ["script", "With a script"], ["all", "All test cases"]], filter.which, (v) => { filter.which = v; draw(); }, "Show"),
      choice(d.all.map((n) => [n, n]), d.workbook, (v) => { chosen = v; dispatchEvent(new Event("refresh")); }, "Excel file"), count),
    h("div", { class: "card flush scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["Automate", "ID", "Test case", "Test case status", "Script", ""].map((t) => h("th", {}, t)))), body)),
    h("div", { class: "row" }, d.has_report && h("a", { class: "btn text", href: "/report/", target: "_blank" }, "Last test report"), h("button", { class: "btn text", onclick: () => run("weekly") }, "Weekly report"),
      h("button", { class: "btn text", onclick: () => run("pr_preview", { workbook: d.workbook }) }, "Preview the pull request")));
}

async function detail(id) {
  const s = await get(`/api/scripts/${enc(id)}?name=${enc(chosen)}`);
  const result = s.edited ? "Edited by a person" : s.result;
  const reason = h("input", { type: "text", "aria-label": "What was wrong", placeholder: "What was wrong? (needed for Rewrite)", maxlength: 500 });
  const tag = (t) => async () => { if (await run("tag", { case: id, tag: t, reason: reason.value })) reason.value = ""; };
  return h("div", { class: "stack" }, h("a", { href: "#/scripts" }, "All scripts"),
    head(`${s.id} ${s.title}`, "", s.has_script && h("button", { class: "btn main", onclick: () => run("run_script", { case: id }), test: "run-script" }, "Run this script"),
      s.marked && h("button", { class: "btn", test: "regenerate", onclick: () => run("scripts", { workbook: s.workbook, cases: [id], fresh: true }) }, "Generate again")),
    await environmentPicker(),
    h("div", { class: "card stack" }, h("div", { class: "row" }, resultPill(result), s.confidence !== null && s.confidence !== undefined && s.has_script && h("span", {}, `Confidence ${s.confidence} of 100`), s.at && h("span", { class: "small quiet" }, `Written ${s.at.replace("T", " ").slice(0, 16)}`)),
      h("p", {}, (result === "Passing" && !s.on_record ? "The script passed when it was written, but before the agent's stricter checks existed (every step checked, and a proof that it notices a broken feature). Generate it again to get them." : MEANING[result]) || (s.has_script ? "A script exists, but no run of it is on record." : "No script yet.")), s.outdated && h("p", { class: "note warn" }, "The test case changed after this script was written. Generate it again."),
      s.reasons.length > 0 && h("div", {}, h("h3", {}, "Why the confidence is not higher"), h("ul", {}, s.reasons.map((x) => h("li", {}, x)))), s.error && h("div", { class: "stack tight" }, h("h3", {}, "Error"), h("pre", {}, s.error))),
    s.questions.length > 0 && h("div", { class: "note warn stack tight" }, h("h2", {}, "Questions from the agent"), s.questions.map((q) => h("div", { class: "row" }, h("span", { class: "grow" }, q.text), q.answer ? pill("Answered", "good") : h("a", { href: `#/cases/items/${q.id}` }, "Answer")))),
    h("section", { class: "stack tight" }, h("h2", {}, "What the script does"), h("div", { class: "card flush scroll" }, h("table", { test: "script-steps" }, h("thead", {}, h("tr", {}, ["Step", "Test case says", "Script does", "Script checks"].map((t) => h("th", {}, t)))),
      h("tbody", {}, s.steps.map((x) => h("tr", {}, h("td", {}, x.no), h("td", {}, x.action, h("div", { class: "small quiet" }, `Expected: ${x.expected}`)), h("td", { class: "pre mono" }, x.did), h("td", { class: "pre mono" }, x.checked || (s.has_script ? pill("No check", "warn") : "")))))))),
    s.code && h("details", { class: "card", test: "code" }, h("summary", {}, h("h2", {}, "Code"), h("span", { class: "small quiet mono" }, s.path)), h("div", { class: "stack" }, h("div", {}, h("button", { class: "btn", onclick: () => attempt(() => navigator.clipboard.writeText(s.code), "Code copied") }, "Copy code")), h("pre", {}, s.code))),
    s.can_tag && h("div", { class: "card stack" }, h("h2", {}, "Your review of this script"), h("p", { class: "quiet" }, "The agent learns from corrections. Correct the script file first, then choose Small edit or Rewrite."), reason,
      h("div", { class: "row" }, [["accepted", "Accepted as written"], ["minor-edit", "Small edit"], ["rewrite", "Rewrite"]].map(([t, name]) => h("button", { class: "btn", "aria-pressed": String(s.tag === t), onclick: tag(t) }, name)))));
}
