const API = (import.meta.env.VITE_API_URL || "http://localhost:8001").replace(/\/+$/, "");

export function token() {
  return localStorage.getItem("commerce_token");
}

export async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token()) headers.Authorization = `Bearer ${token()}`;
  const response = await fetch(`${API}${path}`, { ...options, headers });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(body.detail)
      ? body.detail.map((item) => item.msg).filter(Boolean).join(", ")
      : body.detail;
    const error = new Error(detail || "Request failed");
    error.status = response.status;
    throw error;
  }
  return body;
}
