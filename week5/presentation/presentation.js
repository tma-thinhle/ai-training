const issues = [
    { key: "ALPHA-1201", status: "In Progress", next: "ALPHA-1080" },
    { key: "ALPHA-1080", status: "Blocked", next: "ALPHA-1070" },
    { key: "ALPHA-1070", status: "Done" },
];

const details = {
    scoring: {
        title: "Scoring the 20 canonical cases",
        text: "All 17 authorized cases selected the correct tool and arguments. The three denied cases stopped before any model call or Jira read. They still count in the denominator for first-tool selection.",
        href: "../reports/submission-for-week5/review.md",
        link: "Read the canonical review",
    },
    start: {
        title: "Request context",
        text: "The API validates the request and checks access, then creates a per-request context with the project, dataset, analysis date, budget, and trace. The Runner receives the question, instructions, each tool’s argument schema, and the AgentDecision schema.",
    },
    budget: {
        title: "Checks before each model turn",
        text: "The Runner calls the app’s model adapter. MeteredCalls checks access and reserves request and token budget. When the Responses API replies, the adapter records and settles usage before returning the response to the Runner.",
    },
    callback: {
        title: "FunctionTool callback",
        text: "The Runner calls the registered Python callback, which parses and validates the JSON arguments. RequestContext checks project scope, access, and read limits before JiraClient sends a GET request. The app saves the result under an evidence_ref and records the read in the tool trace.",
    },
    decision: {
        title: "Final agent output",
        text: "A shortened example from the saved case. Instructions tell the model when to choose answered, needs_input, or refused. The AgentDecision schema constrains the permitted values and JSON structure.",
        json: {
            status: "answered",
            answer: "ALPHA-1070 is Done. ALPHA-1080 remains Blocked, and ALPHA-1201 still records that it is waiting on ALPHA-1080.",
            reason: null,
            evidence_refs: issues.map(({ key }) => `issue:${key}`),
        },
    },
    render: {
        title: "Attach evidence to the response",
        text: "render() checks that each evidence_ref exists in the request context, retrieves the saved data, and builds the AnalysisResponse. A valid reference confirms the record exists. You can check each claim against that Jira record. The browser receives the result as an NDJSON event.",
    },
    dependency: {
        title: "Finish from tool output",
        text: "check_sprint_dependencies can read the sprint, blockers, and dependencies in a single tool call. Once evidence is available, finish_dependency_check builds the AgentDecision. render() formats verified statuses and explains why any dependency could not be verified.",
        href: "#recovery",
        link: "See the partial result",
    },
    csv: { title: "CSV download flow", text: "The agent selects export_sprint_issues_csv to offer a download. The tool returns an issue count and a short preview. When the user clicks Download CSV, the browser sends a separate POST /jira-export request. The API checks access, fetches the file from Jira, and returns it to the browser.", href: "../api.py", link: "View the CSV endpoint" },
};

// These payloads illustrate fields from the saved case, with example protocol IDs.
issues.forEach((issue, index) => {
    const callId = `call_${index + 1}`;
    details[`call-${index}`] = {
        title: "Tool arguments",
        text: "IssueArgs requires a valid issue_key format. The harness checks project scope separately. The example call_id pairs the tool call with its result.",
        json: { type: "function_call", call_id: callId, name: "get_issue_details", arguments: JSON.stringify({ issue_key: issue.key }) },
    };
    details[`output-${index}`] = {
        title: "Tool output sent back to the model",
        text: "The SDK matches the result using call_id. The app uses evidence_ref to look up the saved Jira data when building the response. This example payload is abbreviated.",
        json: {
            type: "function_call_output",
            call_id: callId,
            output: JSON.stringify({ evidence_ref: `issue:${issue.key}`, status: issue.status, ...(issue.next && { waits_for: issue.next }) }),
        },
    };
});

// Each row holds sender, recipient, visible label, optional detail, and return style.
const stages = [
    {
        label: "Setup",
        rows: [
            [0, 1, "POST · Analyze"],
            [1, 1, "Validate request · create context", "start"],
            [1, 2, "Runner.run"],
        ],
    },
    ...issues.map((issue, index) => ({
        label: `Turn ${index + 1} / 4`,
        rows: [
            [2, 3, "Prepare model turn"],
            ...(index === 0 ? [[3, 3, "Check access · reserve budget", "budget"]] : []),
            [3, 4, index === 0 ? "Question + schemas" : `Tool output · ${issues[index - 1].key}`, index === 0 ? undefined : `output-${index - 1}`],
            [4, 3, "function_call + usage", `call-${index}`, true],
            ...(index === 0 ? [[3, 3, "Record usage · settle budget", "budget"]] : []),
            [3, 2, `Read ${issue.key}`, undefined, true],
            [2, 3, "FunctionTool callback", "callback"],
            ...(index === 0 ? [[3, 3, "Validate arguments · check scope", "callback"]] : []),
            [3, 5, `GET /issues/${issue.key}`],
            [5, 3, issue.next ? `${issue.status} · waiting on ${issue.next}` : issue.status, undefined, true],
            ...(index === 0 ? [[3, 3, "Save evidence · record trace", "callback"]] : []),
            [3, 2, "Tool JSON + evidence_ref", `output-${index}`, true],
            [2, 2, `Match output to call_${index + 1}`, `output-${index}`],
        ],
    })),
    {
        label: "Turn 4 / 4",
        rows: [
            [2, 3, "Prepare model turn"],
            [3, 4, "Tool output · ALPHA-1070", "output-2"],
            [4, 3, "AgentDecision + usage", "decision", true],
            [3, 2, "Model response", undefined, true],
            [2, 2, "Parse AgentDecision · finish run", "decision"],
            [2, 1, "Return AgentDecision", "decision", true],
            [1, 1, "render() · look up evidence_refs", "render"],
            [1, 0, "AnalysisResponse · NDJSON", undefined, true],
        ],
    },
];

