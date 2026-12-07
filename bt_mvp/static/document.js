import {requestBlob, showError} from "./api.js";

let current = null;
let imageGeneration = 0;
const blobUrls = new Set();
let active = null;
let overlayFrame = null;
let viewer = null;
let viewerOrigin = null;
export function activeThread() { return active?.threadId; }
function clearAnchor() {
  active = null;
  CSS.highlights?.delete("bt-source");
  document.querySelectorAll(".source-range-overlay").forEach(el => el.remove());
  document.querySelectorAll(".anchor-highlight, .thread.source-active")
    .forEach(el => el.classList.remove("anchor-highlight", "source-active"));
}
function redrawAnchor() {
  document.querySelectorAll(".source-range-overlay").forEach(el => el.remove());
  if (!active?.range || (CSS.highlights && typeof Highlight === "function")) return;
  for (const rect of active.range.getClientRects()) {
    if (!rect.width || !rect.height) continue;
    const overlay = document.createElement("div");
    overlay.className = "source-range-overlay";
    overlay.setAttribute("aria-hidden", "true");
    Object.assign(overlay.style, {left: rect.left + "px", top: rect.top + "px",
      width: rect.width + "px", height: rect.height + "px"});
    document.body.append(overlay);
  }
}
function scheduleAnchor() {
  if (overlayFrame !== null) cancelAnimationFrame(overlayFrame);
  overlayFrame = requestAnimationFrame(() => { overlayFrame = null; redrawAnchor(); });
}
window.addEventListener("resize", scheduleAnchor);
document.addEventListener("scroll", scheduleAnchor, true);
document.addEventListener("toggle", scheduleAnchor, true);
document.addEventListener("load", scheduleAnchor, true);
document.addEventListener("keydown", event => { if (event.key === "Escape") clearAnchor(); });
function openImage(image) {
  if (!image.src.startsWith("blob:") || !image.naturalWidth) return;
  if (!viewer) {
    viewer = document.createElement("dialog");
    viewer.id = "image-view";
    viewer.setAttribute("aria-label", "Larger image view");
    const close = document.createElement("button");
    close.textContent = "Close image";
    close.onclick = () => viewer.close();
    const notice = document.createElement("p");
    notice.textContent = "Visible to people; image contents not reviewed by AI.";
    const full = document.createElement("img");
    viewer.append(close, notice, full);
    viewer.addEventListener("close", () => {
      full.removeAttribute("src");
      if (viewerOrigin?.isConnected) viewerOrigin.focus({preventScroll: true});
    });
    document.body.append(viewer);
  }
  viewerOrigin = image;
  const full = viewer.querySelector("img");
  full.src = image.src;
  full.alt = image.alt;
  viewer.showModal();
}
function releaseImages() {
  clearAnchor();
  if (viewer?.open) viewer.close();
  imageGeneration++;
  for (const url of blobUrls) URL.revokeObjectURL(url);
  blobUrls.clear();
}
window.addEventListener("pagehide", releaseImages);
async function loadImages(root) {
  const generation = imageGeneration;
  const pending = new Map();
  for (const image of root.querySelectorAll("img[data-asset-id]")) {
    const id = image.dataset.assetId;
    if (!pending.has(id)) pending.set(id, requestBlob("/api/assets/" + encodeURIComponent(id)));
    try {
      const blob = await pending.get(id);
      if (generation !== imageGeneration || !image.isConnected) continue;
      const url = URL.createObjectURL(blob);
      blobUrls.add(url);
      image.onerror = () => {
        image.closest(".rich-image").dataset.imageError = "true";
        image.alt += " (Image could not be displayed)";
        URL.revokeObjectURL(url);
        blobUrls.delete(url);
      };
      image.src = url;
      image.tabIndex = 0;
      image.setAttribute("role", "button");
      image.setAttribute("aria-label", "View larger image: " + image.alt);
      image.onclick = () => openImage(image);
      image.onkeydown = event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          openImage(image);
        }
      };
    } catch {
      if (generation === imageGeneration && image.isConnected) {
        image.closest(".rich-image").dataset.imageError = "true";
        image.alt += " (Image unavailable)";
      }
    }
  }
}
export function renderDocument(state) {
  current = state;
  const root = document.getElementById("document");
  const identity = state.id + ":" + state.spec.version + ":" + state.spec.digest;
  if (root.dataset.identity === identity) return;
  releaseImages();
  root.replaceChildren();
  for (const section of state.document.rendered) {
    const el = document.createElement("section");
    el.className = "spec-section";
    if (section.format === "rich-v2") el.classList.add("rich-v2");
    el.id = "section-" + section.section_id;
    el.dataset.section = section.section_id;
    el.innerHTML = section.html;
    root.append(el);
  }
  root.dataset.version = state.spec.version;
  root.dataset.identity = identity;
  loadImages(root);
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
function codepointRange(section, start, end) {
  const walker = document.createTreeWalker(section, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  let offset = 0;
  let foundStart = false;
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const points = Array.from(node.data);
    const limit = offset + points.length;
    if (!foundStart && start >= offset && start < limit) {
      range.setStart(node, points.slice(0, start - offset).join("").length);
      foundStart = true;
    }
    if (foundStart && end <= limit) {
      range.setEnd(node, points.slice(0, end - offset).join("").length);
      return range;
    }
    offset = limit;
  }
  return null;
}
export function focusAnchor(anchor, threadId = null) {
  clearAnchor();
  const section = document.getElementById("section-" + anchor.section_id);
  const data = current?.document.sections.find(s => s.id === anchor.section_id);
  if (!section || !data || !Number.isInteger(anchor.version) ||
      anchor.version < 1 || anchor.version > current.spec.version ||
      (current.document.kind === "rich" && anchor.version !== current.spec.version) ||
      data.digest !== anchor.section_digest || section.textContent !== data.text) {
    showError("Outdated or invalid source anchor; no replacement was selected.");
    return false;
  }
  let range = null;
  if (anchor.start !== null && anchor.start !== undefined) {
    if (Number.isInteger(anchor.start) && Number.isInteger(anchor.end) &&
        anchor.start >= 0 && anchor.end > anchor.start && anchor.end <= Array.from(data.text).length)
      range = codepointRange(section, anchor.start, anchor.end);
    if (!range || range.toString() !== anchor.quote) {
      showError("Outdated or invalid source quote; no replacement was selected.");
      return false;
    }
  }
  active = {range, threadId, anchor};
  for (const details of section.querySelectorAll("details"))
    if (!range || range.intersectsNode(details)) details.open = true;
  if (range && CSS.highlights && typeof Highlight === "function")
    CSS.highlights.set("bt-source", new Highlight(range));
  else if (!range) section.classList.add("anchor-highlight");
  const target = range?.startContainer.parentElement || section;
  target.scrollIntoView({behavior: "instant", block: "center", inline: "center"});
  section.tabIndex = -1;
  section.focus({preventScroll: true});
  for (const card of document.querySelectorAll(".thread"))
    card.classList.toggle("source-active", card.dataset.thread === threadId);
  redrawAnchor();
  return true;
}
