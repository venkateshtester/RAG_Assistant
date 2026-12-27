// Step 1 of the test cases: Agent 1's analysis, one requirement at a time. A person corrects and approves it.
import { api, attempt, choice, dialog, empty, enc, fill, get, h, matches, needPerson, pill, run, search, STATE, work } from "../lib.js";

const LABEL = { GAP: "Missing in the requirement", CONFLICT: "Contradiction", IDEA: "Suggestion", QUESTION: "Open question", MISSING: "Criterion without a test", CHANGE: "Change request", SCREENSHOT: "Unchecked screenshot", NOTE: "Note" };
const APPROVED = ["approved", "in excel", "done"];
let filter = { text: "", state: "" };

export async function review(id) {
  const all = (await get("/api/overview")).requirements;
  const now = id || all.find((r) => r.state === "waiting")?.id || all[0]?.id;
  if (!now) return empty("No requirements loaded", "Load a requirements document first.", h("a", { class: "btn main", href: "#/documents" }, "Go to Documents"));
  const list = h("div");
  function draw() {
    const found = all.filter((r) => matches(filter.text, r.id, r.text, r.section) && (!filter.state || (filter.state === "approved" ? APPROVED.includes(r.state) : r.state === filter.state)));
    fill(list, found.map((r) => h("a", { href: `#/cases/review/${r.id}`, "aria-current": r.id === now && "true", test: `pick-${r.id}` }, h("b", { class: "mono" }, r.id),
      APPROVED.includes(r.state) ? pill("Approved", "good") : pill({ waiting: "To review", changed: "Changed" }[r.state] || STATE[r.state][0], STATE[r.state][1]), h("span", { class: "small" }, r.text))),
    !found.length && h("p", { class: "quiet small" }, "Nothing matches."));
  }
  draw();
  const next = all.slice(all.findIndex((r) => r.id === now) + 1).concat(all).find((r) => r.state === "waiting" && r.id !== now);
  const open = all.filter((r) => ["not analysed", "changed"].includes(r.state));
  return h("div", { class: "split" }, h("aside", { class: "card picker", "aria-label": "Requirements" }, h("div", { class: "top" },
    search(filter.text, (v) => { filter.text = v; draw(); }, "Search"), choice([["", "All"], ["waiting", "To review"], ["changed", "Requirement changed"], ["not analysed", "Not analysed"], ["approved", "Approved"]], filter.state, (v) => { filter.state = v; draw(); }, "State"),
    open.length > 0 && h("button", { class: "btn", onclick: () => run("analyse", { target: "all" }), test: "analyse-all" }, `Analyse ${open.length} new or changed`)), list),
  form(await get(`/api/reviews/${enc(now)}`), next?.id));
}

