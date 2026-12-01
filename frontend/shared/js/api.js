/* One place that talks to the server. Every call sends the anti-CSRF header and cookies. */
export class ApiError extends Error {
  constructor(status, message, data = null) {
    super(message);
    this.status = status;
    this.data = data;
    this.retryAfter = data?.detail?.retry_after ?? 0;
  }
}

let onUnauthorized = null;
/** Register what happens when the session has ended (portal: go to login, kiosk: show login). */
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

function messageFor(data, status) {
  const d = data?.detail;
  if (typeof d === "string") return d;
  if (d?.message) return d.message;
  if (Array.isArray(d) && d[0]) return `Please check the “${String(d[0].loc?.at(-1) ?? "form").replace(/_/g, " ")}” field.`;
  return status >= 500 ? "The server had a problem. Please try again." : "Something went wrong. Please try again.";
}

export async function api(path, { method = "GET", body } = {}) {
  const options = { method, credentials: "same-origin", headers: { "X-SmartDoc": "1" } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, options);
  } catch {
    throw new ApiError(0, "Cannot reach the SmartDoc server. Check the connection and try again.");
  }
  const isJson = (res.headers.get("content-type") || "").includes("json");
  const data = isJson ? await res.json().catch(() => null) : null;
  if (!res.ok) {
    if (res.status === 401 && onUnauthorized && !path.endsWith("/login")) onUnauthorized();
    throw new ApiError(res.status, messageFor(data, res.status), data);
  }
  return data;
}
