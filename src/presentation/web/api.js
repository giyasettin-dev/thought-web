/** REST client for the ThoughtWeb Python DDD backend. */

async function request(url, options = {}) {
  const { timeoutMs = 50000, ...fetchOptions } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      ...fetchOptions,
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("Request timed out — check if Ollama is running.");
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  getWeb: () => request("/api/web"),

  createRoot: ({ title, x, y, color = null, note = "" }) =>
    request("/api/thoughts/root", {
      method: "POST",
      body: JSON.stringify({ title, x, y, color, note }),
    }),

  sproutChild: (parentId, { title = "New thought", note = "", x = null, y = null } = {}) =>
    request(`/api/thoughts/${encodeURIComponent(parentId)}/children`, {
      method: "POST",
      body: JSON.stringify({ title, note, x, y }),
    }),

  moveThought: (thoughtId, { dx, dy, moveSubtree = true }) =>
    request(`/api/thoughts/${encodeURIComponent(thoughtId)}/move`, {
      method: "POST",
      body: JSON.stringify({ dx, dy, moveSubtree }),
    }),

  updateThought: (thoughtId, patch) =>
    request(`/api/thoughts/${encodeURIComponent(thoughtId)}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  reparentThought: (thoughtId, newParentId) =>
    request(`/api/thoughts/${encodeURIComponent(thoughtId)}/reparent`, {
      method: "POST",
      body: JSON.stringify({ newParentId }),
    }),

  deleteThought: (thoughtId) =>
    request(`/api/thoughts/${encodeURIComponent(thoughtId)}`, {
      method: "DELETE",
    }),

  toggleCrossLink: (sourceId, targetId, label = "") =>
    request("/api/links/toggle", {
      method: "POST",
      body: JSON.stringify({ sourceId, targetId, label }),
    }),

  getContext: (thoughtId) =>
    request(`/api/thoughts/${encodeURIComponent(thoughtId)}/context`),

  search: (query) =>
    request(`/api/search?q=${encodeURIComponent(query)}`),

  undo: () =>
    request("/api/undo", {
      method: "POST",
      body: JSON.stringify({}),
    }),

  redo: () =>
    request("/api/redo", {
      method: "POST",
      body: JSON.stringify({}),
    }),

  resetWeb: (mode = "empty") =>
    request("/api/web/reset", {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),

  getAiSettings: () => request("/api/ai/settings"),

  updateAiSettings: (patch) =>
    request("/api/ai/settings", {
      method: "POST",
      body: JSON.stringify(patch),
    }),

  expandThought: (thoughtId, { hint = "" } = {}) =>
    request(`/api/thoughts/${encodeURIComponent(thoughtId)}/expand`, {
      method: "POST",
      body: JSON.stringify({ hint }),
    }),

  draftNote: (thoughtId, { prompt = "" } = {}) =>
    request(`/api/thoughts/${encodeURIComponent(thoughtId)}/draft-note`, {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),
};