function form(r, next) {
  const dirty = () => { work.unsaved = true; };
  const f = r.facts;
  const about = h("div", { class: "card stack" }, h("div", { class: "row" }, h("h2", {}, h("span", { class: "mono" }, r.id), ` ${f.requirement}`), pill(...STATE[r.state]), r.version && h("span", { class: "small quiet" }, `Version ${r.version}`)),
    h("dl", { class: "facts" }, f.acceptance_criteria && [h("dt", {}, "Accepted when"), h("dd", {}, f.acceptance_criteria)], h("dt", {}, "Where"), h("dd", {}, `${f.section}, ${f.source}`),
      f.basis && [h("dt", {}, "Basis"), h("dd", {}, f.basis === "Proposed" ? "Proposed: expected, not seen in the app" : f.basis)], f.priority && [h("dt", {}, "Priority"), h("dd", {}, f.priority)],
      f.changed_by.length > 0 && [h("dt", {}, "Changed by"), h("dd", {}, f.changed_by.join(", "))], f.withdrawn_by && [h("dt", {}, "Withdrawn by"), h("dd", {}, f.withdrawn_by)]),
    f.screenshots.map((s) => h("details", { test: `shot-${s.id}` }, h("summary", {}, `Screenshot ${s.id}${s.caption ? `: ${s.caption}` : ""}`, " ", s.checked ? pill("Checked", "good") : pill("Not checked", "warn")),
      h("div", { class: "stack" }, h("p", { class: "small quiet" }, `Belongs to ${s.about}. ${s.before ? `Older than ${s.before}. ` : ""}Compare the picture with the text the agent read. Correct it in data/screenshots/screenshots.md, then load the document again.`),
        h("a", { href: `/api/screenshots/${s.id}.png`, target: "_blank" }, h("img", { src: `/api/screenshots/${s.id}.png`, alt: `Screenshot ${s.id}`, class: "shot", loading: "lazy" })), h("p", { class: "pre small" }, s.text)))),
    (f.linked.length > 0 || f.notes.length > 0) && h("details", {}, h("summary", {}, "Linked rows and earlier answers"), h("div", { class: "stack" }, f.linked.map((l) => h("p", { class: "pre small" }, l.text)), f.notes.map((n) => h("p", { class: "small" }, h("b", {}, `${n.id} (${n.by}) `), n.text)))));
  const analyse = (text) => h("button", { class: "btn main", onclick: () => run("analyse", { target: r.id }), test: "analyse" }, text);
  if (r.state === "withdrawn") return h("div", { class: "stack" }, about, h("p", { class: "note" }, "This requirement was withdrawn. There is nothing to review, and its earlier test cases should not be run."));
  if (!r.version) return h("div", { class: "stack" }, about, empty("Not analysed yet", "The agent lists what to test and what is unclear. You then review it.", analyse(`Analyse ${r.id}`)));

  const rows = h("div", { class: "stack" });
  const conditions = r.conditions.map((c) => ({ ...c }));
  const waits = [["none", "Can be tested"], ["clarify", "Needs clarification"], ...new Set([...r.questions.map((q) => `blocked: ${q}`), ...conditions.map((c) => c.depends).filter((d) => d.startsWith("blocked"))])].map((o) => Array.isArray(o) ? o : [o, `Blocked by: ${o.slice(9)}`]);
  const covers = [...new Set([...r.criteria.map((c) => c.id), ...conditions.map((c) => c.covers)])];
  const drawRows = () => fill(rows, conditions.map((c, n) => {
    const set = (k) => (e) => { c[k] = e.target.value; dirty(); };
    return h("div", { class: "cond" }, h("select", { "aria-label": "Type", value: c.type, onchange: set("type") }, r.types.map((t) => h("option", { value: t }, t[0].toUpperCase() + t.slice(1)))),
      h("select", { "aria-label": "Criterion", value: c.covers, onchange: set("covers"), title: r.criteria.find((x) => x.id === c.covers)?.text }, covers.map((x) => h("option", { value: x }, x))),
      h("textarea", { rows: 1, "aria-label": "Condition", value: c.condition, oninput: set("condition"), test: "condition" }), h("select", { "aria-label": "Can it be tested?", value: c.depends, onchange: set("depends") }, waits.map(([v, t]) => h("option", { value: v }, t))),
      h("button", { class: "btn text", "aria-label": `Remove condition ${n + 1}`, title: "Remove", onclick: () => { conditions.splice(n, 1); dirty(); drawRows(); } }, "\u00d7"),
      c.note && h("p", { class: "under small quiet" }, c.note));
  }), !conditions.length && h("p", { class: "quiet" }, "No conditions. Without one, no test cases are written."));
  drawRows();

  const answers = r.items.map((i) => ({ ...i, field: h("textarea", { rows: 1, value: i.answer, placeholder: "Your answer", "aria-label": `Answer: ${i.text}`, oninput: dirty, maxlength: 1000 }) }));
  const comment = h("textarea", { rows: 2, value: r.comments.join("\n"), oninput: dirty, placeholder: "Anything the test cases should follow, one remark per line" });

  async function save(reviewed) {
    if (!await needPerson()) return;
    const conflict = answers.find((a) => a.label === "CONFLICT" && !a.field.value.trim());
    if (reviewed && conflict && !await dialog("Approve with an open contradiction?", `Nobody has decided this yet:\n${conflict.text}`, "Approve anyway", { danger: true })) return;
    const saved = await attempt(() => api("PUT", `/api/reviews/${enc(r.id)}`, { stamp: r.stamp, reviewed, conditions, comments: comment.value.split("\n"), items: answers.map(({ label, text, field }) => ({ label, text, answer: field.value })) }),
      reviewed ? `${r.id} approved` : `${r.id} saved, not approved`);
    if (!saved) return;
    work.unsaved = false;
    if (reviewed && next) location.hash = `#/cases/review/${next}`;
    else dispatchEvent(new Event("refresh"));
  }

  return h("div", { class: "stack" }, about,
    r.state === "changed" && h("div", { class: "note warn row" }, h("span", { class: "grow" }, "The requirement or its answers changed after this analysis. Analyse it again: your approved lines are kept."), analyse("Analyse again")),
    r.old_rules && r.state !== "changed" && h("div", { class: "row small quiet" }, h("span", {}, "The test design rules changed since this analysis."), h("button", { class: "btn text", onclick: () => run("analyse", { target: r.id }), test: "analyse" }, "Analyse again")),
    h("div", { class: "card stack", test: "review-form" }, h("h2", {}, "What will be tested"), r.dropped.map((d) => h("p", { class: "note warn small" }, d)), r.unreadable.length > 0 && h("p", { class: "note warn small pre" }, `The agent cannot read these lines in the review file:\n${r.unreadable.join("\n")}`), rows,
      h("div", {}, h("button", { class: "btn", onclick: () => { conditions.push({ type: "positive", covers: covers[0], condition: "", why: "", depends: "none", note: "" }); dirty(); drawRows(); rows.lastElementChild.querySelector("textarea").focus(); }, test: "condition-add" }, "Add a condition")),
      h("details", {}, h("summary", {}, "What the criteria say"), h("dl", { class: "facts small" }, r.criteria.flatMap((c) => [h("dt", { class: "mono" }, c.id), h("dd", {}, c.text)]))),
      answers.length > 0 && [h("h2", {}, "What the agent is unsure about"), answers.map((a) => h("div", { class: "stack tight" }, h("p", {}, pill(LABEL[a.label] || a.label, a.label === "CONFLICT" ? "bad" : a.label === "QUESTION" ? "warn" : ""), " ", a.text), a.field))],
      h("label", { class: "field" }, "Comments for the test cases", comment),
      h("div", { class: "actions row" }, h("button", { class: "btn main", onclick: () => save(true), test: "approve" }, r.reviewed ? "Save and keep approved" : "Approve"),
        h("button", { class: "btn", onclick: () => save(false), test: "save-review" }, r.reviewed ? "Save and withdraw approval" : "Save without approving"), h("span", { class: "small quiet" }, "Only approved requirements get test cases."))));
}
