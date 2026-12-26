// Evals: how good the agents are, which checks are due, and a button to run them.
import { empty, get, h, head, pill, plural, run } from "../lib.js";

const STATE = { run: ["Due", "warn"], "fix first": ["Check the answer key first", "warn"], "up to date": ["Up to date", "good"] };
const minutes = (s) => s < 90 ? `${s} seconds` : `${Math.round(s / 60)} minutes`;
const AGENT = { RAG: "Ask the requirements", "Agent 1": "Requirement analysis", "Agent 2": "Test cases", "Agent 3": "Test execution", "Agent 4": "Test scripts" };

export async function show() {
  const d = await get("/api/evals");
  const groups = Object.keys(AGENT).map((a) => [AGENT[a], d.evals.filter((e) => e.agent === a)]).concat([["Other", d.evals.filter((e) => !AGENT[e.agent])]]).filter(([, l]) => l.length);
  return h("div", { class: "stack" }, head("Evals", "Each eval runs an agent on questions with known answers. Run one after the agent, its rules or the model changed. New requirements alone are no reason."),
    groups.map(([name, list]) => h("section", { class: "stack tight" }, h("h2", {}, name), h("div", { class: "card flush list" }, list.map(one)))), use(d.real_use));
}

function one(e) {
  return h("details", { test: `eval-${e.name}` }, h("summary", {}, h("b", { class: "grow" }, e.title), e.numbers[0] && h("span", {}, `${e.numbers[0].value} `, h("span", { class: "quiet" }, e.numbers[0].label)), pill(...STATE[e.state]),
    h("button", { class: "btn", test: `run-${e.name}`, onclick: (ev) => { ev.preventDefault(); run("eval", { name: e.name }); } }, "Run")),
  h("div", { class: "stack" }, e.fix_first.map((t) => h("p", { class: "note warn" }, h("b", {}, "First: "), t)), e.why.length > 0 && h("p", {}, h("b", {}, "Why run it: "), e.why.join("; ")),
    h("p", { class: "small quiet" }, `Last run: ${e.last_run || "never"}.${e.seconds ? ` It took ${minutes(e.seconds)} last time.` : ""}`),
    (e.numbers.length > 0 || e.history.length > 0) && h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Result"), h("th", { class: "num" }, "Latest"), e.history.map((r) => h("th", { class: "num" }, r.date)))),
      h("tbody", {}, e.numbers.map((n) => h("tr", {}, h("td", {}, n.label), h("td", { class: "num" }, h("b", {}, n.value)), e.history.map((r) => h("td", { class: "num" }, r.numbers.find((x) => x.label === n.label)?.value ?? "")))))))));
}

function use(u) {
  return h("section", { class: "stack tight" }, h("h2", {}, `Real questions, last ${u.days} days`), !u.asked ? empty("No questions yet", "Questions asked in this workbench or the terminal are counted here.") : h("div", { class: "card stack" },
    h("p", {}, `${plural(u.asked, "question")} asked, ${u.refused.reduce((n, r) => n + r.times, 0)} not answered from the documents, ${u.up} rated right, ${u.down.length} rated wrong.`),
    u.refused.length > 0 && h("div", {}, h("h3", {}, "Not answered: is a document missing?"), h("ul", {}, u.refused.map((r) => h("li", {}, r.question, r.times > 1 && ` (${r.times} times)`, r.closest.length > 0 && h("span", { class: "small quiet" }, ` Closest: ${r.closest.join(", ")}`))))),
    u.down.length > 0 && h("div", {}, h("h3", {}, "Rated wrong"), h("ul", {}, u.down.map((r) => h("li", {}, r.question, r.comment && h("div", { class: "small quiet" }, r.comment)))))));
}
