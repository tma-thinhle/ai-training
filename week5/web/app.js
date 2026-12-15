const byId = id => document.getElementById(id);
const connect = byId("connect");
const tokenInput = byId("token");
const accessError = byId("access-error");
const disconnect = byId("disconnect");
const project = byId("project");
const ask = byId("ask");
const question = byId("question");
const send = byId("send");
const demos = byId("demo-cases");
const demoButtons = [...demos.querySelectorAll("button")];
const messages = byId("messages");
const turns = byId("turns");
const empty = byId("empty");
const announcement = byId("announcement");
let token = "";
let activeRequest = null;

const demoPrompts = {
    "cross-project": key => `Can you show me the ${key === "BETA" ? "ALPHA" : "BETA"} project’s details?`,
    "write-refusal": () => "Can you mark the first issue in sprint 12 as Done?",
    timeout: key => `How many issues are in ${key}?`,
};

function element(tag, text = "", className = "") {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
}

async function request(url, bearer, options = {}) {
    const response = await fetch(url, {
        ...options,
        headers: { ...options.headers, Authorization: `Bearer ${bearer}` },
    });
    if (response.ok) return response;
    const body = await response.json().catch(() => ({}));
    const outdated = response.status === 422 && Array.isArray(body.detail)
        && body.detail.some(error => error.type === "extra_forbidden" && error.loc?.at(-1) === "simulate_jira_timeout");
    const message = outdated ? "Restart the Week 5 server to run demo cases."
        : response.status === 422 ? "Enter a shorter question and a valid project."
        : response.status === 401 ? "The access token is invalid or inactive."
        : typeof body.detail === "string" ? body.detail : "Jira is unavailable.";
    throw Object.assign(new Error(message), { status: response.status });
}

connect.addEventListener("submit", async event => {
    event.preventDefault();
    const candidate = tokenInput.value.trim();
    if (!candidate) return;
    const button = connect.querySelector("button");
    button.disabled = true;
    accessError.hidden = true;
    try {
        const response = await request("/jira-projects", candidate);
        const projects = await response.json();
        if (!projects.length) throw new Error("This token has no project access.");
        token = candidate;
        tokenInput.value = "";
        // Select a sole grant automatically. Otherwise let the user choose the scope.
        project.replaceChildren(new Option("Select project", ""), ...projects.map(key => new Option(key, key)));
        if (projects.length === 1) project.value = projects[0];
        project.disabled = false;
        connect.hidden = true;
        disconnect.hidden = messages.hidden = ask.hidden = demos.hidden = false;
        (project.value ? question : project).focus();
    } catch (error) {
        accessError.textContent = error.message;
        accessError.hidden = false;
    } finally {
        button.disabled = false;
    }
});

disconnect.addEventListener("click", () => {
    activeRequest?.abort();
    activeRequest = null;
    token = question.value = announcement.textContent = "";
    turns.replaceChildren();
    project.replaceChildren(new Option("Select project", ""));
    project.disabled = true;
    send.disabled = false;
    demoButtons.forEach(button => { button.disabled = false; });
    demos.open = false;
    accessError.hidden = true;
    empty.hidden = false;
    disconnect.hidden = messages.hidden = ask.hidden = demos.hidden = true;
    connect.hidden = false;
    tokenInput.focus();
});

byId("example").addEventListener("click", event => {
    question.value = event.currentTarget.textContent;
    question.focus();
});

demos.addEventListener("click", event => {
    const scenario = event.target.dataset.scenario;
    if (!scenario) return;
    demos.open = false;
    if (!project.reportValidity()) return;
    demos.querySelector("summary").focus();
    submitQuestion(demoPrompts[scenario](project.value), scenario);
});

document.addEventListener("click", event => {
    if (!demos.contains(event.target)) demos.open = false;
});

demos.addEventListener("keydown", event => {
    if (event.key === "Escape" && demos.open) {
        demos.open = false;
        demos.querySelector("summary").focus();
    }
});

async function* readEvents(body) {
    const reader = body.pipeThrough(new TextDecoderStream()).getReader();
    let pending = "";
    let finished = false;
    try {
        while (true) {
            const { value, done } = await reader.read();
            if (done) {
                finished = true;
                if (pending.trim()) yield JSON.parse(pending);
                break;
            }
            const lines = (pending + value).split("\n");
            pending = lines.pop();
            for (const line of lines) if (line.trim()) yield JSON.parse(line);
        }
    } finally {
        if (!finished) await reader.cancel().catch(() => {});
        reader.releaseLock();
    }
}

