import {request, showError} from "./api.js";
import {focusAnchor, activeThread} from "./document.js";
import {renderDiff} from "./history.js";

const turns = new Map();
const drafts = new Map();
const posting = new Set();
const collapsed = new Set();
let refresh = () => {};
export function configureDiscussion(callback) { refresh = callback; }
const actor = () => sessionStorage.getItem("bt-participant") || "human";
export function node(tag, text, className = "") {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  el.className = className;
  return el;
}
export function button(text, action, focusKey) {
  const el = node("button", text);
  el.type = "button";
  if (focusKey) el.dataset.focusKey = focusKey;
  el.onclick = async () => {
    el.disabled = true;
    try { await action(); await refresh(); } catch (error) { showError(error.message); }
    finally { el.disabled = false; }
  };
  return el;
}
export function agentControls(state, input, draft, changed = () => {}) {
  const agents = state.participants.filter(p => p.kind === "agent");
  draft.recipients ||= [];
  draft.kind ||= "comment";
  const root = node("div", undefined, "recipient-controls");
  const kindLabel = node("label", "Message type ");
  const kind = node("select", undefined, "message-kind");
  kind.dataset.draftField = `${input.name || input.id}-kind`;
  for (const [value, label] of [["comment", "Comment"], ["question", "Question"]]) {
    const option = node("option", label);
    option.value = value;
    kind.append(option);
  }
  kind.onchange = () => { draft.kind = kind.value; changed(); };
  kindLabel.append(kind);
  const picker = node("details", undefined, "agent-picker");
  picker.open = Boolean(draft.pickerOpen);
  const summary = node("summary");
  summary.dataset.draftField = `${input.name || input.id}-agents`;
  const choices = node("fieldset");
  choices.append(node("legend", "Notify agents"));
  const checks = new Map();
  for (const agent of agents) {
    const label = node("label");
    const check = node("input");
    check.type = "checkbox";
    check.value = agent.id;
    check.dataset.draftField = `${input.name || input.id}-${agent.id}`;
    check.onchange = () => {
      draft.recipients = !draft.recipientsExplicit && check.checked ? [agent.id] :
        agents.filter(p => checks.get(p.id).checked).map(p => p.id);
      draft.recipientsExplicit = true;
      save();
    };
    checks.set(agent.id, check);
    label.append(check, node("span", `${agent.name} (@${agent.id})`));
    choices.append(label);
  }
  picker.append(summary, choices);
  picker.ontoggle = () => { draft.pickerOpen = picker.open; changed(); };
  const hint = node("p", undefined, "status");
  const menu = node("div", undefined, "mention-menu");
  menu.id = `${input.name || input.id}-mentions`;
  menu.setAttribute("role", "listbox");
  menu.setAttribute("aria-label", "Mention an agent");
  input.setAttribute("aria-controls", menu.id);
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");
  menu.hidden = true;
  root.append(menu, kindLabel, picker, hint);
  const mentioned = () => new Set(
    [...input.value.matchAll(/@([a-z][a-z0-9-]*)/g)].map(m => m[1])
      .filter(id => agents.some(p => p.id === id)));
  let previousMentions = mentioned();
  let matches = [];
  let active = -1;
  function save() {
    draft.body = input.value;
    for (const [id, check] of checks) check.checked = draft.recipients.includes(id);
    kind.value = draft.kind;
    summary.textContent = `Notify agents (${draft.recipients.length})`;
    hint.textContent = !draft.recipientsExplicit && draft.recipients.length ?
      `Replying to ${agents.find(p => p.id === draft.recipients[0]).name} by default. Select another agent to redirect.` :
      draft.recipients.length ? "Only selected agents will reply." :
      "No agents selected; no automatic replies.";
    changed();
  }
  function choose(agent) {
    const end = input.selectionStart;
    const prefix = input.value.slice(0, end);
    const match = prefix.match(/@([a-zA-Z0-9-]*)$/);
    if (!match) return;
    const start = end - match[0].length;
    const text = `@${agent.id} `;
    input.value = input.value.slice(0, start) + text + input.value.slice(end);
    input.focus({preventScroll: true});
    input.setSelectionRange(start + text.length, start + text.length);
    input.dispatchEvent(new Event("input"));
  }
  function showMentions() {
    const match = input.value.slice(0, input.selectionStart).match(/(?:^|\s)@([a-zA-Z0-9-]*)$/);
    const query = match?.[1].toLowerCase();
    matches = match ? agents.filter(p => p.id.includes(query) ||
      p.name.toLowerCase().includes(query)) : [];
    active = -1;
    menu.replaceChildren();
    menu.hidden = !matches.length;
    input.setAttribute("aria-expanded", String(!menu.hidden));
    input.removeAttribute("aria-activedescendant");
    for (const agent of matches) {
      const option = node("button", `${agent.name} (@${agent.id})`);
      option.id = `${menu.id}-${agent.id}`;
      option.type = "button";
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.onmousedown = event => event.preventDefault();
      option.onclick = () => choose(agent);
      menu.append(option);
    }
  }
  input.addEventListener("input", () => {
    const mentions = mentioned();
    const added = [...mentions].filter(id => !previousMentions.has(id));
    if (added.length) {
      if (!draft.recipientsExplicit) draft.recipients = [];
      draft.recipientsExplicit = true;
      for (const id of added)
        if (!draft.recipients.includes(id)) draft.recipients.push(id);
    }
    previousMentions = mentions;
    save();
    showMentions();
  });
  input.addEventListener("keydown", event => {
    if (menu.hidden || event.isComposing) return;
    if (["ArrowDown", "ArrowUp"].includes(event.key)) {
      event.preventDefault();
      active = (active + (event.key === "ArrowDown" ? 1 : matches.length - 1) + matches.length) % matches.length;
      [...menu.children].forEach((option, i) => option.setAttribute("aria-selected", String(i === active)));
      input.setAttribute("aria-activedescendant", menu.children[active].id);
    } else if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      choose(matches[Math.max(0, active)]);
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      menu.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    }
  });
  input.addEventListener("click", showMentions);
  save();
  return root;
}
async function post(path, body) {
  return request(path, {method: "POST", body: JSON.stringify({...body, participant_id: actor()})});
}
function authorColor(id) {
  let hue = 0;
  for (const char of id) hue = (hue * 31 + char.charCodeAt(0)) % 360;
  return `hsl(${hue}, 55%, 42%)`;
}
function messageBody(message, participants) {
  const body = node("div", undefined, "message-body");
  if (typeof message.html === "string") body.innerHTML = message.html;
  else body.textContent = message.body;
  const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  const textNodes = [];
  while (walker.nextNode()) {
    if (!walker.currentNode.parentElement.closest("code, pre, a"))
      textNodes.push(walker.currentNode);
  }
  for (const text of textNodes) {
    const fragment = document.createDocumentFragment();
    let start = 0;
    for (const match of text.data.matchAll(/@([a-z][a-z0-9-]*)/g)) {
      if (!participants.some(p => p.id === match[1])) continue;
      fragment.append(text.data.slice(start, match.index), node("span", match[0], "mention"));
      start = match.index + match[0].length;
    }
    fragment.append(text.data.slice(start));
    text.replaceWith(fragment);
  }
  return body;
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
export function resetTurns(activeTurns = []) {
  turns.clear();
  for (const turn of activeTurns) turns.set(turn.turn, turn);
  renderTyping();
}
export function updateTurn(event) {
  if (event.type === "agent_turn_started") turns.set(event.turn, event);
  if (["agent_turn_completed", "agent_turn_failed", "agent_turn_cancelled"].includes(event.type))
    turns.delete(event.turn);
  renderTyping();
}
export function renderDiscussion(state, filters) {
  resetTurns(state.active_turns);
  const people = document.getElementById("participants");
  people.replaceChildren();
  for (const p of state.participants) {
    const chip = node("span", `${p.name}${p.status !== "idle" ? " · " + p.status : ""}`,
      `chip ${p.kind} ${p.status}`);
    chip.style.borderColor = authorColor(p.id);
    people.append(chip);
  }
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
  const field = active.dataset.draftField ? "draftField" : "focusKey";
  const focused = container.contains(active) && active.dataset[field] ?
    {field, name: active.dataset[field], thread: active.closest(".thread").dataset.thread,
      start: active.selectionStart, end: active.selectionEnd,
      direction: active.selectionDirection, scroll: active.scrollTop} : null;
  container.replaceChildren();
  if (!state.threads.some(predicates[filters.active]))
    container.append(node("p", state.threads.length ? "No threads in this view." :
      "No comments yet. Select text to start a discussion.", "empty"));
  for (const thread of state.threads.filter(predicates[filters.active])) {
    const card = node("section", undefined, "thread" + (thread.outdated ? " outdated" : ""));
    card.dataset.thread = thread.id;
    card.classList.toggle("source-active", activeThread() === thread.id);
    const section = state.document.sections.find(s => s.id === thread.anchor?.section_id);
    const label = thread.anchor?.quote || section?.heading || thread.section || "General";
    const messages = state.messages.filter(m => m.thread_id === thread.id);
    const resolved = thread.status === "resolved";
    const changeStatus = () => post(`/api/threads/${thread.id}/status`,
      {status: resolved ? "open" : "resolved"});
    const heading = node("div", undefined, "thread-head");
    const anchorButton = button(label, () => {
      if (thread.outdated) showError(`Outdated anchor from spec v${thread.anchor?.version || "unknown"}: ${label}`);
      else if (thread.anchor) focusAnchor(thread.anchor, thread.id);
    }, `${thread.id}-anchor`);
    anchorButton.classList.add("anchor-button");
    const content = node("div", undefined, "thread-content");
    content.id = `thread-content-${thread.id}`;
    content.hidden = collapsed.has(thread.id);
    const toggle = node("button");
    toggle.type = "button";
    toggle.className = "thread-toggle";
    toggle.dataset.draftField = `${thread.id}-toggle`;
    toggle.setAttribute("aria-controls", content.id);
    const updateToggle = () => {
      toggle.textContent = content.hidden ? "+" : "-";
      toggle.setAttribute("aria-label", content.hidden ? "Expand thread" : "Collapse thread");
      toggle.setAttribute("aria-expanded", String(!content.hidden));
    };
    toggle.onclick = () => {
      content.hidden = !content.hidden;
      if (content.hidden) collapsed.add(thread.id);
      else collapsed.delete(thread.id);
      updateToggle();
    };
    updateToggle();
    heading.append(toggle, anchorButton);
    card.append(heading, node("span", section?.heading || thread.section || "General", "section-badge"),
      node("span", `${thread.status}${thread.outdated ? " · outdated" : ""}`, "status"),
      button(resolved ? "Reopen" : "Resolve", changeStatus, `${thread.id}-status`), content);
    for (const m of messages) {
      const person = state.participants.find(p => p.id === m.author);
      const message = node("div", undefined,
        `message kind-${m.kind}${person?.kind === "human" ? " author-human" : ""}`);
      message.dataset.message = m.id;
      message.style.borderLeftColor = authorColor(m.author);
      const author = person?.name || m.author;
      const initials = (author.match(/[a-z0-9]+/gi) || ["?"]).slice(0, 2)
        .map(word => word[0]).join("").toUpperCase();
      const avatar = node("span", initials, "avatar");
      avatar.setAttribute("aria-hidden", "true");
      avatar.style.backgroundColor = authorColor(m.author);
      const meta = node("div", undefined, "meta");
      meta.append(avatar, node("strong", author), node("span", m.kind, "badge"),
        node("span", `v${m.spec_version}`));
      message.append(meta, messageBody(m, state.participants));
      if (state.participants.find(p => p.id === m.author)?.kind === "human" && m.mentions.length)
        message.append(node("div", "To: " + m.mentions.map(id =>
          state.participants.find(p => p.id === id)?.name || id).join(", "), "meta"));
      const reactions = node("div", undefined, "toolbar");
      for (const [reaction, label] of [["agree", "👍 Agree"], ["disagree", "👎 Disagree"]]) {
        const count = Object.values(m.reactions || {}).filter(r => r === reaction).length;
        const b = button(`${label} (${count})`, () => post(
          `/api/messages/${m.id}/reaction`, {reaction}), `${m.id}-${reaction}`);
        b.setAttribute("aria-pressed", String(m.reactions?.[actor()] === reaction));
        reactions.append(b);
      }
      message.append(reactions);
      if (m.suggestion) {
        message.append(renderDiff(m.suggestion.diff));
        if (m.edit_status === "pending") {
          for (const [action, label] of [["apply", "Accept suggestion"], ["reject", "Reject suggestion"]])
            if (action !== "apply" || state.capabilities?.apply_suggestions !== false)
            message.append(button(label, () => post(`/api/messages/${m.id}/edit/${action}`,
              {expected_version: state.spec.version}), `${m.id}-${action}`));
        } else message.append(node("p", `Suggestion ${m.edit_status}`, "status"));
      } else if (state.document?.kind === "rich" && m.kind === "proposal") {
        message.append(node("p", "Textual suggestion only; rich source is read-only.", "status"));
        if (m.edit_status === "pending")
          message.append(button("Reject suggestion", () => post(`/api/messages/${m.id}/edit/reject`,
            {expected_version: state.spec.version}), `${m.id}-reject`));
        else message.append(node("p", `Suggestion ${m.edit_status}`, "status"));
      } else if (m.edit) message.append(node("p", "Legacy whole-spec proposal: request a section suggestion.", "status"));
      if (m.kind === "question" && !m.answered && m.addressed_to.includes("human"))
        message.append(button("Mark answered", () => post(`/api/messages/${m.id}/answer`, {}),
          `${m.id}-answer`));
      content.append(message);
    }
    const form = node("form");
    const input = node("textarea");
    input.name = thread.id;
    input.dataset.draftField = thread.id;
    input.maxLength = 4000;
    const draft = drafts.get(thread.id) || {body: "", recipients: [], kind: "comment"};
    if (!draft.recipientsExplicit) {
      const lastAgent = messages.filter(m =>
        state.participants.some(p => p.id === m.author && p.kind === "agent")).at(-1);
      draft.recipients = lastAgent ? [lastAgent.author] : [];
    }
    input.value = draft.body;
    const controls = agentControls(state, input, draft, () => drafts.set(thread.id, draft));
    input.setAttribute("aria-label", `Reply to ${label}`);
    const submit = node("button", "Reply");
    submit.dataset.focusKey = `${thread.id}-reply`;
    submit.disabled = posting.has(thread.id);
    const actions = node("div", undefined, "toolbar");
    actions.append(submit, button(resolved ? "Reopen thread" : "Resolve thread", changeStatus,
      `${thread.id}-footer-status`));
    form.append(input, controls, actions);
    form.onsubmit = async event => {
      event.preventDefault();
      if (posting.has(thread.id)) return;
      posting.add(thread.id);
      submit.disabled = true;
      const submitted = {body: input.value, recipients: [...draft.recipients], kind: draft.kind};
      try {
        await post("/api/messages", {...submitted, thread_id: thread.id});
        if (JSON.stringify(submitted) === JSON.stringify(
          {body: draft.body, recipients: draft.recipients, kind: draft.kind})) {
          draft.body = "";
          draft.recipients = [];
          draft.kind = "comment";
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
    content.append(form);
    container.append(card);
  }
  if (focused) {
    const attribute = focused.field === "draftField" ? "data-draft-field" : "data-focus-key";
    const input = container.querySelector(`[${attribute}="${CSS.escape(focused.name)}"]`) ||
      container.querySelector(`[data-thread="${CSS.escape(focused.thread)}"] .thread-toggle`);
    if (input) {
      input.focus({preventScroll: true});
      if (input.tagName === "TEXTAREA") {
        input.setSelectionRange(focused.start, focused.end, focused.direction);
        input.dispatchEvent(new Event("click"));
      }
      input.scrollTop = focused.scroll;
    }
  }
  renderTyping();
}
