const byId = id => document.getElementById(id);
const authorize = byId("authorize");
const project = byId("project");
const dataset = byId("dataset");
const ask = byId("ask");
const question = byId("question");
const send = byId("send");
const demos = byId("demo-cases");
const demoButtons = [...demos.querySelectorAll("button")];
const messages = byId("messages");
const turns = byId("turns");
const empty = byId("empty");
const announcement = byId("announcement");
let activeRequest = false;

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

async function request(url, options) {
    const response = await fetch(url, options);
    if (response.ok) return response;
    const body = await response.json().catch(() => ({}));
    const outdated = response.status === 422 && Array.isArray(body.detail)
        && body.detail.some(error => error.type === "extra_forbidden" && error.loc?.at(-1) === "simulate_jira_timeout");
    const message = outdated ? "Restart the Week 5 server to run demo cases."
        : response.status === 422 ? "Enter a shorter question and a valid project."
        : typeof body.detail === "string" ? body.detail : "Jira is unavailable.";
    throw Object.assign(new Error(message), { status: response.status });
}

async function loadProjects() {
    try {
        const response = await request("/jira-projects");
        const projects = await response.json();
        if (!projects.length) throw new Error("No Jira projects are available.");
        project.replaceChildren(new Option("Select project", ""), ...projects.map(key => new Option(key, key)));
        if (projects.length === 1) project.value = projects[0];
        project.disabled = send.disabled = false;
    } catch (error) {
        empty.querySelector("p").textContent = error.message;
        announcement.textContent = error.message;
    }
}

loadProjects();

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

function createTurn(prompt, projectKey, datasetLabel, scenario) {
    const turn = element("article", "", "turn");
    const user = element("p", "", "user-message");
    const scope = [projectKey, datasetLabel];
    if (scenario === "timeout") scope.push("Simulated Jira outage");
    user.append(element("span", scope.join(" · "), "user-project"), document.createTextNode(prompt));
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

function showAnswer(answer, analysis) {
    const details = element("details", "", "answer-json");
    details.append(
        element("summary", "View JSON"),
        element("h2", "Model output"),
        element("pre", JSON.stringify(analysis.decision, null, 2)),
        element("h2", "Jira evidence"),
        element("pre", JSON.stringify(analysis.evidence, null, 2)),
    );
    answer.append(element("p", analysis.answer, "answer-text"), details);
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
    activeRequest = true;
    const projectKey = project.value;
    const datasetKey = dataset.value;
    const authorized = authorize.checked;
    const turn = createTurn(prompt, projectKey, dataset.selectedOptions[0].textContent, scenario);
    empty.hidden = send.disabled = project.disabled = dataset.disabled = authorize.disabled = true;
    demoButtons.forEach(button => { button.disabled = true; });
    messages.scrollTop = messages.scrollHeight;
    announcement.textContent = "Checking your request…";
    let complete = false;
    try {
        const body = { project_id: projectKey, dataset: datasetKey, authorized, question: prompt };
        if (scenario === "timeout") body.simulate_jira_timeout = true;
        const response = await request("/analyze-jira/stream", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
        for await (const update of readEvents(response.body)) {
            if (update.type === "tool") turn.update(update);
            if (update.type === "progress") turn.progress(update);
            if (update.type === "error") throw Object.assign(new Error(update.message), { status: update.status });
            if (update.type === "result") {
                showAnswer(turn.answer, update.analysis);
                complete = true;
            }
            if (!complete) messages.scrollTop = messages.scrollHeight;
        }
        if (!complete) throw new Error("The connection ended before the analysis finished.");
        turn.finish(false);
    } catch (error) {
        const message = authorized && scenario === "cross-project" && error.status === 403
            ? "Project access denied. No issues returned." : error.message;
        turn.answer.replaceChildren(element("p", message, "error"));
        turn.finish(true);
    } finally {
        activeRequest = false;
        send.disabled = project.disabled = dataset.disabled = authorize.disabled = false;
        demoButtons.forEach(button => { button.disabled = false; });
        if (scenario) messages.scrollTop = messages.scrollHeight;
    }
}
