import { goToLogin, readSession, request, showError } from "./session.js";

const form = document.querySelector("#ask-form");
const question = document.querySelector("#question");
const send = document.querySelector("#send");
const project = document.querySelector("#project");
const logout = document.querySelector("#logout");
const messages = document.querySelector("#messages");
const error = document.querySelector("#chat-error");
const session = readSession();
let ready = false;
let busy = false;

function updateControls() {
    question.disabled = !ready || busy || !project.value;
    project.disabled = !ready || busy;
    send.disabled = question.disabled || !question.value.trim();
    logout.disabled = !session || busy;
}

function addMessage(label, kind) {
    document.querySelector("#empty-chat")?.remove();
    const article = document.createElement("article");
    article.className = `message message-${kind}`;
    const heading = document.createElement("h2");
    heading.className = "message-label";
    heading.textContent = label;
    const body = document.createElement("div");
    body.className = "message-body";
    article.append(heading, body);
    messages.append(article);
    return { article, body };
}

function scrollToLatest() {
    messages.scrollTop = messages.scrollHeight;
}

function renderAnswer(body, answer) {
    if (answer.status === "unanswerable") {
        body.textContent = "I don’t have enough evidence to answer.";
        return;
    }
    if (answer.status === "conflict") {
        const status = document.createElement("span");
        status.className = "answer-status";
        status.textContent = "Conflicting sources";
        body.append(status);
    }
    for (const claim of answer.claims) {
        const section = document.createElement("div");
        section.className = "claim";
        const text = document.createElement("p");
        text.textContent = claim.text;
        const sources = document.createElement("div");
        sources.className = "sources";
        for (const citation of claim.citations) {
            // Native disclosure keeps citations inspectable without a UI framework.
            const source = document.createElement("details");
            source.className = "source";
            const summary = document.createElement("summary");
            summary.textContent = `${citation.source_id} · ${citation.title}`;
            const meta = document.createElement("p");
            meta.className = "source-meta";
            meta.textContent = `${citation.doc_id} · v${citation.document_version} · ${citation.start_char}–${citation.end_char}`;
            const passage = document.createElement("blockquote");
            passage.textContent = citation.passage;
            source.append(summary, meta, passage);
            sources.append(source);
        }
        section.append(text, sources);
        body.append(section);
    }
}

async function start() {
    if (!session) {
        goToLogin();
        return;
    }
    try {
        const user = await request("/me", { token: session.access_token });
        const userLabel = document.querySelector("#current-user");
        userLabel.textContent = user.user_id;
        userLabel.hidden = false;
        for (const id of session.project_ids) project.add(new Option(id, id));
        ready = true;
        updateControls();
        if (!session.project_ids.length) showError(error, "No project assigned.");
        question.focus();
    } catch (failure) {
        if (failure.status === 401) goToLogin();
        else showError(error, failure.message);
    } finally {
        updateControls();
    }
}

question.addEventListener("input", updateControls);
project.addEventListener("change", () => {
    // Keep different projects' messages apart. History exists only in this page.
    messages.replaceChildren();
    showError(error);
    updateControls();
});

form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!ready || busy || !question.value.trim() || !project.value) return;
    if (!readSession()) {
        goToLogin();
        return;
    }
    const text = question.value.trim();
    addMessage("You", "user").body.textContent = text;
    const pending = addMessage("Assistant", "assistant");
    pending.body.classList.add("pending");
    pending.body.textContent = "Answering…";
    busy = true;
    updateControls();
    showError(error);
    scrollToLatest();
    try {
        // Each question stands alone: chat history is never sent to the API.
        const answer = await request("/ask", {
            method: "POST", token: session.access_token,
            body: { project_id: project.value, question: text },
        });
        pending.body.replaceChildren();
        pending.body.classList.remove("pending");
        renderAnswer(pending.body, answer);
        question.value = "";
    } catch (failure) {
        pending.article.remove();
        if (failure.status === 401) goToLogin();
        else showError(error, failure.message);
    } finally {
        busy = false;
        updateControls();
        scrollToLatest();
        question.focus();
    }
});

logout.addEventListener("click", async () => {
    if (!session || busy) return;
    busy = true;
    updateControls();
    showError(error);
    try {
        await request("/logout", { method: "POST", token: session.access_token });
        goToLogin();
    } catch (failure) {
        if (failure.status === 401) goToLogin();
        else showError(error, failure.message); // Keep the token so logout can be retried.
    } finally {
        busy = false;
        updateControls();
    }
});

// Clear an old page restored by Back, or a session logged out in another tab.
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
window.addEventListener("storage", () => {
    if (readSession()?.access_token !== session?.access_token) location.reload();
});

start();
