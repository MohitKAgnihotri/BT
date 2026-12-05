export function showError(message) {
  const el = document.getElementById("error");
  el.textContent = message || "";
  el.hidden = !message;
}
async function authenticatedFetch(path, options) {
  const response = await fetch(path, {...options, headers: {
    "Content-Type": "application/json",
    "X-BT-Workspace": sessionStorage.getItem("bt-token") || "1"
  }});
  if (response.status === 403) document.getElementById("token-form").hidden = false;
  return response;
}
export async function request(path, options = {}) {
  const response = await authenticatedFetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `Request failed (${response.status})`);
  return result;
}
export async function requestBlob(path, options = {}) {
  const response = await authenticatedFetch(path, options);
  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    throw new Error(result.error || `Image request failed (${response.status})`);
  }
  return response.blob();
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
