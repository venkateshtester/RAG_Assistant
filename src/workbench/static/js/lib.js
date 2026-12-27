// Shared helpers. Every text goes through h(), which writes text and never HTML,
// so text from a document, a model or a tested web page cannot run as code here.

export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) el.addEventListener(name.slice(2), value);
    else if (name === "value") el.value = value;
    else if (name === "width") el.style.width = `${value}%`;  // the only style set from code
    else if (name === "checked" || name === "open" || name === "selected" || name === "disabled") el[name] = Boolean(value);
    else el.setAttribute(name === "test" ? "data-testid" : name, value === true ? "" : value);
  }
  add(el, kids);
  if (tag === "select" && props?.value !== undefined) el.value = props.value;  // its options exist only now
  return el;
}

function add(el, kids) {
  for (const kid of kids.flat(Infinity)) {
    if (kid !== null && kid !== undefined && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
  }
}

export function fill(el, ...kids) { el.replaceChildren(); add(el, kids); return el; }

// ---- who is working ------------------------------------------------------------------------------

export function person() {
  try { return JSON.parse(localStorage.getItem("person")) || { name: "", role: "" }; } catch { return { name: "", role: "" }; }
}

export async function askPerson() {
  const now = person();
  const name = h("input", { type: "text", value: now.name, maxlength: 60, autocomplete: "name", test: "person-name" });
  const role = h("select", { value: now.role || "Tester", test: "person-role" },
    ["Tester", "PO", "Developer"].map((r) => h("option", { value: r }, r === "PO" ? "Product owner" : r)));
  const ok = await dialog("Who is working?", h("div", { class: "stack" },
    h("p", { class: "quiet" }, "Your name and role are stored with your answers and approvals. This is not a login."),
    h("label", { class: "field" }, "Name", name), h("label", { class: "field" }, "Role", role)), "Save");
  if (!ok || !name.value.trim()) return false;
  localStorage.setItem("person", JSON.stringify({ name: name.value.trim(), role: role.value }));
  dispatchEvent(new Event("person"));
  return true;
}

/** True when a name is set; asks for it when it is not. */
export async function needPerson() { return Boolean(person().name && person().role) || askPerson(); }

// ---- server ---------------------------------------------------------------------------------------------

export async function api(method, path, body) {
  const raw = body instanceof Blob;
  let answer;
  try {
    answer = await fetch(path, {
      method, body: body === undefined ? undefined : raw ? body : JSON.stringify(body),
      headers: { "X-Who": encodeURIComponent(JSON.stringify(person())), ...(body !== undefined && !raw && { "Content-Type": "application/json" }) },
    });
  } catch { throw new Error("The workbench server does not answer. Is it still running in the terminal?"); }
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error(typeof data.detail === "string" ? data.detail : `The server had an error (${answer.status}). Its terminal shows more.`), { status: answer.status });
  return data;
}
export const get = (path) => api("GET", path);
export const enc = encodeURIComponent;

// ---- messages and dialogs -----------------------------------------------------------------------------------

export function toast(text, bad = false) {
  const el = h("div", { class: `toast${bad ? " bad" : ""}`, test: bad ? "error" : "message" }, h("span", { class: "grow pre" }, text),
    h("button", { class: "btn text", "aria-label": "Close message", onclick: () => el.remove() }, "Close"));
  document.getElementById("toasts").append(el);
  setTimeout(() => el.remove(), bad ? 15000 : 4000);
}

/** Runs an action; a failure always reaches the person. Returns undefined when it failed. */
export async function attempt(action, done = "") {
  try { const r = await action(); if (done) toast(done); return r; } catch (e) { toast(e.message, true); return undefined; }
}

export function dialog(title, content, action = "", { danger = false, wide = false } = {}) {
  return new Promise((resolve) => {
    const box = h("dialog", { class: wide ? "wide" : "", "aria-label": title }, h("form", { method: "dialog", class: "stack" },
      h("h2", {}, title), typeof content === "string" ? h("p", { class: "pre" }, content) : content,
      h("div", { class: "row" }, h("span", { class: "push" }), h("button", { class: "btn", value: "" }, action ? "Cancel" : "Close"),
        action && h("button", { class: `btn ${danger ? "danger" : "main"}`, value: "ok", test: "dialog-ok" }, action))));
    // Enter in a text field means the action, not the first button (Cancel)
    box.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); if (action) box.close("ok"); } });
    box.addEventListener("close", () => { resolve(box.returnValue === "ok"); box.remove(); });
    document.body.append(box);
    box.showModal();
  });
}

