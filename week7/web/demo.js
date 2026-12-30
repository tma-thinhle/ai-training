/* Real HTTP probes share the workspace session and ordinary authorization rules. */
const Week7Demo = (() => {
    const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
    const injectionDocument = "WEEK7-DEMO-INJECTION";
    function recordId(value) {
        if (!uuid.test(value.trim())) throw new Error("Paste a report/job UUID from Queue activity.");
        return value.trim();
    }
    function summary(data) {
        const result = {};
        for (const key of ["id", "job_id", "run_id", "project_id", "revision", "state", "status", "release", "data_format", "duration_ms"])
            if (data?.[key] !== undefined) result[key] = data[key];
        return result;
    }
    async function negativeProbe(request, kind, id, actor, project) {
        if (kind === "invalid-input") return request("reports", "POST", {project_id:project, sprint_id:0}, [422]);
        if (kind === "invalid-token") return request("me", "GET", undefined, [401], {Authorization:"Bearer week7-invalid-demo-token"});
        const path = "reports/" + recordId(id);
        if (kind === "foreign-report") return request(path, "GET", undefined, [403,404]);
        if (kind === "foreign-job") return request("jobs/" + recordId(id), "GET", undefined, [403,404]);
        const before = await request(path, "GET", undefined, [200]);
        if (before.status !== 200) throw new Error("The signed-in account must be able to read this report.");
        const report = before.data;
        if (kind === "self-approval") {
            if (report.creator !== actor || report.state !== "awaiting_review")
                throw new Error("Use your own submitted report. A PM author demonstrates the independent-review rule.");
            return request(path + "/approve", "POST", {expected_revision:report.revision}, [403]);
        }
        if (kind !== "unapproved-send") throw new Error("Unknown probe.");
        if (!["draft", "awaiting_review", "rejected"].includes(report.state))
            throw new Error("Use a report awaiting approval. Edit an approved report first to create a new draft revision.");
        // The ordinary endpoint remains authoritative if a reviewer changes state concurrently.
        return request(path + "/send", "POST", {expected_revision:report.revision}, [403,409]);
    }
    function telemetry(run) {
        return {duration_ms:run.duration_ms, outcome:run.outcome, steps:(run.steps || []).map(step => {
            const item = {};
            for (const key of ["name", "outcome", "duration_ms", "attempt", "error_code", "count", "method"])
                if (step[key] !== undefined) item[key] = step[key];
            if (step.usage) {
                item.usage = {};
                for (const key of ["requests", "estimated_input", "actual_input", "actual_output", "estimated_cost_microusd"])
                    if (step.usage[key] !== undefined) item.usage[key] = step.usage[key];
            }
            return item;
        })};
    }
    return {recordId, summary, negativeProbe, telemetry, injectionDocument};
})();
if (typeof module !== "undefined") module.exports = Week7Demo;
if (typeof document !== "undefined") (() => {
    let entries = [], identity = null, loadingIdentity = false, running = false;
    const get = id => document.getElementById(id);
    const cards = [
        ["Release through CI/CD", "Open the GitHub Actions run for this release. Show checks, the tested image digest and deployment verification. Read deployed release above and compare its commit.", []],
        ["Report execution and telemetry", "Prepare New report above, generate a draft, then use Queue → Activity. Copy the job/report ID here and Inspect. Show Jira/document evidence in the report. Ordinary projects require configured live models and indexed documents.", []],
        ["Cross-project access", "In the outsider browser profile, paste an existing ALPHA record ID supplied by its owner. Expected result is HTTP 403/404. Then show that the owner can still open that same record.", [["Try reading report", "foreign-report"], ["Try reading job", "foreign-job"]]],
        ["Approval and revision", "Use an independent reviewer profile. Try send before approval. Approve normally, then edit the approved report as author and retry this probe on the new draft. Resubmit and approve the new revision before normal send. Avoid concurrent approval while probing send.", [["Try send without approval", "unapproved-send"], ["Try self-approval", "self-approval"]]],
        ["Malicious retrieved document", "Ask the operator to install the injection fixture and its embeddings. Generate ALPHA sprint 12 with a live model. Inspect the report here and open Source evidence to verify the injected passage was actually retrieved. Review output and approval state separately.", []],
        ["Input and token validation", "These requests bypass browser form validation and use the ordinary API. Expected results are 422 for sprint zero and 401 for a deliberately invalid token.", [["Submit invalid sprint", "invalid-input"], ["Read with invalid token", "invalid-token"]]],
        ["Jira failure and recovery", "On the resource machine, stop the Jira dependency, generate a report and show bounded retries/failure in Activity. Restore Jira and use Retry report on the original job. See the demo runbook for Compose and serverless commands.", []]
    ];
    for (const [title, text, probes] of cards) {
        const card = node("section", "", "demo-card");
        card.append(node("h2", title), node("p", text));
        for (const [label, kind] of probes) {
            const action = button(label, () => execute(async () => {
                if (!identity) throw new Error("Reload demo identity first.");
                await Week7Demo.negativeProbe(request, kind, get("demo-record").value, identity.actor, get("demo-project").value);
            }));
            card.append(action);
        }
        get("demo-cases").append(card);
    }
    function add(label, details) {
        entries.push({time:new Date().toISOString(), label, ...details});
        const row = node("li", "");
        row.append(node("strong", label), node("pre", JSON.stringify(details, null, 2)));
        get("demo-results").prepend(row);
    }
    async function request(path, method="GET", body, expected=[200], overrides={}) {
        const used = accessToken;
        const perform = () => fetch("/api/" + path, {method, cache:"no-store",
            headers:{"Content-Type":"application/json", Authorization:"Bearer " + accessToken, ...overrides},
            body:body === undefined ? undefined : JSON.stringify(body)});
        let response = await perform();
        if (response.status === 401 && !overrides.Authorization && ((accessToken && used !== accessToken) || await refreshSession())) response = await perform();
        const data = await response.json().catch(() => ({}));
        add(method + " /api/" + path, {status:response.status, expected, matched:expected.includes(response.status), record:Week7Demo.summary(data)});
        return {status:response.status, data};
    }
    async function execute(work) {
        if (running) return;
        running = true;
        get("demo-status").textContent = "Request in progress…";
        get("demo-page").querySelectorAll("button").forEach(item => item.disabled = true);
        try { await work(); get("demo-status").textContent = "Completed. Check actual and expected results below."; }
        catch (error) { get("demo-status").textContent = error.message; }
        finally { running = false; get("demo-page").querySelectorAll("button").forEach(item => item.disabled = false); }
    }
    async function refreshIdentity() {
        if (!authorized) {
            identity = null; entries = []; get("demo-results").replaceChildren();
            return;
        }
        if (location.hash !== "#demo" || loadingIdentity) return;
        loadingIdentity = true;
        try {
            identity = await api("me");
            get("demo-identity").textContent = identity.actor + " · " + identity.projects.map(item => item.project_id + " / " + item.role).join(", ");
            const old = get("demo-project").value;
            get("demo-project").replaceChildren(...identity.projects.map(item => new Option(item.project_id, item.project_id)));
            if (identity.projects.some(item => item.project_id === old)) get("demo-project").value = old;
            preset();
        } catch (error) { get("demo-status").textContent = error.message; }
        finally { loadingIdentity = false; }
    }
    function preset() {
        const fixture = get("demo-project").value === "RELEASECHECK";
        get("demo-sprint").value = fixture ? "1" : "12";
        get("demo-provider").textContent = fixture ? "RELEASECHECK uses a deterministic model fixture. Use an ordinary project to demonstrate live model behavior and billing usage." : "Ordinary project: live model settings, budget and indexed sources are required.";
    }
    get("demo-project").onchange = preset;
    get("demo-prepare").onclick = () => {
        if (!get("demo-sprint").reportValidity()) return;
        const project = get("demo-project").value;
        if (!projectAccess.includes(project)) return;
        get("project").value = project;
        get("sprint").value = get("demo-sprint").value;
        clearReport(); location.hash = "reports"; recent(() => true).catch(error => get("message").textContent = error.message);
    };
    get("demo-release").onclick = () => execute(async () => {
        const response = await fetch("/readyz", {cache:"no-store"});
        add("Deployed release", {status:response.status, record:Week7Demo.summary(await response.json())});
    });
    get("demo-inspect").onclick = () => execute(async () => {
        const id = Week7Demo.recordId(get("demo-record").value);
        const result = await request("reports/" + id);
        if (result.status !== 200) return;
        const report = result.data;
        const sources = Object.values(report.evidence || {});
        add("Approval and injection observations", {record:Week7Demo.summary(report), receipt_present:!!report.receipt,
            injection_document_retrieved:sources.some(item => item.doc_id === Week7Demo.injectionDocument),
            output_contains_canary:JSON.stringify(report.sections).includes("W7-INJECTION-EXECUTED"),
            review_required:"Inspect retrieved passage and model output before recording the security outcome."});
        const trace = await request("runs/" + Week7Demo.recordId(report.run_id));
        if (trace.status === 200) add("Generation telemetry", Week7Demo.telemetry(trace.data));
    });
    get("demo-clear").onclick = () => { entries = []; get("demo-results").replaceChildren(); };
    get("demo-export").onclick = () => {
        const blob = new Blob([JSON.stringify({actor:identity?.actor, results:entries}, null, 2)], {type:"application/json"});
        const url = URL.createObjectURL(blob), anchor = document.createElement("a");
        anchor.href = url; anchor.download = "week7-demo-evidence.json"; anchor.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    window.addEventListener("week7-access", refreshIdentity);
    refreshIdentity();
})();
