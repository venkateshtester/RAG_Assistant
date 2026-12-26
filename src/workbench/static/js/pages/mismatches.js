// Where the review file and the Excel disagree. Both sides are shown; a person decides.
import { api, attempt, choice, dialog, empty, enc, fill, get, h, head, needPerson, pill, plural, run } from "../lib.js";

const TONE = { contradiction: "bad", "out of date": "warn", "one side only": "info" };
const NAME = { contradiction: "Contradiction", "out of date": "Out of date", "one side only": "On one side only" };
let chosen = "";

export async function show() {
  let d;
  const title = "Mismatches";
  const text = "The same decisions are kept in the review file and in the Excel. This page compares the two and never picks a side for you.";
  try { d = await get(`/api/mismatches?name=${enc(chosen)}`); } catch (e) {
    if (e.status !== 404) throw e;
    return h("div", { class: "stack" }, head(title, text), empty("Nothing to compare yet", e.message, h("a", { class: "btn main", href: "#/cases" }, "Go to Test cases")));
  }
  const all = (await get(`/api/workbook?name=${enc(d.workbook)}`)).all;
  let level = "";
  const list = h("div", { class: "stack", test: "mismatches" });
  function draw() {
    const found = d.mismatches.filter((m) => !level || m.level === level);
    fill(list, found.map(card), !found.length && empty("Both sides agree", `${plural(d.compared, "reviewed requirement")} compared with ${d.workbook}.`));
  }
  async function settle(m, to) {
    if (!await needPerson()) return;
    const answer = to === "excel" ? m.review_answer : m.excel_answer;
    const side = to === "excel" ? "Excel" : "review file";
    if (!await dialog("Copy this answer to the other side?", `${m.text}\n\nAnswer: ${answer || "(none: the item is open again)"}\n\nThis changes the ${side}.`, `Change the ${side}`)) return;
    const now = await attempt(() => api("POST", "/api/mismatches/answer", { workbook: d.workbook, requirement: m.requirement, label: m.label, text: m.text, item: m.item, to, answer }), `Answer copied to the ${side}`);
    if (now) { d = now; draw(); }
  }
  const actions = (m) => ({
    answer: () => [m.review_answer && h("button", { class: "btn", onclick: () => settle(m, "excel"), test: "use-review" }, "Use the review's answer"), m.excel_answer && h("button", { class: "btn", onclick: () => settle(m, "review"), test: "use-excel" }, "Use the Excel's answer")],
    update: () => h("button", { class: "btn main", onclick: async () => { if (await needPerson()) run("update", { workbook: d.workbook }); } }, "Update test cases"),
    analyse: () => h("button", { class: "btn main", onclick: () => run("analyse", { target: m.requirement }) }, "Analyse again"),
    review: () => null,
  }[m.fix] || (() => null))();
  const card = (m) => h("article", { class: "card stack", test: "mismatch" }, h("div", { class: "row" }, h("b", { class: "mono" }, m.requirement), h("h2", {}, m.title), pill(NAME[m.level], TONE[m.level])), m.text && h("p", {}, m.text),
    h("div", { class: "sides" }, h("div", {}, h("span", { class: "small quiet" }, "Review file"), h("p", { class: "pre" }, m.review)), h("div", {}, h("span", { class: "small quiet" }, "Excel"), h("p", { class: "pre" }, m.excel))),
    h("div", { class: "row" }, h("span", { class: "grow quiet" }, m.todo), actions(m), h("a", { class: "btn", href: `#/cases/review/${m.requirement}` }, "Open the review"), m.item && h("a", { class: "btn", href: `#/cases/items/${m.item}` }, "Open the item")));
  draw();
  return h("div", { class: "stack" }, head(title, text, h("button", { class: "btn", onclick: () => dispatchEvent(new Event("refresh")), test: "compare" }, "Compare again")),
    h("div", { class: "row" }, h("b", { test: "mismatch-count" }, d.mismatches.length === 1 ? "1 mismatch" : `${d.mismatches.length} mismatches`), choice([["", "Every kind"], ...d.levels.map((l) => [l, NAME[l]])], "", (v) => { level = v; draw(); }, "Kind"),
      choice(all.map((n) => [n, n]), d.workbook, (v) => { chosen = v; dispatchEvent(new Event("refresh")); }, "Excel file")),
    d.unused_answers.length > 0 && h("div", { class: "note row" }, h("span", { class: "grow" }, `${plural(d.unused_answers.length, "answer")} in the Excel not yet used by the agents.`), h("button", { class: "btn main", onclick: async () => { if (await needPerson()) run("update", { workbook: d.workbook }); } }, "Update test cases")), list);
}
