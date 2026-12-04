import {request, showError} from "./api.js";
import {focusAnchor} from "./document.js";
import {renderDiff} from "./history.js";

const turns = new Map();
const drafts = new Map();
const posting = new Set();
let refresh = () => {};
export function configureDiscussion(callback) { refresh = callback; }
const actor = () => sessionStorage.getItem("bt-participant") || "human";
export function node(tag, text, className = "") {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  el.className = className;
  return el;
}
export function button(text, action) {
  const el = node("button", text);
  el.type = "button";
  el.onclick = async () => {
    el.disabled = true;
    try { await action(); await refresh(); } catch (error) { showError(error.message); }
    finally { el.disabled = false; }
  };
  return el;
}
async function post(path, body) {
  return request(path, {method: "POST", body: JSON.stringify({...body, participant_id: actor()})});
}
function renderTyping() {
  document.querySelectorAll(".typing").forEach(el => el.remove());
  for (const turn of turns.values()) {
    const target = turn.thread_id ?
      document.querySelector(`.thread[data-thread="${turn.thread_id}"]`) :
      document.getElementById("review-activity");
    if (target) target.append(node("div", `${turn.participant} is typing...`, "typing"));
  }
}
export function resetTurns() { turns.clear(); renderTyping(); }
export function updateTurn(event) {
  if (event.type === "agent_turn_started") turns.set(event.turn, event);
  if (["agent_turn_completed", "agent_turn_failed", "agent_turn_cancelled"].includes(event.type))
    turns.delete(event.turn);
  renderTyping();
}
export function renderDiscussion(state, filters) {
  const people = document.getElementById("participants");
  people.replaceChildren();
  for (const p of state.participants)
    people.append(node("span", `${p.name}${p.status !== "idle" ? " · " + p.status : ""}`, "status"));
  const nav = document.getElementById("filters");
  nav.replaceChildren();
  const predicates = {
    Open: t => t.status === "open" && !t.outdated,
    Resolved: t => t.status === "resolved",
    Outdated: t => t.outdated,
    "Needs you": t => t.needs_you
  };
  for (const [label, matches] of Object.entries(predicates)) {
    const count = state.threads.filter(matches).length;
    const b = button(`${label} (${count})`, () => { filters.active = label; });
    if (filters.active === label) b.classList.add("active");
    nav.append(b);
  }
  const container = document.getElementById("threads");
  const active = document.activeElement;
  const focused = container.contains(active) && active.tagName === "TEXTAREA" ?
    {name: active.name, start: active.selectionStart, end: active.selectionEnd,
      direction: active.selectionDirection, scroll: active.scrollTop} : null;
  container.replaceChildren();
  for (const thread of state.threads.filter(predicates[filters.active])) {
    const card = node("section", undefined, "thread" + (thread.outdated ? " outdated" : ""));
    card.dataset.thread = thread.id;
    const section = state.document.sections.find(s => s.id === thread.anchor?.section_id);
    const label = thread.anchor?.quote || section?.heading || thread.section || "General";
    card.append(button(label, () => {
      if (thread.outdated) showError(`Outdated anchor from spec v${thread.anchor?.version || "unknown"}: ${label}`);
      else if (thread.anchor) focusAnchor(thread.anchor);
    }));
    card.firstChild.classList.add("anchor-button");
    card.append(node("div", `${thread.status}${thread.outdated ? " · outdated" : ""}`, "status"));
    card.append(button(thread.status === "resolved" ? "Reopen" : "Resolve", () =>
      post(`/api/threads/${thread.id}/status`,
        {status: thread.status === "resolved" ? "open" : "resolved"})));
    for (const m of state.messages.filter(m => m.thread_id === thread.id)) {
      const message = node("div", undefined, "message");
      message.dataset.message = m.id;
      const author = state.participants.find(p => p.id === m.author)?.name || m.author;
      message.append(node("div", `${author} · ${m.kind} · v${m.spec_version}`, "meta"),
        node("p", m.body));
      const reactions = node("div", undefined, "toolbar");
      for (const [reaction, label] of [["agree", "👍 Agree"], ["disagree", "👎 Disagree"]]) {
        const count = Object.values(m.reactions || {}).filter(r => r === reaction).length;
        const b = button(`${label} (${count})`, () => post(
          `/api/messages/${m.id}/reaction`, {reaction}));
        b.setAttribute("aria-pressed", String(m.reactions?.[actor()] === reaction));
        reactions.append(b);
      }
      message.append(reactions);
      if (m.suggestion) {
        message.append(renderDiff(m.suggestion.diff));
        if (m.edit_status === "pending") {
          for (const [action, label] of [["apply", "Accept suggestion"], ["reject", "Reject suggestion"]])
            message.append(button(label, () => post(`/api/messages/${m.id}/edit/${action}`,
              {expected_version: state.spec.version})));
        } else message.append(node("p", `Suggestion ${m.edit_status}`, "status"));
      } else if (m.edit) message.append(node("p", "Legacy whole-spec proposal: request a section suggestion.", "status"));
      if (m.kind === "question" && !m.answered && m.addressed_to.includes("human"))
        message.append(button("Mark answered", () => post(`/api/messages/${m.id}/answer`, {})));
      card.append(message);
    }
    const form = node("form");
    const input = node("textarea");
    input.name = thread.id;
    input.maxLength = 4000;
    input.value = drafts.get(thread.id) || "";
    input.oninput = () => drafts.set(thread.id, input.value);
    input.setAttribute("aria-label", `Reply to ${label}`);
    const submit = node("button", "Reply");
    submit.disabled = posting.has(thread.id);
    form.append(input, submit);
    form.onsubmit = async event => {
      event.preventDefault();
      if (posting.has(thread.id)) return;
      posting.add(thread.id);
      submit.disabled = true;
      const submitted = input.value;
      try {
        await post("/api/messages", {body: submitted, thread_id: thread.id});
        if (drafts.get(thread.id) === submitted) {
          drafts.delete(thread.id);
          const current = container.querySelector(`textarea[name="${thread.id}"]`);
          if (current) current.value = "";
        }
      } catch (error) { showError(error.message); }
      finally {
        posting.delete(thread.id);
        await refresh().catch(error => showError(error.message));
      }
    };
    card.append(form);
    container.append(card);
  }
  if (focused) {
    const input = container.querySelector(`textarea[name="${focused.name}"]`);
    if (input) {
      input.focus({preventScroll: true});
      input.setSelectionRange(focused.start, focused.end, focused.direction);
      input.scrollTop = focused.scroll;
    }
  }
  renderTyping();
}