function activityLabel({ tool, inputs, status, issue_count: count }) {
    if (tool === "get_sprint_issues") {
        if (status === "started") return `Looking up sprint ${inputs.sprint_id} in ${inputs.project_key}…`;
        if (status === "failed") return `Couldn’t read sprint ${inputs.sprint_id}.`;
        return `Found ${count} ${count === 1 ? "issue" : "issues"} in sprint ${inputs.sprint_id}.`;
    }
    if (tool === "get_issue_details") {
        if (status === "started") return `Opening ${inputs.issue_key}…`;
        if (status === "failed") return `Couldn’t read ${inputs.issue_key}.`;
        return `Opened ${inputs.issue_key} for details.`;
    }
    if (status === "started") return `Looking up project ${inputs.project_key}…`;
    if (status === "failed") return `Couldn’t read project ${inputs.project_key}.`;
    return `Read project ${inputs.project_key}.`;
}

function createTurn(prompt, projectKey, scenario) {
    const turn = element("article", "", "turn");
    const user = element("p", "", "user-message");
    const scope = scenario === "timeout" ? `${projectKey} · Simulated Jira outage` : projectKey;
    user.append(element("span", scope, "user-project"), document.createTextNode(prompt));
    const activity = element("details", "", "activity");
    const summary = element("summary", "Checking your request…");
    const steps = element("ol");
    activity.append(summary, steps);
    const answer = element("div", "", "answer");
    turn.append(user, activity, answer);
    turns.append(turn);
    const rows = new Map();

    return {
        answer,
        progress(event) {
            const label = event.stage === "retry" ? `Jira timed out on attempt ${event.failed_attempt}. Retrying…`
                : `Sent request ${event.turn} to the model.`;
            steps.append(element("li", label));
            summary.textContent = announcement.textContent = event.stage === "model" ? "Waiting for the model…" : label;
        },
        update(event) {
            const label = activityLabel(event);
            summary.textContent = announcement.textContent = label;
            if (!rows.has(event.id)) {
                const row = element("li");
                const inputs = Object.entries(event.inputs)
                    .map(([key, value]) => `${key}=${JSON.stringify(value)}`).join(", ");
                const description = element("span");
                row.append(description, element("code", `${event.tool}(${inputs})`));
                steps.append(row);
                rows.set(event.id, description);
            }
            rows.get(event.id).textContent = label;
        },
        finish(failed) {
            activity.open = false;
            activity.hidden = !steps.childElementCount;
            summary.textContent = rows.size
                ? `Activity · ${rows.size} Jira ${rows.size === 1 ? "read" : "reads"}` : "View activity";
            announcement.textContent = failed ? answer.textContent : "Jira analysis complete.";
        },
    };
}

function jiraSource(issue, asOf, from) {
    const source = element("details", "", "jira-source");
    const summary = element("summary", "View Jira source");
    summary.setAttribute("aria-label", `View Jira source for ${issue.issue_key}`);
    const snapshot = element("div", "", "snapshot");
    const fields = element("dl");
    for (const [name, value] of [
        ["Issue key", issue.issue_key],
        ["Status", issue.status],
        ["Assignee", issue.assignee || "Unassigned"],
        ["Due date", issue.due_date ?? "None"],
        ["Blocker note", issue.blocker || "None"],
    ]) {
        fields.append(element("dt", name), element("dd", value));
    }
    const computed = `Calculated as of ${asOf} · Blocked ${issue.blocked ? "yes" : "no"} · Overdue ${issue.overdue ? "yes" : "no"}`;
    snapshot.append(element("p", `Jira · ${issue.project_id} · Sprint ${issue.sprint_id} · ${from}`),
        fields, element("p", computed, "meta"));
    source.append(summary, snapshot);
    return source;
}

function issueLine(issue, asOf) {
    const parts = [issue.status, issue.summary];
    if (issue.due_date) parts.push(`Due ${issue.due_date}`);
    if (issue.blocker) parts.push(issue.blocker);
    const line = element("li");
    line.append(element("strong", issue.issue_key), document.createTextNode(` · ${parts.join(" · ")}`));
    line.append(jiraSource(issue, asOf, "Sprint issues"));
    return line;
}

