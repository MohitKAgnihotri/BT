import {request, showError, connectEvents} from "./api.js";
import {renderDocument, selectedAnchor} from "./document.js";
import {renderDiscussion, configureDiscussion, updateTurn, resetTurns, node, button, agentControls} from "./discussion.js";
import {showHistory, renderDiff} from "./history.js";

let state = null;
let editingVersion = null;
let events = null;
let anchor = null;
let pendingAnchor = null;
let pendingRange = null;
let anchorRange = null;
let agentSignature = null;
const commentDraft = {body: "", recipients: [], kind: "comment"};
let refreshSequence = 0;
let refreshTimer = null;
let refreshPromise = null;
let refreshPending = false;
let decisionVersion = null;
let preparation = null;
let preparing = false;
let savingSpec = false;
const filters = {active: "Open"};
const el = id => document.getElementById(id);
const safely = fn => async event => {
  if (event) event.preventDefault();
  const submitter = event?.submitter;
  if (submitter) submitter.disabled = true;
  try { showError(""); await fn(event); } catch (error) { showError(error.message); }
  finally { if (submitter) submitter.disabled = false; }
};
function refresh() {
  clearTimeout(refreshTimer);
  refreshTimer = null;
  refreshPending = true;
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        let failure = null;
        do {
          refreshPending = false;
          try {
            const sequence = ++refreshSequence;
            const snapshot = await request("/api/state");
            if (sequence === refreshSequence) {
              state = snapshot;
              render();
            }
          } catch (error) {
            failure ||= error;
            showError(error.message);
          }
        } while (refreshPending);
        if (failure) throw failure;
      } finally { refreshPromise = null; }
    })();
  }
  return refreshPromise;
}
function scheduleRefresh() {
  refreshPending = true;
  if (refreshPromise || refreshTimer !== null) return;
  refreshTimer = setTimeout(() => {
    refreshTimer = null;
    refresh().catch(error => showError(error.message));
  }, 50);
}
function render() {
  el("save-spec").disabled = savingSpec;
  el("decision-toggle").disabled = savingSpec;
  el("edit-toggle").disabled = savingSpec;
  el("title").textContent = state.title;
  el("spec-version").textContent = `v${state.spec.version}` + (state.decision ?
    ` · ${state.decision.outcome}${state.decision_current ? "" : " (older version)"}` : "");
  renderDocument(state);
  renderDiscussion(state, filters);
  el("peer-collaboration").checked = Boolean(state.peer_collaboration);
  el("collaboration-status").textContent = state.peer_collaboration ?
    "On: future reviews and debate may invite peers and use extra Copilot turns. Directed replies stay selected-only." :
    "Off: no automatic peer invitations. Enabling starts no turns; scheduled turns finish when disabled.";
  const signature = JSON.stringify(state.participants.filter(p => p.kind === "agent")
    .map(p => [p.id, p.name]));
  if (signature !== agentSignature) {
    agentSignature = signature;
    el("comment-controls").replaceChildren(
      agentControls(state, el("comment-body"), commentDraft));
  }
  const allowed = state.publishing_available && state.decision_current &&
    state.decision.outcome === "accept" && state.publish_receipt?.status !== "unknown";
  el("publish-toggle").disabled = !allowed || preparing;
  el("publish-availability").textContent = !state.publishing_available ?
    "Local/demo or legacy import: export the report; publication requires a fresh Confluence import." :
    !allowed ? "Publishing requires a current-version Accept decision and no unknown publication." :
    "Publish prepares a preview; only your explicit confirmation writes to Confluence.";
  if (state.publish_receipt) {
    const r = state.publish_receipt;
    el("publish-status").textContent = `Publication ${r.status} · ${r.url} · version ${r.version || "unknown"} · ${r.participant_name}`;
  }
  if (preparation && preparation.basis !== publishBasis()) {
    preparation = null;
    el("publish").replaceChildren(node("p", "Spec or decision changed. Prepare a new publication preview."));
  }
}
function publishBasis() { return JSON.stringify([state.spec.digest, state.decision]); }
configureDiscussion(refresh);
function setEditing(value) {
  el("edit-pane").hidden = !value;
  el("document").hidden = value;
  el("edit-toggle").hidden = value;
  if (value) {
    closeComment();
    editingVersion = state.spec.version;
    el("spec-editor").value = state.spec.markdown;
    el("spec-editor").focus();
  }
}
el("edit-toggle").onclick = () => setEditing(true);
el("cancel-edit").onclick = () => setEditing(false);
el("save-spec").onclick = safely(async () => {
  savingSpec = true;
  render();
  try {
    await request("/api/spec", {method: "PUT", body: JSON.stringify({
      markdown: el("spec-editor").value, note: el("version-note").value,
      expected_version: editingVersion, participant_id: sessionStorage.getItem("bt-participant") || "human"
    })});
    setEditing(false);
    await refresh();
  } finally { savingSpec = false; render(); }
});
function placeFloating(target, range) {
  if (!range?.startContainer.isConnected || target.hidden) return;
  const rect = range.getBoundingClientRect();
  const box = target.getBoundingClientRect();
  const left = Math.max(12, Math.min(rect.left, innerWidth - box.width - 12));
  const below = rect.bottom + 8;
  const top = below + box.height <= innerHeight - 12 ? below : rect.top - box.height - 8;
  target.style.left = `${left}px`;
  target.style.top = `${Math.max(12, Math.min(top, innerHeight - box.height - 12))}px`;
}
function positionComments() {
  placeFloating(el("selection-comment"), pendingRange);
  placeFloating(el("comment-popover"), anchorRange);
}
function closeComment() {
  const wasOpen = !el("comment-popover").hidden;
  el("comment-popover").hidden = true;
  el("selection-comment").hidden = true;
  el("selection-comment").setAttribute("aria-expanded", "false");
  if (wasOpen && anchorRange?.startContainer.isConnected) {
    const section = anchorRange.startContainer.parentElement?.closest(".spec-section");
    if (section) {
      section.tabIndex = -1;
      section.focus({preventScroll: true});
    }
  }
}
function selectionChanged(event) {
  if (!state || !el("edit-pane").hidden) return;
  if (el("comment-popover").contains(event.target) || event.target === el("selection-comment")) return;
  try {
    const selected = selectedAnchor(state);
    if (selected) {
      pendingAnchor = selected;
      pendingRange = getSelection().getRangeAt(0).cloneRange();
      el("selection-comment").hidden = false;
      placeFloating(el("selection-comment"), pendingRange);
    } else el("selection-comment").hidden = true;
  } catch (error) { showError(error.message); }
}
document.addEventListener("mouseup", selectionChanged);
document.addEventListener("keyup", selectionChanged);
window.addEventListener("scroll", positionComments, {passive: true, capture: true});
window.addEventListener("resize", positionComments);
new ResizeObserver(positionComments).observe(el("comment-popover"));
el("selection-comment").onmousedown = event => event.preventDefault();
el("selection-comment").onclick = () => {
  if (!pendingAnchor) return;
  anchor = pendingAnchor;
  anchorRange = pendingRange;
  el("selected-quote").textContent = anchor.quote;
  el("comment-popover").hidden = false;
  el("selection-comment").setAttribute("aria-expanded", "true");
  el("selection-comment").hidden = true;
  placeFloating(el("comment-popover"), anchorRange);
  el("comment-body").focus({preventScroll: true});
};
el("close-comment").onclick = closeComment;
el("comment-popover").addEventListener("keydown", event => {
  if (event.key === "Escape" && !event.defaultPrevented) closeComment();
});
el("comment-popover").addEventListener("toggle", positionComments, true);
el("composer").onsubmit = safely(async () => {
  const submitted = {
    body: el("comment-body").value, anchor,
    recipients: [...commentDraft.recipients], kind: commentDraft.kind
  };
  await request("/api/messages", {method: "POST", body: JSON.stringify({...submitted,
    participant_id: sessionStorage.getItem("bt-participant") || "human"})});
  if (JSON.stringify(submitted) === JSON.stringify({body: el("comment-body").value,
    anchor, recipients: commentDraft.recipients, kind: commentDraft.kind})) {
    el("comment-body").value = "";
    commentDraft.recipients = [];
    commentDraft.kind = "comment";
    el("comment-body").dispatchEvent(new Event("input"));
    anchor = null;
    pendingAnchor = null;
    closeComment();
  }
  filters.active = "Open";
  await refresh();
});
el("debate").onclick = safely(() => request("/api/debate", {method: "POST"}));
el("peer-collaboration").onchange = safely(async () => {
  const enabled = el("peer-collaboration").checked;
  el("peer-collaboration").disabled = true;
  try {
    await request("/api/collaboration", {method: "POST", body: JSON.stringify({
      enabled, participant_id: sessionStorage.getItem("bt-participant") || "human"})});
    await refresh();
  } finally {
    el("peer-collaboration").disabled = false;
    render();
  }
});
el("synthesize").onclick = safely(() => request("/api/synthesize", {method: "POST"}));
el("history-toggle").onclick = safely(() => showHistory(state));
el("publish-toggle").onclick = safely(async () => {
  const basis = publishBasis();
  preparing = true;
  render();
  try {
    const preview = await request("/api/publish/prepare", {method: "POST"});
    if (basis !== publishBasis()) throw new Error("Spec or decision changed; prepare again.");
    const pane = el("publish");
    pane.replaceChildren(node("h2", "Publish to Confluence"),
      node("p", `Target: ${preview.target} · base version ${preview.base_version}`));
    if (preview.noop) {
      pane.append(node("p", "No unpublished changes."));
    } else {
      preparation = {...preview, basis};
      pane.append(node("p", preview.instructions), renderDiff(preview.diff),
        button("Confirm publication", async () => {
          const current = preparation;
          if (!current) throw new Error("Prepare a new publication preview.");
          preparation = null;
          pane.replaceChildren(node("p", "Publishing; do not retry an uncertain write."));
          const receipt = await request("/api/publish/confirm", {method: "POST",
            body: JSON.stringify({preparation_id: current.preparation_id,
              participant_id: sessionStorage.getItem("bt-participant") || "human"})});
          pane.replaceChildren(node("p", `Publication ${receipt.status}.`));
          await refresh();
        }));
    }
    pane.append(button("Close publication", () => {preparation = null; pane.hidden = true;}));
    pane.hidden = false;
    (pane.querySelector("button") || pane).focus();
  } finally { preparing = false; render(); }
});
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
        scheduleRefresh();
    });
}
boot();
