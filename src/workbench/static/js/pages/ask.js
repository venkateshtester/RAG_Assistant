// Agent 1 for people: ask about the requirements, get an answer with its sources.
import { api, attempt, fill, h, head, pill, toast, work } from "../lib.js";

const EXAMPLES = ["What is the maximum quantity per item?", "What happens when a signed-out user opens a shop page?", "Which requirements are only proposed?", "What does an empty cart show?"];
const KEEP = "chat";
const REMEMBER = 5; // earlier questions sent along, so a follow-up is understood (MAX_TURNS in followup.py)
let talk = [];
try { talk = JSON.parse(sessionStorage.getItem(KEEP)) || []; } catch { talk = []; }
let waiting = false;

const CITED = /\[([^\[\]]+)\]/g;
const nice = (id) => /^oq\d+$/.test(id) ? "Open question" : id;

export async function show() {
  const list = h("div", { class: "chat", test: "chat", "aria-live": "polite" });
  const input = h("textarea", { rows: 1, maxlength: 1000, placeholder: "Ask a question, or a follow-up", "aria-label": "Your question", test: "question",
    onkeydown: (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } } });
  const button = h("button", { class: "btn main", onclick: () => send(), test: "send" }, "Ask");

  function draw() {
    button.disabled = waiting;
    fill(list, talk.length === 0 && h("div", { class: "stack" }, h("h2", {}, "Try one of these"),
      h("div", { class: "row" }, EXAMPLES.map((q) => h("button", { class: "btn", onclick: () => send(q) }, q)))), talk.map(turn));
  }
  async function send(text = input.value) {
    const question = text.trim();
    if (!question || waiting) return;
    input.value = "";
    waiting = true;
    const turns = talk.filter((t) => t.result).slice(-REMEMBER).map((t) => ({ question: t.result.question, answer: t.result.answer }));
    talk.push({ question });
    draw();
    list.lastElementChild.scrollIntoView({ block: "end" });
    const mine = talk[talk.length - 1];
    try { mine.result = await api("POST", "/api/ask", { question, turns }); } catch (e) { mine.error = e.message; }
    waiting = false;
    sessionStorage.setItem(KEEP, JSON.stringify(talk.slice(-30)));
    draw();
    if (list.isConnected) list.lastElementChild.scrollIntoView({ block: "nearest" });
    else if (!work.unsaved) toast("Your answer is ready under Ask the requirements.");
  }
  draw();
  return h("div", { class: "stack" },
    head("Ask the requirements", "Answers come only from the loaded documents, with their sources. Follow-up questions work: the last 5 questions of this chat are remembered.",
      h("button", { class: "btn", onclick: () => { if (waiting) return; talk = []; sessionStorage.removeItem(KEEP); draw(); }, title: "Forget this conversation and start again", test: "new-chat" }, "New chat")),
    list, h("div", { class: "composer" }, input, button));
}

function turn(t) {
  return [h("div", { class: "question" }, t.question),
    t.result ? answer(t.result) : t.error ? h("div", { class: "note bad", test: "ask-error" }, t.error)
      : h("p", { class: "quiet wait" }, "Reading the requirements. This takes about 10 seconds, longer the first time")];
}

function answer(r) {
  const sources = h("div", { class: "stack tight" });
  const boxes = Object.fromEntries(r.citations.map((c) => [c.id, source(c)]));
  if (r.citations.length) fill(sources, h("h3", {}, "Sources"), h("div", { class: "card flush list" }, Object.values(boxes)));
  const open = (id) => { const box = boxes[id]; if (box) { box.open = true; box.scrollIntoView({ block: "nearest", behavior: "smooth" }); } };

  const text = h("div", { class: "say pre", test: "answer" });
  let at = 0;
  for (const m of r.answer.matchAll(CITED)) {
    text.append(r.answer.slice(at, m.index));
    for (const id of m[1].split(",").map((x) => x.trim())) text.append(boxes[id] ? h("button", { class: "cite", onclick: () => open(id), title: "Show the source" }, nice(id)) : `[${nice(id)}]`);
    at = m.index + m[0].length;
  }
  text.append(r.answer.slice(at));

  const doubts = r.checks.filter((c) => !c.supported);
  return h("div", { class: "answer", "data-status": r.status },
    r.asked && h("p", { class: "small quiet", test: "understood" }, "Understood as: ", h("b", {}, r.question)),
    h("div", { class: "row" },
    r.status === "undecided" ? pill("Undecided in the document", "warn") : r.status === "out_of_scope" ? pill("Not in the documents") : null,
    r.verified === true && pill("Checked against its sources", "good"), r.verified === false && pill("Not fully confirmed", "warn")),
  text,
  r.verified === false && h("div", { class: "note warn stack tight" }, h("b", {}, "Check this against the sources before you use it"),
    doubts.length ? doubts.map((c) => h("div", {}, `"${c.claim}"`, h("div", { class: "small" }, c.reason))) : "The check did not finish."),
  sources, feedback(r));
}

function source(c) {
  const lines = c.kind === "open_question" ? [c.text.split("Question:").pop().trim()] : c.text.split("\n").slice(2);
  const pairs = lines.map((l) => l.match(/^([^:]{2,28}): (.*)$/));
  return h("details", {}, h("summary", {}, h("b", { class: "mono" }, nice(c.id)), h("span", { class: "quiet" }, c.section),
    c.basis_status && pill(c.basis_status, c.basis_status === "Proposed" ? "warn" : ""), c.severity && pill(`Severity: ${c.severity}`)),
  h("div", { class: "stack" }, pairs.some(Boolean) ? h("dl", { class: "facts" }, lines.flatMap((l, n) => pairs[n] ? [h("dt", {}, pairs[n][1]), h("dd", {}, pairs[n][2])] : [h("dt"), h("dd", {}, l)]))
    : h("p", {}, lines.join(" ")), h("p", { class: "small quiet" }, c.source)));
}

function feedback(r) {
  const box = h("div", { class: "row" });
  const save = async (rating, comment = "") => { if (await attempt(() => api("POST", "/api/feedback", { request_id: r.request_id, rating, comment }))) { r.rated = rating; sessionStorage.setItem(KEEP, JSON.stringify(talk.slice(-30))); draw(); } };
  function ask() {
    const why = h("input", { type: "text", "aria-label": "What was wrong or missing?", placeholder: "What was wrong or missing? (optional)", maxlength: 500 });
    fill(box, h("div", { class: "grow" }, why), h("button", { class: "btn", onclick: () => save("down", why.value), test: "feedback-send" }, "Send"));
    why.focus();
  }
  function draw() {
    fill(box, r.rated ? h("span", { class: "small quiet" }, "Thanks. Your rating is stored and shown under Evals.")
      : [h("span", { class: "small quiet" }, "Was this right?"), h("button", { class: "btn text", onclick: () => save("up"), test: "feedback-up" }, "Yes"), h("button", { class: "btn text", onclick: ask, test: "feedback-down" }, "No")]);
  }
  draw();
  return box;
}
