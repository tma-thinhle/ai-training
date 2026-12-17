// Shared fetch and browser-session handling. Never persist passwords or chat text.
const STORAGE_KEY = "week4.session";

export class ApiError extends Error {
    constructor(message, status) {
        super(message);
        this.status = status;
    }
}

export async function request(path, { method = "GET", body, token } = {}) {
    const headers = {};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (token) headers.Authorization = `Bearer ${token}`;
    let response;
    try {
        response = await fetch(path, {
            method, headers, cache: "no-store", credentials: "omit",
            body: body === undefined ? undefined : JSON.stringify(body),
        });
    } catch {
        throw new ApiError("Couldn’t reach the server. Try again.", 0);
    }
    if (response.status === 204) return null;
    const data = await response.json().catch(() => null);
    if (!response.ok) {
        const fallback = response.status === 422 ? "Check your input." : "Request failed. Try again.";
        throw new ApiError(typeof data?.detail === "string" ? data.detail : fallback, response.status);
    }
    if (data === null) throw new ApiError("The server returned an unreadable response.", response.status);
    return data;
}

export function clearSession() {
    try { localStorage.removeItem(STORAGE_KEY); } catch { /* Storage may be disabled. */ }
}

export function readSession() {
    try {
        const session = JSON.parse(localStorage.getItem(STORAGE_KEY));
        if (!session || typeof session.access_token !== "string" || !session.access_token
                || typeof session.user_id !== "string" || !Array.isArray(session.project_ids)
                || !session.project_ids.every(id => typeof id === "string" && id.trim())
                || !Number.isFinite(Date.parse(session.expires_at))
                || Date.parse(session.expires_at) <= Date.now()) {
            clearSession();
            return null;
        }
        return session;
    } catch {
        clearSession();
        return null;
    }
}

export function saveSession(data) {
    const session = {
        access_token: data.access_token, user_id: data.user_id,
        project_ids: data.project_ids, expires_at: data.expires_at,
    };
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    } catch {
        throw new Error("Allow browser storage to sign in.");
    }
}

export function showError(element, message = "") {
    element.textContent = message;
    element.hidden = !message;
}

export function goToLogin() {
    clearSession();
    location.replace("/login");
}
