import {request, showError, connectEvents} from "./api.js";
import {renderDocument} from "./document.js";

let state = null;
let editingVersion = null;
let events = null;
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
}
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
    expected_version: editingVersion
  })});
  setEditing(false);
  await refresh();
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
  events = connectEvents(snapshot => {state = snapshot; render();},
    () => refresh().catch(error => showError(error.message)));
}
boot();