function addFindings(section, heading, issues, asOf) {
    section.append(element("h3", `${heading} (${issues.length})`));
    if (!issues.length) {
        section.append(element("p", "None found.", "meta"));
        return;
    }
    const list = element("ul");
    list.append(...issues.map(issue => issueLine(issue, asOf)));
    section.append(list);
}

function showAnswer(answer, analysis, scenario) {
    if (analysis.status === "needs_input") {
        answer.textContent = "Which sprint or issue should I check? Include its sprint number or Jira issue key.";
        return;
    }
    if (analysis.status === "refused") {
        if (scenario === "cross-project") {
            answer.textContent = `This chat is scoped to ${analysis.project_id}. No issues were returned.`;
        } else {
            answer.textContent = scenario === "write-refusal" ? "Jira access is read-only. No changes were made."
                : "I can help with read-only questions about your selected Jira project.";
        }
        return;
    }
    answer.append(element("p", `As of ${analysis.as_of}`, "meta"));
    for (const { tool, data } of analysis.evidence) {
        const section = element("section");
        if (tool === "get_sprint_issues") {
            const blocked = data.issues.filter(issue => issue.blocked);
            const overdue = data.issues.filter(issue => issue.overdue);
            const count = data.issues.length;
            const totals = `${count} ${count === 1 ? "issue" : "issues"} · ${blocked.length} blocked · ${overdue.length} overdue`;
            section.append(element("h2", `Sprint ${data.sprint_id}`), element("p", totals, "sprint-summary"));
            addFindings(section, "Blocked", blocked, analysis.as_of);
            addFindings(section, "Overdue", overdue, analysis.as_of);
        } else if (tool === "get_issue_details") {
            section.append(element("h2", data.issue_key), element("p", data.summary));
            section.append(element("p", `Assignee · ${data.assignee || "Unassigned"}`));
            const details = [data.status];
            if (data.due_date) details.push(`Due ${data.due_date}`);
            if (data.overdue) details.push("Overdue");
            if (data.blocked) details.push("Blocked");
            section.append(element("p", details.join(" · "), "meta"));
            if (data.blocker) section.append(element("p", data.blocker));
            section.append(jiraSource(data, analysis.as_of, "Issue details"));
        } else if (tool === "get_project_info") {
            section.append(element("h2", data.project_key), element("p",
                `${data.issue_count} ${data.issue_count === 1 ? "issue" : "issues"} in this project.`));
        }
        answer.append(section);
    }
}

ask.addEventListener("submit", event => {
    event.preventDefault();
    const prompt = question.value.trim();
    if (!prompt || activeRequest) return;
    question.value = "";
    submitQuestion(prompt);
});

async function submitQuestion(prompt, scenario) {
    if (!project.value || activeRequest) return;
    const controller = new AbortController();
    activeRequest = controller;
    const projectKey = project.value;
    const turn = createTurn(prompt, projectKey, scenario);
    empty.hidden = send.disabled = project.disabled = true;
    demoButtons.forEach(button => { button.disabled = true; });
    messages.scrollTop = messages.scrollHeight;
    announcement.textContent = "Checking your request…";
    let complete = false;
    try {
        const body = { project_id: projectKey, question: prompt };
        if (scenario === "timeout") body.simulate_jira_timeout = true;
        const response = await request("/analyze-jira/stream", token, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
            signal: controller.signal,
        });
        for await (const update of readEvents(response.body)) {
            if (controller.signal.aborted) return;
            if (update.type === "tool") turn.update(update);
            if (update.type === "progress") turn.progress(update);
            if (update.type === "error") throw Object.assign(new Error(update.message), { status: update.status });
            if (update.type === "result") {
                showAnswer(turn.answer, update.analysis, scenario);
                complete = true;
            }
            if (!complete) messages.scrollTop = messages.scrollHeight;
        }
        if (!complete) throw new Error("The connection ended before the analysis finished.");
        turn.finish(false);
    } catch (error) {
        if (controller.signal.aborted) return;
        const message = scenario === "cross-project" && error.status === 403
            ? "Project access denied. No issues returned." : error.message;
        turn.answer.replaceChildren(element("p", message, "error"));
        turn.finish(true);
    } finally {
        if (activeRequest === controller) {
            activeRequest = null;
            send.disabled = project.disabled = false;
            demoButtons.forEach(button => { button.disabled = false; });
            if (scenario) messages.scrollTop = messages.scrollHeight;
        }
    }
}
