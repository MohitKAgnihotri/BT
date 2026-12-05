import {request} from "./api.js";
import {button, node} from "./discussion.js";

export function renderDiff(entries) {
  const root = node("pre", undefined, "diff");
  for (const entry of entries)
    root.append(node("span", entry.text, `diff-${entry.op}`));
  return root;
}
export async function showHistory(state) {
  const pane = document.getElementById("history");
  const data = await request("/api/history");
  pane.replaceChildren(node("h2", "Page history"));
  const list = node("ul");
  for (const version of data.versions) {
    const name = state.participants.find(p => p.id === version.author)?.name || version.author;
    list.append(node("li", `v${version.version} · ${name} · ${version.created_at} · ${version.note}`));
  }
  pane.append(list);
  const from = node("select"), to = node("select");
  from.id = "compare-from"; to.id = "compare-to";
  from.setAttribute("aria-label", "Compare from version");
  to.setAttribute("aria-label", "Compare to version");
  for (const version of data.versions) {
    for (const select of [from, to]) {
      const option = node("option", `v${version.version}`);
      option.value = version.version;
      select.append(option);
    }
  }
  to.value = data.versions.at(-1).version;
  const output = node("div");
  pane.append(from, to, button("Compare versions", async () => {
    const comparison = await request(`/api/history/compare?from=${from.value}&to=${to.value}`);
    output.replaceChildren(renderDiff(comparison.diff));
  }), button("Close history", () => {pane.hidden = true;}), output);
  pane.hidden = false;
  from.focus();
}
