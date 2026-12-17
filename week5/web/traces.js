const byId = id => document.getElementById(id);
const form = byId("trace-filters");
const project = byId("trace-project");
const authorize = byId("trace-authorize");
const load = byId("load-traces");
const status = byId("trace-status");
const runs = byId("trace-runs");
const usd = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD", maximumFractionDigits: 8});

function node(tag, text = "") {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
}

function costLabel(cost) {
    if (!cost) return "Cost not recorded";
    if (cost.requests === 0) return "No model calls";
    if (cost.estimated_total_usd != null) return `Est. ${usd.format(cost.estimated_total_usd)}`;
    if (Number(cost.known_subtotal_usd) > 0) return `Est. ${usd.format(cost.known_subtotal_usd)} known subtotal`;
    return "Cost unavailable";
}

function badge(label, variant) {
    const item = node("span", label);
    item.className = "trace-badge";
    item.dataset.variant = variant;
    return item;
}

function countLabel(count, noun) {
    return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

function renderRun(run, index) {
    const group = node("details");
    group.className = "trace-run";
    group.open = index === 0;
    const header = node("summary");
    const title = node("span", run.question ?? "Question not recorded");
    title.className = "trace-title";
    const meta = node("span", [run.at_utc && new Date(run.at_utc).toLocaleString(), run.dataset, run.model,
        countLabel(run.events.length, "tool event"), run.cost?.requests > 0 && countLabel(run.cost.requests, "model call")]
        .filter(Boolean).join(" · "));
    meta.className = "trace-meta";
    header.append(title, badge(costLabel(run.cost), "cost"), meta);
    group.append(header);
    const events = node("ol");
    events.className = "trace-events";
    for (const event of run.events) {
        const item = node("li");
        const label = node("div");
        label.className = "trace-event-label";
        label.append(node("code", event.tool), badge(event.status, event.status));
        item.append(label, node("code", JSON.stringify(event.arguments)));
        if (event.error_type) item.append(node("p", event.error_type));
        if (event.steps?.length) {
            const steps = node("ol");
            steps.className = "trace-steps";
            for (const step of event.steps) {
                const parts = [step.step.replaceAll("_", " "), step.issue_key,
                    step.jira_status, step.error_type || step.reason,
                    step.attempts && countLabel(step.attempts, "attempt"),
                    step.duration_ms == null ? null : `${step.duration_ms} ms`];
                const detail = node("li");
                detail.append(node("span", parts.filter(Boolean).join(" · ")), badge(step.status, step.status));
                steps.append(detail);
            }
            item.append(steps);
        }
        const raw = node("details");
        raw.className = "answer-json";
        raw.append(node("summary", "View JSON"), node("pre", JSON.stringify(event, null, 2)));
        item.append(raw);
        events.append(item);
    }
    const body = node("div");
    body.className = "trace-body";
    if (run.cost?.unknown_cost_requests > 0) {
        body.append(node("p", `${countLabel(run.cost.unknown_cost_requests, "model call")} without a cost estimate.`));
    }
    body.append(run.events.length ? events : node("p", "No tool events recorded."), node("code", run.run_id));
    group.append(body);
    return group;
}

form.addEventListener("change", () => {
    runs.replaceChildren();
    load.disabled = !authorize.checked || !project.value;
    status.textContent = authorize.checked ? "Load traces for the selected project." : "Turn on Authorize to view traces.";
});

form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!authorize.checked || !project.value) return;
    const params = new URLSearchParams({project_id: project.value, authorized: authorize.checked});
    runs.replaceChildren();
    status.textContent = "Loading traces…";
    load.disabled = project.disabled = authorize.disabled = true;
    try {
        const response = await fetch(`/jira-traces?${params}`);
        if (!response.ok) throw new Error("Could not load Jira traces.");
        const result = await response.json();
        runs.replaceChildren(...result.runs.map(renderRun));
        status.textContent = result.runs.length ? countLabel(result.runs.length, "recent run") : "No tool traces for this project.";
    } catch (error) {
        status.textContent = error.message;
    } finally {
        load.disabled = project.disabled = authorize.disabled = false;
    }
});

try {
    const response = await fetch("/jira-projects");
    if (!response.ok) throw new Error("Could not load Jira projects.");
    const projects = await response.json();
    project.replaceChildren(...projects.map(key => new Option(key, key)));
    load.disabled = !authorize.checked || !project.value;
    status.textContent = "Turn on Authorize to view traces.";
} catch (error) {
    status.textContent = error.message;
}