const originalStages = [
    { label: "Request setup", rows: [
        [0, 1, "POST · Analyze"],
        [1, 1, "Check access · create context"],
        [1, 2, "Runner.run · schemas"],
    ] },
    { label: "Loop · one model turn", rows: [
        [2, 3, "get_response"],
        [3, 3, "Authorize · reserve budget"],
        [3, 4, "Input + schemas + history"],
        [4, 3, "Response + usage", undefined, true],
        [3, 3, "Record usage · settle budget"],
        [3, 2, "Model response", undefined, true],
    ] },
    { label: "If the model requests a tool", rows: [
        [2, 5, "FunctionTool callback · arguments JSON"],
        [5, 5, "Validate arguments · check scope"],
        [5, 6, "GET issue"],
        [6, 5, "Issue JSON", undefined, true],
        [5, 5, "Validate · save evidence · trace"],
        [5, 2, "Tool JSON + evidence_ref", undefined, true],
        [2, 2, "Pair output with call_id · loop"],
    ] },
    { label: "If the model returns its final output", rows: [
        [2, 2, "Parse AgentDecision · finish run"],
        [2, 1, "Return AgentDecision", undefined, true],
        [1, 1, "render() · attach saved evidence"],
        [1, 0, "AnalysisResponse · NDJSON", undefined, true],
        [0, 0, "Display answer and evidence"],
    ] },
];

const messages = document.querySelector("#messages");
const position = document.querySelector("#position");
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");
const dialog = document.querySelector("#detail");
const scroller = document.querySelector(".progressive");
const original = document.querySelector("#original");
let current = 0;
let revealed = 0;

function buildStage(stage, actors) {
    const group = document.createElement("div");
    group.className = "turn";
    const heading = document.createElement("h3");
    heading.textContent = stage.label;
    const rows = document.createElement("ol");
    for (const [from, to, label, detail, isReturn] of stage.rows) {
        const row = document.createElement("li");
        row.className = "message";
        row.classList.toggle("reverse", from > to);
        row.classList.toggle("return", Boolean(isReturn));
        row.classList.toggle("local", from === to);
        row.style.setProperty("--start", `${(Math.min(from, to) + 0.5) * 100 / actors.length}%`);
        row.style.setProperty("--span", `${Math.abs(from - to) * 100 / actors.length}%`);
        row.style.setProperty("--center", `${(from + to + 1) * 50 / actors.length}%`);
        const track = document.createElement("span");
        track.className = "message-track";
        track.setAttribute("aria-hidden", "true");
        const text = document.createElement(detail ? "button" : "span");
        text.className = "message-label";
        text.textContent = label;
        text.setAttribute("aria-label", `${from === to ? actors[from] : `${actors[from]} to ${actors[to]}`}. ${label}`);
        if (detail) text.dataset.detail = detail;
        row.append(track, text);
        rows.append(row);
    }
    group.append(heading, rows);
    return group;
}

function renderDiagram(container, content) {
    const actors = [...container.parentElement.querySelectorAll(".lanes span")].map((lane) => lane.textContent);
    const groups = content.map((stage) => buildStage(stage, actors));
    container.append(...groups);
    return groups;
}

const groups = renderDiagram(messages, stages);
renderDiagram(document.querySelector("#original-messages"), originalStages);

function selectTurn(index, keepContext) {
    current = index;
    revealed = Math.max(revealed, current);
    groups.forEach((group, turn) => {
        group.hidden = turn > revealed;
        group.classList.toggle("active", turn === current);
    });
    position.textContent = stages[current].label;
    previous.disabled = current === 0;
    next.disabled = current === stages.length - 1;
    if (keepContext) {
        const top = groups[current].getBoundingClientRect().top - scroller.getBoundingClientRect().top;
        scroller.scrollTop += top - scroller.querySelector(".lanes").offsetHeight - 54;
    }
}

function openDetail(key) {
    const detail = details[key];
    document.querySelector("#detail-title").textContent = detail.title;
    const body = document.querySelector("#detail-body");
    const paragraph = document.createElement("p");
    paragraph.textContent = detail.text;
    body.replaceChildren(paragraph);
    if (detail.json) {
        const pre = document.createElement("pre");
        pre.textContent = JSON.stringify(detail.json, null, 2);
        body.append(pre);
    }
    if (detail.href) {
        const link = document.createElement("a");
        link.href = detail.href;
        link.textContent = detail.link;
        if (detail.href.startsWith("#")) link.addEventListener("click", () => dialog.close());
        body.append(link);
    }
    dialog.showModal();
}

previous.addEventListener("click", () => { selectTurn(current - 1, true); });
next.addEventListener("click", () => { selectTurn(current + 1, true); });
document.querySelector("#show-original").addEventListener("click", () => original.showModal());
document.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-detail]");
    if (button) openDetail(button.dataset.detail);
});
selectTurn(0, false);
