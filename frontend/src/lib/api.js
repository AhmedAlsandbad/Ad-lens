export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// Fired after any call that may have spent money, so the header's spend card
// refreshes at once instead of on its next minute tick.
export const SPEND_EVENT = "adlens:spend";
const paid = (promise) =>
  promise.finally(() => window.dispatchEvent(new Event(SPEND_EVENT)));

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError("Can't reach the backend. Is uvicorn running on port 8000?", 0);
  }

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const detail =
      (data && (data.detail || data.message)) || response.statusText || "Request failed";
    throw new ApiError(typeof detail === "string" ? detail : JSON.stringify(detail), response.status);
  }
  return data;
}

const qs = (params) => {
  const clean = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""),
  );
  return new URLSearchParams(clean).toString();
};

const json = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  health: () => request("/health"),

  searchAds: (params, signal) => paid(request(`/api/ads/search?${qs(params)}`, { signal })),
  analyzeAd: (id, refresh = false) =>
    paid(request(`/api/ads/${encodeURIComponent(id)}/analyze?${qs({ refresh })}`)),
  saveAd: (id, tags = []) =>
    request(`/api/ads/${encodeURIComponent(id)}/save?${qs({ tags: tags.join(",") })}`, {
      method: "POST",
    }),

  swipe: (params = {}) => request(`/api/swipe/?${qs(params)}`),
  swipeTags: () => request("/api/swipe/tags"),
  spend: () => request("/api/spend"),
  setTags: (id, tags) =>
    request(`/api/swipe/${id}/tags`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tags }),
    }),
  setNotes: (id, notes) =>
    request(`/api/swipe/${id}/notes`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notes }),
    }),
  deleteSaved: (id) => request(`/api/swipe/${id}`, { method: "DELETE" }),

  brand: () => request("/api/brand/"),
  extractWebsite: (url) => request("/api/brand/extract/website", json({ url })),
  extractInstagram: (url) => request("/api/brand/extract/instagram", json({ url })),
  extractDocument: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/api/brand/extract/document", { method: "POST", body: form });
  },
  buildBrand: (payload) => paid(request("/api/brand/build", json(payload))),
  saveBrand: (payload) =>
    request("/api/brand/", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  generateHooks: (payload) => paid(request("/api/generate/hooks", json(payload))),
  generateScript: (payload) => paid(request("/api/generate/script", json(payload))),
  listScripts: () => request("/api/generate/scripts"),
  getScript: (id) => request(`/api/generate/scripts/${id}`),
};
