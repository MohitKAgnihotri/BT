import {request, showError, connectEvents} from "./api.js";
import {renderDocument, selectedAnchor} from "./document.js";
import {renderDiscussion, configureDiscussion, updateTurn, resetTurns} from "./discussion.js";
import {showHistory} from "./history.js";

let state = null;
let editingVersion = null;
let events = null;
let anchor = null;
let refreshSequence = 0;
let decisionVersion = null;
const filters = {active: "Open"};
const el = id => document.getElementById(id);
const safely = fn => async event => {
  if (event) event.preventDefault();
  try { showError(""); await fn(event); } catch (error) { showError(error.message); }
};
async function refresh() {
  const sequence = ++refreshSequence;
  const snapshot = await request("/api/state");
  if (sequence !== refreshSequence) return;
  state = snapshot;
  render();
}
function render() {
  el("title").textContent = state.title;
  el("spec-version").textContent = `v${state.spec.version}` + (state.decision ?
    ` · ${state.decision.outcome}${state.decision_current ? "" : " (older version)"}` : "");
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
el("history-toggle").onclick = safely(() => showHistory(state));
const openDrawer = (id, focus) => {
  el(id).hidden = false;
  el(focus).focus();
};
el("identity-toggle").onclick = () => openDrawer("identity-form", "display-name");
el("identity-form").querySelector("form").onsubmit = safely(async () => {
  const participant = await request("/api/participants", {method: "POST",
    body: JSON.stringify({display_name: el("display-name").value})});
  sessionStorage.setItem("bt-participant", participant.id);
  el("identity-form").hidden = true;
  await refresh();
  el("identity-toggle").focus();
});
el("decision-toggle").onclick = () => {
  decisionVersion = state.spec.version;
  openDrawer("decision-form", "decision-outcome");
};
el("decision-form").querySelector("form").onsubmit = safely(async () => {
  await request("/api/decision", {method: "POST", body: JSON.stringify({
    outcome: el("decision-outcome").value, rationale: el("rationale").value,
    expected_version: decisionVersion, participant_id: sessionStorage.getItem("bt-participant") || "human"
  })});
  el("decision-form").hidden = true;
  await refresh();
  el("decision-toggle").focus();
});
document.querySelectorAll("[data-close]").forEach(b => {
  b.onclick = () => {el(b.dataset.close).hidden = true; el("edit-toggle").focus();};
});
el("report").onclick = safely(async () => {
  const response = await fetch("/api/report", {headers: {
    "X-BT-Workspace": sessionStorage.getItem("bt-token") || "1"}});
  if (!response.ok) throw new Error("Could not retrieve report");
  const url = URL.createObjectURL(new Blob([await response.text()], {type: "text/markdown"}));
  const link = document.createElement("a");
  link.href = url; link.download = "review-report.md"; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
el("token-form").querySelector("form").onsubmit = safely(async () => {
  sessionStorage.setItem("bt-token", el("token").value);
  await refresh();
  el("token-form").hidden = true;
  el("token").value = "";
  if (events) events.close();
  boot();
});
function boot() {
  events = connectEvents(snapshot => {++refreshSequence; resetTurns(); state = snapshot; render();},
    event => {
      updateTurn(event);
      if (event.type !== "agent_delta")
        refresh().catch(error => showError(error.message));
    });
}
boot();
