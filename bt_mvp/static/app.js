import {request, showError, connectEvents} from "./api.js";
import {renderDocument, selectedAnchor} from "./document.js";
import {renderDiscussion, configureDiscussion, updateTurn, resetTurns} from "./discussion.js";

let state = null;
let editingVersion = null;
let events = null;
let anchor = null;
const filters = {active: "Open"};
const el = id => document.getElementById(id);
const safely = fn => async event => {
  if (event) event.preventDefault();
  try { showError(""); await fn(event); } catch (error) { showError(error.message); }
};
async function refresh() { state = await request("/api/state"); render(); }
function render() {
  el("title").textContent = state.title;
  el("spec-version").textContent = `v${state.spec.version}`;
  renderDocument(state);
  renderDiscussion(state, filters);
}
configureDiscussion(refresh);
function setEditing(value) {
  el("edit-pane").hidden = !value;
  el("document").hidden = value;
  el("edit-toggle").hidden = value;
  if (value) {
    editingVersion = state.spec.version;
    el("spec-editor").value = state.spec.markdown;
    el("spec-editor").focus();
  }
}
el("edit-toggle").onclick = () => setEditing(true);
el("cancel-edit").onclick = () => setEditing(false);
el("save-spec").onclick = safely(async () => {
  await request("/api/spec", {method: "PUT", body: JSON.stringify({
    markdown: el("spec-editor").value, note: el("version-note").value,
    expected_version: editingVersion, participant_id: sessionStorage.getItem("bt-participant") || "human"
  })});
  setEditing(false);
  await refresh();
});
function selectionChanged() {
  if (!state || !el("edit-pane").hidden) return;
  try {
    const selected = selectedAnchor(state);
    if (selected) {
      anchor = selected;
      el("selection-comment").hidden = false;
    }
  } catch (error) { showError(error.message); }
}
document.addEventListener("mouseup", selectionChanged);
document.addEventListener("keyup", selectionChanged);
el("selection-comment").onclick = () => {
  if (!anchor) return;
  el("selected-quote").textContent = anchor.quote;
  el("selected-quote").hidden = false;
  el("clear-anchor").hidden = false;
  el("selection-comment").hidden = true;
  el("comment-body").focus();
};
el("clear-anchor").onclick = () => {
  anchor = null;
  el("selected-quote").hidden = true;
  el("clear-anchor").hidden = true;
  el("selection-comment").hidden = true;
};
el("composer").onsubmit = safely(async () => {
  await request("/api/messages", {method: "POST", body: JSON.stringify({
    body: el("comment-body").value, anchor,
    participant_id: sessionStorage.getItem("bt-participant") || "human"
  })});
  el("comment-body").value = "";
  el("clear-anchor").click();
  filters.active = "Open";
  await refresh();
});
el("debate").onclick = safely(() => request("/api/debate", {method: "POST"}));
el("synthesize").onclick = safely(() => request("/api/synthesize", {method: "POST"}));
el("token-form").querySelector("form").onsubmit = safely(async () => {
  sessionStorage.setItem("bt-token", el("token").value);
  await refresh();
  el("token-form").hidden = true;
  el("token").value = "";
  if (events) events.close();
  boot();
});
function boot() {
  events = connectEvents(snapshot => {resetTurns(); state = snapshot; render();},
    event => {
      updateTurn(event);
      if (event.type !== "agent_delta")
        refresh().catch(error => showError(error.message));
    });
}
boot();
