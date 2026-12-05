export function showError(message) {
  const el = document.getElementById("error");
  el.textContent = message || "";
  el.hidden = !message;
}
export async function request(path, options = {}) {
  const response = await fetch(path, {...options, headers: {
    "Content-Type": "application/json",
    "X-BT-Workspace": sessionStorage.getItem("bt-token") || "1"
  }});
  if (response.status === 403) document.getElementById("token-form").hidden = false;
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `Request failed (${response.status})`);
  return result;
}
export function connectEvents(onSnapshot, onEvent) {
  const source = new EventSource("/api/events?token=" +
    encodeURIComponent(sessionStorage.getItem("bt-token") || "1"));
  source.onmessage = ({data}) => {
    const event = JSON.parse(data);
    if (event.type === "snapshot") onSnapshot(event.state);
    else onEvent(event);
  };
  source.onerror = () => request("/api/state").then(onSnapshot).catch(e => showError(e.message));
  return source;
}
