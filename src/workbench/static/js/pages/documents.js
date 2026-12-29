// The source documents: which are loaded, and adding a new one or a change request.
import { api, attempt, dialog, enc, get, h, head, needPerson, pill, plural, run } from "../lib.js";

export async function show() {
  const list = await get("/api/documents");
  const file = h("input", { type: "file", accept: ".docx", hidden: "", test: "document-file", onchange: () => { if (file.files[0]) upload(file.files[0]); } });
  return h("div", { class: "stack" }, head("Documents", "All answers and test cases come from these Word files.", h("button", { class: "btn main", onclick: () => file.click(), test: "document-add" }, "Add a document"), file),
    h("p", { class: "note warn" }, "Never add employer, client or personal documents to this project."),
    h("div", { class: "card flush scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["Document", "Contains", "State", ""].map((t) => h("th", {}, t)))), h("tbody", {}, list.map((d) => h("tr", {}, h("td", {}, d.title || d.name, h("div", { class: "small quiet" }, d.name, d.date && `, ${d.date}`)),
      h("td", {}, d.loaded ? `${plural(d.parts, "part")}: ${Object.entries(d.ids).map(([k, n]) => `${n} ${k}`).join(", ")}` : ""), h("td", {}, d.loaded ? pill("Loaded", "good") : pill("Not loaded")), h("td", {}, d.on_disk && h("button", { class: "btn", onclick: () => run("index", { document: d.name }) }, d.loaded ? "Load again" : "Load"))))))),
    h("details", { class: "card" }, h("summary", {}, h("h2", {}, "How a document must look")), h("ul", {}, ["Requirements are rows in Word tables with a column named ID, or use cases: headings with a number such as UC-AB-002.", "IDs look like FR-01, BR-01, NFR-01, GAP-01 or UC-AB-002 and are used in one document only.", "Sections use the Word heading styles, Heading 1 to 9.", "Open questions start with \u2610.", "Screenshots can stand in the text or in a table row. Name the requirement in the caption, such as Figure 1: Cart page (FR-24).", "A change request is a table with CR-01 IDs and the columns Change (Add, Modify or Remove) and Affects."].map((t) => h("li", {}, t)))));
}

async function upload(f) {
  if (!await needPerson()) return;
  let found;
  const send = (replace) => api("PUT", `/api/documents/${enc(f.name)}?replace=${replace}`, f);
  try { found = await send(false); } catch (e) {
    if (e.status !== 409) return void attempt(() => { throw e; });
    if (!await dialog("Replace this document?", `${f.name} already exists. The old file is kept in output/history.`, "Replace", { danger: true })) return;
    found = await attempt(() => send(true));
  }
  if (!found) return;
  dispatchEvent(new Event("refresh"));
  if (await dialog("Load this document?", `${f.name} has ${plural(found.parts, "part")}: ${Object.entries(found.ids).map(([k, n]) => `${n} ${k}`).join(", ")}.${found.pictures ? ` It also has ${plural(found.pictures, "picture")}; reading a new one takes about 10 seconds.` : ""}\n\nAfter loading, analyse the new or changed requirements.`, "Load")) run("index", { document: f.name });
}
