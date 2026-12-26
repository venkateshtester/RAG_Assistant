// The frame: navigation, which page to show, and the bar that follows a run.
// To add a page: write js/pages/<name>.js with `export async function show(parts)` that returns an element,
// and add one line to PAGES.

import { api, attempt, dialog, fill, get, h, toast, work } from "./lib.js";
import * as ask from "./pages/ask.js";
import * as documents from "./pages/documents.js";
import * as evals from "./pages/evals.js";
import * as executions from "./pages/executions.js";
import * as mismatches from "./pages/mismatches.js";
import * as overview from "./pages/overview.js";
import * as scripts from "./pages/scripts.js";
import * as testcases from "./pages/testcases.js";

const PAGES = [
  { id: "overview", name: "Overview", page: overview },
  { group: "Agents" },
  { id: "ask", name: "Ask the requirements", page: ask },
  { id: "cases", name: "Test cases", page: testcases },
  { id: "execution", name: "Test execution", page: executions },
  { id: "scripts", name: "Test scripts", page: scripts },
  { group: "Checks" },
  { id: "mismatches", name: "Mismatches", page: mismatches },
  { id: "evals", name: "Evals", page: evals },
  { group: "Setup" },
  { id: "documents", name: "Documents", page: documents },
];

// After a run: where its result is. [link text, address]
const RESULT = {
  analyse: ["Review the analysis", "#/cases/review"], generate: ["See the test cases", "#/cases/list"], update: ["See the test cases", "#/cases/list"],
  execute: ["See the results", "#/execution"], scripts: ["See the scripts", "#/scripts"], run_script: ["Open the test report", "/report/"], eval: ["See the result", "#/evals"], index: ["See the documents", "#/documents"],
  weekly: ["Download the report", "/api/files/"],  // the file name is in the log
};

const page = document.getElementById("page");
const foot = h("div", { class: "foot", test: "model" });
let shown = 0;
let here = location.hash;

function navigation(current) {
  fill(document.getElementById("nav"), h("div", { class: "brand" }, "Workbench"), PAGES.map((p) => p.group
    ? h("div", { class: "group" }, p.group)
    : h("a", { href: `#/${p.id}`, "aria-current": p.id === current && "page", test: `nav-${p.id}` }, p.name)), foot);
}

async function render(focus = true) {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  const entry = PAGES.find((p) => p.page && p.id === parts[0]) || PAGES[0];
  const mine = ++shown;
  work.unsaved = false;
  navigation(entry.id);
  const slow = setTimeout(() => fill(page, h("p", { class: "quiet wait" }, "Loading")), 300);
  let content;
  try { content = await entry.page.show(parts.slice(1)); } catch (e) {
    content = h("div", { class: "note bad stack" }, h("h2", {}, "This page could not be loaded"), h("p", {}, e.message),
      h("div", {}, h("button", { class: "btn", onclick: () => render() }, "Try again")));
  }
  clearTimeout(slow);
  if (mine !== shown) return;  // the person has moved on
  fill(page, content);
  document.querySelectorAll("#nav [aria-current], .tabs [aria-current]").forEach((a) => a.scrollIntoView({ block: "nearest", inline: "center" }));  // small screens
  if (focus) { page.focus({ preventScroll: true }); scrollTo(0, 0); }
}

addEventListener("hashchange", async () => {
  if (location.hash === here) return;
  const wanted = location.hash;
  if (work.unsaved) {
    history.replaceState(null, "", here || "#/");
    if (!await dialog("Leave without saving?", "Your changes on this page are not saved.", "Leave", { danger: true })) return;
    work.unsaved = false;
    history.replaceState(null, "", wanted);
  }
  here = wanted;
  render();
});
addEventListener("person", () => { if (!work.unsaved) render(false); });
addEventListener("refresh", () => render(false));

// ---- the run bar -----------------------------------------------------------------------------------------------

const bar = document.getElementById("run");
let job = null;
let log = "";
let offset = 0;
let logView = null;

const clock = (s) => s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
const lastLine = () => log.trimEnd().split("\n").pop() || "";

function drawBar() {
  if (!job) return fill(bar);
  const running = job.status === "running";
  const words = { running: "", done: "finished", failed: "failed", stopped: "stopped", interrupted: "was interrupted" }[job.status];
  let [text, address] = RESULT[job.kind] || [];
  if (address === "/api/files/") address += log.match(/^Saved: output\/(\S+)$/m)?.[1] || "";
  return fill(bar, h("div", { class: "strip", test: "run-bar", "data-status": job.status },
    h("b", { class: running ? "wait" : "" }, `${job.title} ${words}`.trim()), h("span", { class: "quiet" }, clock(job.seconds)),
    running && job.progress && h("span", {}, `${job.progress[0]} of ${job.progress[1]}`), h("span", { class: "last", title: lastLine() }, lastLine()),
    h("button", { class: "btn", onclick: showLog, test: "run-log" }, "Show log"),
    running ? h("button", { class: "btn", test: "run-stop", onclick: stopRun }, "Stop")
      : [job.status !== "stopped" && text && h("a", { class: "btn main", href: address, ...(address.startsWith("/") && { target: "_blank" }) }, text),
        h("button", { class: "btn text", onclick: () => { job = null; drawBar(); } }, "Close")]));
}

async function stopRun() {
  if (await dialog("Stop this run?", "Finished parts are kept. You can start it again later.", "Stop the run", { danger: true })) attempt(() => api("POST", "/api/stop", {}));
}

function showLog() {
  logView = h("pre", { test: "log" }, log || "Nothing printed yet.");
  dialog(job.title, h("div", { class: "stack tight" }, h("p", { class: "small quiet mono" }, job.command), logView), "", { wide: true }).then(() => { logView = null; });
  logView.scrollTop = logView.scrollHeight;
}

function follow(next) { job = { ...next }; log = ""; offset = 0; drawBar(); poll(); }

async function poll() {
  const id = job?.id;
  if (!id) return;
  try {
    const now = await get(`/api/jobs/${id}?offset=${offset}`);
    if (job?.id !== id) return;
    log += now.log;
    offset = now.offset;
    job = { ...now, progress: now.progress || job.progress };
    drawBar();
    if (logView && now.log) { logView.textContent = log; logView.scrollTop = logView.scrollHeight; }
    if (now.status === "running" || now.log.length > 100000) return void setTimeout(poll, 1000);
    if (work.unsaved) toast(`${job.title} finished. Save your changes, then reload the page to see the result.`);
    else render(false);
    dispatchEvent(new CustomEvent("run-done", { detail: job }));
  } catch { setTimeout(poll, 4000); }
}
addEventListener("run", (e) => follow(e.detail));

async function checkServer() {
  try {
    const s = await get("/api/status");
    fill(foot, h("span", { class: `dot${s.model_ok ? "" : " off"}` }), s.model, h("div", {}, s.model_ok ? (s.provider === "ollama" ? "Runs on this computer" : `Cloud model (${s.provider})`) : "Model is not running. Start Ollama."));
    if (s.job && s.job.id !== job?.id) follow(s.job);  // started in another window, or before a reload
  } catch { fill(foot, h("span", { class: "dot off" }), "Server does not answer"); }
}

render();
checkServer();
setInterval(checkServer, 10000);
