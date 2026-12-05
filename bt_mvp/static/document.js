let current = null;
export function renderDocument(state) {
  current = state;
  const root = document.getElementById("document");
  if (root.dataset.version === String(state.spec.version)) return;
  root.replaceChildren();
  for (const section of state.document.rendered) {
    const el = document.createElement("section");
    el.className = "spec-section";
    el.id = "section-" + section.section_id;
    el.dataset.section = section.section_id;
    el.innerHTML = section.html;
    root.append(el);
  }
  root.dataset.version = state.spec.version;
}
export function selectedAnchor(state) {
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || !selection.rangeCount) return null;
  const range = selection.getRangeAt(0);
  const parent = node => (node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement);
  const section = parent(range.startContainer)?.closest(".spec-section");
  if (!section) return null;
  if (section !== parent(range.endContainer)?.closest(".spec-section"))
    throw new Error("Select text within one section.");
  const prefix = range.cloneRange();
  prefix.selectNodeContents(section);
  prefix.setEnd(range.startContainer, range.startOffset);
  const text = range.cloneContents().textContent.replace(/\r\n/g, "\n");
  if (!text.trim()) return null;
  const start = Array.from(prefix.cloneContents().textContent.replace(/\r\n/g, "\n")).length;
  const data = state.document.sections.find(s => s.id === section.dataset.section);
  return {version: state.spec.version, section_id: data.id, section_digest: data.digest,
    quote: text, start, end: start + Array.from(text).length};
}
export function focusAnchor(anchor) {
  document.querySelectorAll(".anchor-highlight").forEach(el => el.classList.remove("anchor-highlight"));
  const section = document.getElementById("section-" + anchor.section_id);
  const data = current.document.sections.find(s => s.id === anchor.section_id);
  if (!section || data.digest !== anchor.section_digest) return;
  section.classList.add("anchor-highlight");
  section.scrollIntoView({behavior: "smooth", block: "center"});
  section.tabIndex = -1;
  section.focus({preventScroll: true});
  setTimeout(() => section.classList.remove("anchor-highlight"), 4000);
}
