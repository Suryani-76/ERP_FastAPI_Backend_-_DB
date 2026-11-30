/**
 * Shared API client & token storage for all 4 persona portals.
 */
window.MilkAPI = {
  getToken(persona) {
    return localStorage.getItem(`milk_token_${persona}`) || "";
  },
  setToken(persona, token, user) {
    localStorage.setItem(`milk_token_${persona}`, token);
    if (user) localStorage.setItem(`milk_user_${persona}`, JSON.stringify(user));
  },
  clearToken(persona) {
    localStorage.removeItem(`milk_token_${persona}`);
    localStorage.removeItem(`milk_user_${persona}`);
  },
  getUser(persona) {
    try {
      return JSON.parse(localStorage.getItem(`milk_user_${persona}`) || "null");
    } catch {
      return null;
    }
  },
  async request(path, { method = "GET", body = null, persona = null } = {}) {
    const headers = { "Content-Type": "application/json" };
    if (persona) {
      const token = this.getToken(persona);
      if (token) headers["Authorization"] = `Bearer ${token}`;
    }
    const res = await fetch(path, {
      method,
      headers,
      body: body ? JSON.stringify(body) : null,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Request failed (${res.status})`);
    }
    return data;
  },
};