// ---- small pieces used on several pages --------------------------------------------------------------------------

export const pill = (text, tone = "") => h("span", { class: `pill ${tone}` }, text);
export const go = (hash) => { location.hash = hash; };
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function head(title, text, ...actions) {
  document.title = `${title} | Workbench`;
  const me = person();
  return h("header", { class: "head" }, h("div", {}, h("h1", {}, title), text && h("p", {}, text)), h("div", { class: "row" }, actions,
    h("button", { class: "btn text", onclick: askPerson, test: "person" }, me.name ? `${me.name}, ${me.role}` : "Set your name")));
}

export function empty(title, text, ...actions) {
  return h("div", { class: "card empty" }, h("h2", {}, title), h("p", {}, text), actions);
}

/** A filter that calls back on every change: choice([["", "All"], ["Open", "Open"]], value, fn, "Status") */
export function choice(options, value, change, label) {
  return h("select", { "aria-label": label, value, test: `filter-${label.toLowerCase().replaceAll(" ", "-")}`, onchange: (e) => change(e.target.value) },
    options.map(([v, text]) => h("option", { value: v }, text)));
}
export function search(value, change, label = "Search") {
  return h("input", { type: "search", value, placeholder: label, "aria-label": label, test: "search", oninput: (e) => change(e.target.value) });
}
export const matches = (query, ...texts) => { const all = texts.join(" ").toLowerCase(); return query.toLowerCase().split(/\s+/).every((w) => all.includes(w)); };

const STATUS = { Draft: ["Ready", "good"], Blocked: ["Blocked", "bad"], "Needs clarification": ["Needs clarification", "warn"] };
export const caseStatus = (s) => pill(...(STATUS[s] || [s, ""]));
const RESULT = { Passing: "good", Failing: "bad", "Possible defect": "bad", Incomplete: "warn", Clarification: "warn", "Not run": "warn", "Edited by a person": "info" };
export const resultPill = (r) => pill(r || "No run yet", RESULT[r] || "");
export const STATE = {
  "not analysed": ["Not analysed", ""], changed: ["Requirement changed", "warn"], waiting: ["Waiting for review", "warn"],
  approved: ["Approved", "info"], "in excel": ["Has open items", "info"], done: ["Test cases ready", "good"], withdrawn: ["Withdrawn", ""],
};

// ---- unsaved work ---------------------------------------------------------------------------------------------------

export const work = { unsaved: false };
addEventListener("beforeunload", (e) => { if (work.unsaved) e.preventDefault(); });

// ---- runs --------------------------------------------------------------------------------------------------------------

const OPENS_APP = ["execute", "scripts", "run_script", "tag"];
let environment = null;  // null: the usual one of the server

/** Where the agents work: shown beside the buttons that start them. */
export async function environmentPicker() {
  const e = await get("/api/environments");
  if (!e.all.some((x) => x.name === environment)) environment = e.now;
  const address = h("span", { class: "small quiet mono", test: "environment-address" });
  const show = () => { address.textContent = e.all.find((x) => x.name === environment).address || "No address set: fill in automation/.env"; };
  show();
  return h("div", { class: "row" }, h("span", {}, "Environment"), e.all.length > 1
    ? choice(e.all.map((x) => [x.name, x.name || "Standard"]), environment, (v) => { environment = v; show(); }, "Environment")
    : h("b", {}, environment || "Standard"), address);
}

/** Start a run. The bar at the bottom of the page follows it (app.js). */
export async function run(kind, params = {}) {
  if (environment && OPENS_APP.includes(kind)) params = { ...params, env: environment };
  const job = await attempt(() => api("POST", `/api/jobs/${kind}`, params));
  if (job) dispatchEvent(new CustomEvent("run", { detail: job }));
  return job;
}
