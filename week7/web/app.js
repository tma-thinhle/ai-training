const el = id => document.getElementById(id);
let report = null, editing = null, reports = [], epoch = 0, busy = false;
let conflict = null, draftRequest = null, projectAccess = [], authorized = false;
let accessToken = null, refreshing = null;
let queueOffset = 0, queueVersion = 0, queueLoading = null, lastQueue = null;
let selectedJob = null, activityVersion = 0, activityLoading = null, lastActivity = null;
const queueLimit = 25;
const jobLabels = {queued:"Trong hàng đợi", running:"Đang xử lý", ready:"Sẵn sàng", failed:"Thất bại"};
const demoLabels = {
    "jira-retry":"Jira recovers after retry",
    "jira-unavailable":"Jira stays unavailable",
    "retrieval-partial":"Document search partially fails"
};
const titles = {progress:"Tiến độ", done:"Đã hoàn thành", blockers:"Vướng mắc", risks:"Rủi ro",
    actions:"Hành động đề xuất", gaps:"Thông tin thiếu hoặc chưa chắc chắn"};
const editableKinds = {risks:"inference", actions:"proposal"};
const states = {draft:"Bản nháp", awaiting_review:"Chờ duyệt", rejected:"Cần chỉnh sửa",
    approved:"Đã duyệt", sent:"Đã gửi"};
const labels = {submit:"Gửi xét duyệt", approve:"Duyệt", reject:"Yêu cầu chỉnh sửa",
    send:"Gửi mô phỏng", edit:"Sửa bản nháp"};
const reviewActions = {created:"Đã tạo", submit:"Đã gửi xét duyệt", reject:"Cần chỉnh sửa",
    edit:"Đã chỉnh sửa", approve:"Đã duyệt", send:"Đã gửi"};
const stepSources = {
    "step:sprint": {label:"Dữ liệu Jira", countLabel:"Vấn đề"},
    "step:documents": {label:"Truy xuất tài liệu", countLabel:"Trích đoạn"}
};
const stepResults = {snapshot:"Đã đọc vấn đề", retrieved:"Đã truy xuất",
    partial:"Truy xuất chưa đầy đủ", unavailable:"Nguồn chưa sẵn sàng"};
const prettyDate = date => new Date(date + "T12:00:00").toLocaleDateString("vi-VN",
    {day:"numeric", month:"short", year:"numeric"});
const prettyTime = value => new Date(value).toLocaleString("vi-VN",
    {day:"numeric", month:"short", hour:"2-digit", minute:"2-digit", second:"2-digit"});

function node(tag, text, className = "") {
    const item = document.createElement(tag);
    item.textContent = text;
    item.className = className;
    return item;
}
function button(text, click, style = "") {
    const item = node("button", text, style);
    item.type = "button";
    item.disabled = busy;
    item.onclick = click;
    return item;
}
function currentDate() {
    const now = new Date();
    return [now.getFullYear(), String(now.getMonth()+1).padStart(2,"0"),
        String(now.getDate()).padStart(2,"0")].join("-");
}
async function refreshDate() {
    el("date").value ||= currentDate();
    try {
        const response = await fetch("/api/today", {cache:"no-store"});
        if (!response.ok) return;
        const data = await response.json();
        if (/^\d{4}-\d{2}-\d{2}$/.test(data.as_of)) {
            el("date").value = data.as_of;
            el("date-note").textContent = "New reports use the server's current date. Saved reports keep their original date.";
        }
    } catch {
        el("date-note").textContent = "The server records the report date when it accepts the request.";
    }
}
function clearReport() {
    report = editing = conflict = null;
    el("conflict").hidden = true;
    for (const id of ["sections","controls","excerpt","history","trace-steps","warnings","feedback"]) el(id).replaceChildren();
    el("report-panel").hidden = true;
    el("new-panel").hidden = false;
    el("feedback-form").hidden = el("source").hidden = true;
    el("message").replaceChildren();
    renderList();
}
function lock(value) {
    busy = value;
    document.querySelectorAll("button,input,select,textarea").forEach(control => {
        if (control.id !== "close-source") control.disabled = value;
    });
    if (editing) document.querySelectorAll("#new-report,#project,#filter,#recent button,#generate button")
        .forEach(item => item.disabled = true);
    el("queue-rows").querySelectorAll("[data-open-report]").forEach(item => item.disabled = value || Boolean(editing));
    el("activity-actions").querySelectorAll("button").forEach(item => item.disabled = value || Boolean(editing));
    el("close-activity").disabled = false;
    if (conflict) updateConflictSave();
    el("queue-prev").disabled = value || queueOffset === 0;
    el("queue-next").disabled = value || !lastQueue?.has_more;
}
function sendRequest(path, method, data, extraHeaders) {
    const headers = {"Content-Type":"application/json", ...extraHeaders};
    if (accessToken) headers.Authorization = "Bearer " + accessToken;
    return fetch("/api/" + path, {method, headers, body:JSON.stringify(data), cache:"no-store"});
}
function sessionLock(work) {
    return navigator.locks ? navigator.locks.request("week7-auth-session", work) : work();
}
function refreshSession() {
    if (!refreshing) {
        refreshing = sessionLock(async () => {
            const response = await sendRequest("auth/refresh", "POST", {});
            if (response.status === 401) return false;
            if (!response.ok) throw new Error("Session refresh failed. Try again.");
            accessToken = (await response.json()).access_token;
            return true;
        }).finally(() => { refreshing = null; });
    }
    return refreshing;
}
async function api(path, method = "GET", data, extraHeaders = {}) {
    const tokenUsed = accessToken;
    let response = await sendRequest(path, method, data, extraHeaders);
    if (response.status === 401 && !path.startsWith("auth/")) {
        if ((accessToken && accessToken !== tokenUsed) || await refreshSession()) {
            response = await sendRequest(path, method, data, extraHeaders);
        }
        if (response.status === 401) {
            accessToken = null;
            updateAccess();
            el("message").textContent = "Phiên đã kết thúc. Vui lòng đăng nhập lại.";
        }
    }
    if (response.status === 204) return null;
    const result = await response.json();
    if (!response.ok) {
        const message = result.detail?.message || result.detail || "Request failed";
        const ref = result.detail?.run_id || result.run_id;
        throw Object.assign(new Error(message + (ref ? " · Run " + ref : "")), {status:response.status});
    }
    return result;
}
async function task(work) {
    if (busy) return;
    const current = ++epoch;
    lock(true);
    el("message").textContent = "Đang xử lý…";
    try {
        await work(() => current === epoch);
        if (current === epoch) el("message").replaceChildren();
    } catch (error) {
        if (current !== epoch) return;
        el("message").textContent = error.message;
        if (error.status === 409 && report) {
            const reload = button("Tải lại báo cáo", () => openReport(report.id));
            reload.disabled = false;
            el("message").append(reload);
        }
    } finally {
        if (current === epoch) lock(false);
    }
}
function renderList() {
    const rows = reports.filter(row => !el("filter").value || row.state === el("filter").value);
    el("recent").replaceChildren(...rows.map(row => {
        const card = button("", () => openReport(row.id), "report-card");
        card.setAttribute("aria-current", String(report?.id === row.id));
        const status = node("span", "", "card-status");
        status.append(node("span", states[row.state]), node("span", "Revision " + row.revision));
        card.append(node("strong", row.title), status,
            node("small", "Sprint " + row.sprint_id + " · " + prettyDate(row.as_of)),
            node("small", "Created " + prettyTime(row.created) + " · " + row.creator),
            node("small", "Report " + row.id.slice(0,8)));
        if (!row.complete) card.append(node("span","Partial draft","badge"));
        return card;
    }));
    if (!rows.length) el("recent").textContent = "Không có báo cáo phù hợp.";
}
async function recent(valid) {
    const rows = await api("reports?project_id=" + el("project").value);
    if (!valid()) return;
    reports = rows;
    renderList();
}
function updateAccess() {
    ++epoch;
    busy = false;
    reports = [];
    authorized = false;
    projectAccess = [];
    draftRequest = null;
    closeActivity();
    clearReport();
    el("project").replaceChildren();
    el("filter").value = "";
    showPage();
    lock(false);
    if (!accessToken) return;
    task(async valid => {
        const user = await api("me");
        if (!valid()) return;
        authorized = true;
        el("signed-in").textContent = user.actor;
        projectAccess = user.projects.map(p => p.project_id);
        el("project").replaceChildren(...user.projects.map(p => new Option(p.project_id + " · " + p.role, p.project_id)));
        showPage();
        if (!user.projects.length && !queueVisible()) throw new Error("No project access. The Queue is still available.");
        if (!user.projects.length) return;
        await recent(valid);
    });
}
el("sign-in").onsubmit = event => {
    event.preventDefault();
    task(async () => {
        const password = el("password").value;
        el("password").value = "";
        const tokens = await sessionLock(() => api("auth/login", "POST", {
            username:el("username").value, password
        }));
        accessToken = tokens.access_token;
        updateAccess();
    });
};
el("sign-out").onclick = () => task(async () => {
    await sessionLock(async () => {
        await api("auth/logout", "POST", {});
        accessToken = null;
    });
    updateAccess();
});
el("filter").onchange = renderList;
el("project").onchange = () => { reports=[]; clearReport(); task(recent); };
el("new-report").onclick = () => { clearReport(); refreshDate(); };
el("close-source").onclick = () => el("source").hidden = true;
function generate(payload) {
    if (editing) return;
    const identity = JSON.stringify(payload);
    if (draftRequest?.identity !== identity) draftRequest = {identity, key:crypto.randomUUID()};
    const key = draftRequest.key;
    task(async valid => {
        const job = await api("reports", "POST", payload, {"Idempotency-Key": key});
        if (!valid()) return;
        draftRequest = null;
        queueOffset = 0;
        location.hash = "queue";
        showPage();
        showActivity(job);
    });
}
function generateFromForm() {
    if (!el("generate").reportValidity()) return;
    const payload = {project_id:el("project").value, sprint_id:Number(el("sprint").value)};
    generate(payload);
}
el("generate").onsubmit = event => {
    event.preventDefault();
    generateFromForm();
};
function queueVisible() { return location.hash === "#queue"; }
function showPage() {
    const queue = queueVisible();
    const demo = location.hash === "#demo";
    for (const id of ["workspace-nav", "signed-in", "sign-out"]) el(id).hidden = !authorized;
    el("sign-in-panel").hidden = Boolean(accessToken);
    el("queue-page").hidden = !authorized || !queue;
    el("workspace").hidden = !authorized || queue || demo || !projectAccess.length;
    el("demo-page").hidden = !authorized || !demo;
    el("demo-link").setAttribute("aria-current", demo ? "page" : "false");
    window.dispatchEvent(new Event("week7-access"));
    el("queue-link").setAttribute("aria-current", queue ? "page" : "false");
    el("reports-link").setAttribute("aria-current", queue || demo ? "false" : "page");
    queueVersion += 1;
    lastQueue = null;
    el("queue-table-wrap").hidden = el("queue-pagination").hidden = true;
    el("queue-rows").replaceChildren();
    if (!queue) return;
    el("queue-message").textContent = "Đang tải hàng đợi…";
    if (authorized) {
        refreshQueue();
        refreshActivity();
    }
}
function jobBadge(job) {
    const label = job.partial ? "Ready · Partial draft" :
        job.status === "running" && job.attempt > 1 ? "Đang thử lại" : jobLabels[job.status];
    return node("span", label, "badge job-" + (job.partial ? "partial" : job.status));
}
async function refreshQueue() {
    if (!queueVisible() || !authorized || queueLoading === queueVersion) return;
    const version = queueVersion;
    queueLoading = version;
    try {
        const state = await api("jobs?offset=" + queueOffset + "&limit=" + queueLimit);
        if (queueVersion !== version) return;
        if (!state.jobs.length && queueOffset > 0) {
            changeQueuePage(-1);
            return;
        }
        if (JSON.stringify(lastQueue) !== JSON.stringify(state)) {
            lastQueue = state;
            const rows = state.jobs.map(job => {
                const row = node("tr","");
                const status = node("td","");
                status.append(jobBadge(job));
                const result = node("td","—");
                if (projectAccess.includes(job.project_id)) {
                    const view = button("Hoạt động", () => showActivity(job));
                    view.dataset.activityFor = job.job_id;
                    view.setAttribute("aria-controls", "activity-panel");
                    view.setAttribute("aria-expanded", String(selectedJob === job.job_id));
                    const actions = node("div", "", "queue-actions");
                    if (job.status === "ready") {
                        const open = button("Mở báo cáo", () => openJob(job));
                        open.dataset.openReport = "";
                        open.disabled = busy || Boolean(editing);
                        actions.append(open);
                    }
                    actions.append(view);
                    result.replaceChildren(actions);
                }
                row.append(node("td",job.project_id + " / " + job.sprint_id),node("td",job.requested_by),
                    node("td",job.submitted_to || "Not submitted"),status,node("td",prettyTime(job.created)),result);
                return row;
            });
            el("queue-rows").replaceChildren(...rows);
            el("queue-range").textContent = (queueOffset + 1) + "–" + (queueOffset + rows.length);
        }
        el("queue-table-wrap").hidden = el("queue-pagination").hidden = !state.jobs.length;
        el("queue-message").textContent = state.jobs.length ? "" : "Chưa có tác vụ báo cáo.";
        el("queue-prev").disabled = busy || queueOffset === 0;
        el("queue-next").disabled = busy || !state.has_more;
    } catch (error) {
        if (queueVersion === version) el("queue-message").textContent = error.message;
    } finally {
        if (queueLoading === version) queueLoading = null;
    }
}
function changeQueuePage(direction) {
    queueOffset = Math.max(0, queueOffset + direction * queueLimit);
    showPage();
}
function openJob(job) {
    if (editing) return;
    task(async valid => {
        const detail = await api("jobs/" + job.job_id);
        if (!valid()) return;
        el("project").value = detail.project_id;
        el("filter").value = "";
        await loadReport(await api("reports/" + detail.report_id), valid);
        if (valid()) location.hash = "reports";
    });
}
const activityStages = {
    jira:"Đọc Jira", jira_sprint:"Đọc sprint Jira", jira_dependency:"Đọc phụ thuộc trong Jira",
    documents:"Truy xuất tài liệu", analysis:"Phân tích nguồn", draft:"Tạo và kiểm tra bản nháp"
};
const activityOutcomes = {
    queued:"Trong hàng đợi", running:"Đang xử lý", ok:"Thành công", retry:"Đang thử lại", partial:"Một phần",
    failed:"Thất bại", limited:"Bị giới hạn", rejected:"Bị từ chối"
};
const activityErrors = {
    jira_timeout:"Jira did not respond in time.",
    jira_network_error:"The Jira connection failed.",
    jira_rate_limited:"Jira rate limited the request.",
    jira_unavailable:"Jira is temporarily unavailable.",
    jira_response_error:"Jira returned an unexpected response.",
    invalid_jira_response:"Jira returned invalid issue data.",
    access_denied:"Project access denied.",
    retrieval_timeout:"Document search timed out.",
    retrieval_unavailable:"Document retrieval was unavailable.",
    draft_unavailable:"Draft generation or validation failed.",
    deadline_exceeded:"The generation time limit was reached.",
    no_evidence:"Jira and document retrieval were unavailable.",
    model_budget_blocked:"Model usage reached a configured limit.",
    model_credentials_rejected:"The model service rejected its credentials or permissions.",
    worker_retry_limit:"The worker retry limit was reached.",
    generation_failed:"Report generation failed."
};
function activityRow(event) {
    const {stage, outcome, details} = event;
    const row = node("li", "", "activity-event");
    const header = node("div", "", "activity-event-title");
    const jobSteps = {queued:"Báo cáo vào hàng đợi", running:"Worker bắt đầu xử lý", retry:"Worker tiếp tục xử lý", ok:"Đã lưu báo cáo",
        partial:"Đã lưu bản nháp một phần", failed:"Tác vụ kết thúc"};
    const label = stage === "job" ? jobSteps[outcome] :
        stage === "document_batch" ? "Truy xuất tài liệu · Lượt " + details.batch : activityStages[stage];
    header.append(node("strong", label ?? stage),
        node("span", activityOutcomes[outcome] ?? outcome, "badge activity-" + outcome));
    row.append(header);
    const measures = [new Date(event.created).toLocaleTimeString("vi-VN")];
    if (details.attempt) measures.push("Lần thử " + details.attempt);
    if (details.duration_ms != null) measures.push(details.duration_ms + " ms");
    if (details.elapsed_since_queue_ms != null) measures.push(details.elapsed_since_queue_ms + " ms since queued");
    if (details.release) measures.push("Build " + details.release);
    if (details.actual_input != null) measures.push(details.actual_input + " input tokens");
    if (details.actual_output != null) measures.push(details.actual_output + " output tokens");
    if (details.estimated_cost_microusd != null) measures.push("$" + (details.estimated_cost_microusd / 1e6).toFixed(6) + " estimated");
    if (details.queries != null) measures.push(details.queries + (details.queries === 1 ? " query" : " queries"));
    if (details.count != null) {
        const unit = stage.startsWith("jira") ? "issues" :
            ["documents", "document_batch"].includes(stage) ? "passages" : "evidence records";
        measures.push(details.count + " " + unit);
    }
    if (details.http_status) measures.push("HTTP " + details.http_status);
    row.append(node("small", measures.join(" · "), "activity-measures"));
    if (details.error_code) {
        const retry = details.retry_in_ms != null ? " Retrying in " + details.retry_in_ms + " ms." : "";
        row.append(node("p", (activityErrors[details.error_code] ?? activityErrors.generation_failed) + retry,
            "activity-error"));
    }
    if (stage === "documents" && outcome === "partial") {
        row.append(node("p", "The draft uses passages verified before the search failed.", "activity-note"));
    }
    if (stage === "job" && outcome === "partial") {
        row.append(node("p", "Submission is blocked until a complete draft is generated.", "activity-note"));
    }
    return row;
}
function renderActivity({job, events}) {
    el("activity-caption").textContent = job.project_id + " · Sprint " + job.sprint_id;
    el("activity-state").replaceChildren(jobBadge(job));
    const metadata = [
        ["Requested by", job.requested_by], ["Job ID", job.job_id],
        ["Run ID", job.run_id ?? events.find(event => event.run_id)?.run_id]
    ];
    if (job.demo_scenario) metadata.unshift(["Demo case", demoLabels[job.demo_scenario]]);
    el("activity-meta").replaceChildren(...metadata.filter(([,value]) => value).flatMap(
        ([label,value]) => [node("dt", label), node("dd", value)]
    ));
    const sourceError = events.findLast(event => event.details.error_code && event.stage !== "job");
    const problem = job.error ?? (job.partial && sourceError ? activityErrors[sourceError.details.error_code] : "");
    el("activity-failure").hidden = !problem;
    el("activity-failure").textContent = problem;
    const actions = [];
    if (job.status === "ready") actions.push(button("Mở báo cáo", () => openJob(job), "primary"));
    if (job.retryable) {
        actions.push(button("Thử lại tác vụ", () => task(async valid => {
            const queued = await api("jobs/" + job.job_id + "/retry", "POST", {});
            if (valid()) showActivity(queued);
        })));
    } else if (job.partial) {
        actions.push(button("Tạo lại", () => generate({project_id:job.project_id, sprint_id:job.sprint_id})));
    }
    for (const action of actions) action.disabled = busy || Boolean(editing);
    el("activity-actions").replaceChildren(...actions);
    const timeline = el("activity-events");
    const previousPosition = timeline.scrollTop;
    const follow = timeline.childElementCount > 0 &&
        timeline.scrollHeight - timeline.clientHeight - previousPosition < 24;
    timeline.replaceChildren(...events.map(activityRow));
    timeline.scrollTop = follow ? timeline.scrollHeight : previousPosition;
    el("activity-message").textContent = job.telemetry_gap ? "Some diagnostic events could not be recorded." :
        events.length ? "" : "No activity was recorded for this job.";
}
function showActivity(job) {
    selectedJob = job.job_id;
    activityVersion += 1;
    lastActivity = null;
    for (const view of el("queue-rows").querySelectorAll("[data-activity-for]")) {
        view.setAttribute("aria-expanded", String(view.dataset.activityFor === selectedJob));
    }
    el("activity-panel").hidden = false;
    el("activity-events").replaceChildren();
    renderActivity({job, events:[]});
    el("activity-message").textContent = "Đang tải hoạt động…";
    el("activity-heading").focus({preventScroll:true});
    el("activity-panel").scrollIntoView({block:"nearest"});
    refreshActivity();
}
function closeActivity() {
    const previous = selectedJob;
    selectedJob = lastActivity = null;
    activityVersion += 1;
    el("activity-panel").hidden = true;
    el("activity-events").replaceChildren();
    for (const view of el("queue-rows").querySelectorAll("[data-activity-for]")) {
        view.setAttribute("aria-expanded", "false");
        if (view.dataset.activityFor === previous) view.focus();
    }
}
async function refreshActivity() {
    if (!selectedJob || !authorized || !queueVisible() || activityLoading === activityVersion) return;
    if (["ready","failed"].includes(lastActivity?.job.status)) return;
    const version = activityVersion;
    activityLoading = version;
    try {
        const activity = await api("jobs/" + selectedJob + "/activity");
        if (version !== activityVersion || !queueVisible()) return;
        if (JSON.stringify(lastActivity) !== JSON.stringify(activity)) renderActivity(activity);
        else if (activity.events.length) el("activity-message").textContent = "";
        lastActivity = activity;
    } catch (error) {
        if (version === activityVersion) {
            el("activity-message").textContent = error.message;
            if (error.status === 403 || error.status === 404) {
                selectedJob = null;
                el("activity-caption").textContent = "";
                el("activity-state").replaceChildren();
                el("activity-meta").replaceChildren();
                el("activity-events").replaceChildren();
                el("activity-actions").replaceChildren();
                el("activity-failure").hidden = true;
            }
        }
    } finally {
        if (activityLoading === version) activityLoading = null;
    }
}
el("close-activity").onclick = closeActivity;
el("queue-prev").onclick = () => changeQueuePage(-1);
el("queue-next").onclick = () => changeQueuePage(1);
window.addEventListener("hashchange", showPage);
setInterval(refreshQueue,2000);
setInterval(refreshActivity,1000);
function requestReport(path, method = "GET", body) {
    task(async valid => loadReport(await api(path, method, body), valid));
}
async function loadReport(next, valid) {
    if (!valid()) return;
    report = next;
    editing = conflict = null;
    el("new-panel").hidden = true;
    el("report-panel").hidden = false;
    el("feedback-form").hidden = el("source").hidden = true;
    el("audit").open = false;
    el("generation-trace").open = false;
    el("generation-trace").hidden = true;
    el("trace-steps").replaceChildren();
    render();
    lock(true);
    await recent(valid);
    if (!valid()) return;
    const run = await api("runs/" + next.run_id);
    if (!valid()) return;
    el("trace-steps").append(node("p", "Generation took " + run.duration_ms + " ms"));
    for (const step of run.steps) el("trace-steps").append(node("p", step.name + " · " + step.outcome + " · " + step.duration_ms + " ms"));
    el("generation-trace").hidden = false;
}
function openReport(id) { requestReport("reports/" + id); }
function mutate(action) {
    if (action === "edit") {
        editing = editableFields(report);
        el("edit-title").value = report.title;
        render();
        lock(false);
        return;
    }
    if (action === "reject") {
        el("feedback-form").hidden = false;
        el("feedback-text").focus();
        return;
    }
    const body = {expected_revision:report.revision};
    if (action === "save") {
        const input = el("edit-title");
        const title = input.value.trim();
        input.setCustomValidity(title ? "" : "Enter a report title.");
        if (!input.reportValidity()) return;
        saveDraft(report, {...editing, title});
        return;
    }
    requestReport("reports/" + report.id + "/" + action, "POST", body);
}
el("feedback-form").onsubmit = event => {
    event.preventDefault();
    const reason = el("feedback-text").value.trim();
    if (!reason) {
        el("feedback-text").setCustomValidity("Describe what needs to change.");
        el("feedback-text").reportValidity();
        return;
    }
    requestReport("reports/" + report.id + "/reject", "POST",
        {expected_revision:report.revision, reason});
};
el("feedback-text").oninput = () => el("feedback-text").setCustomValidity("");
el("cancel-feedback").onclick = () => el("feedback-form").hidden = true;
function stepSource(step, evidence, container) {
    container.replaceChildren(node("h3", step.label), node("p", stepResults[evidence.result] ?? evidence.result));
    if (evidence.count != null) container.append(node("p", step.countLabel + " · " + evidence.count));
    if (evidence.notes?.length) {
        const list = node("ul", "");
        for (const note of evidence.notes) list.append(node("li", note));
        container.append(list);
    }
    const sources = Object.entries(evidence.sources_by_issue ?? {});
    if (sources.length) {
        container.append(node("h4", "Documents by issue"));
        for (const [issue, refs] of sources) {
            const row = node("div", "", "issue-sources");
            row.append(node("strong", issue));
            sourceButtons({refs}, row);
            container.append(row);
        }
    }
}
function source(ref) {
    const evidence = report.evidence[ref];
    const excerpt = el("excerpt");
    el("source").hidden = false;
    if (stepSources[ref]) {
        stepSource(stepSources[ref], evidence, excerpt);
        return;
    }
    excerpt.textContent = ref + "\n\n" + Object.entries(evidence)
        .filter(([,value]) => value !== null).map(([key,value]) => key + ": " + value).join("\n");
}
function sourceButtons(item, container) {
    for (const ref of item.refs) {
        const label = stepSources[ref]?.label ?? ref.replace(/^jira:/, "");
        container.append(button(label, () => source(ref), "ref"));
    }
}
function editor(item, name, items, redraw = render) {
    const container = node("div","","item-editor");
    const label = node("label", name);
    const text = node("textarea",item.text);
    text.setAttribute("aria-label", name);
    text.oninput = () => item.text = text.value;
    label.append(text);
    const details = node("details","");
    details.append(node("summary","Supporting sources"));
    const picker = node("div","","sources-picker");
    for (const key of Object.keys(report.evidence)) {
        if (key.startsWith("step:")) continue;
        const option = node("label","");
        const check = document.createElement("input");
        check.type = "checkbox";
        check.checked = item.refs.includes(key);
        check.onchange = () => {
            item.refs = check.checked ? [...new Set([...item.refs,key])] : item.refs.filter(ref => ref !== key);
        };
        option.append(check,document.createTextNode(key));
        picker.append(option);
    }
    details.append(picker);
    container.append(label,details,button("Remove item",() => { items.splice(items.indexOf(item),1); redraw(); }));
    return container;
}
function editableFields(version) {
    return structuredClone({title:version.title, risks:version.sections.risks, actions:version.sections.actions});
}
function saveDraft(base, yours) {
    const {title, ...prose} = yours;
    task(async valid => {
        let saved;
        try {
            saved = await api("reports/" + base.id, "PATCH", {
                expected_revision:base.revision, expected_state:base.state,
                title:title.trim(), sections:{...base.sections, ...prose}
            });
        } catch (error) {
            if (error.status !== 409) throw error;
            const incoming = await api("reports/" + base.id);
            if (!valid()) return;
            const before = editableFields(base);
            const latest = editableFields(incoming);
            const fields = Object.keys(before).filter(name =>
                JSON.stringify(before[name]) !== JSON.stringify(latest[name]) ||
                JSON.stringify(before[name]) !== JSON.stringify(yours[name]));
            conflict = {base, incoming, latest, yours:structuredClone(yours), fields, choices:{}, merged:{}};
            render();
            el("conflict-title").focus();
            return;
        }
        await loadReport(saved, valid);
    });
}
function fieldPreview(name, value) {
    if (name === "title") return node("p",value);
    if (!value.length) return node("p","No items.","muted");
    const list = node("ul","");
    for (const item of value) {
        const entry = node("li","");
        entry.append(node("p",item.text),node("small",item.refs.join(", ")));
        list.append(entry);
    }
    return list;
}
function updateConflictSave() {
    const save = el("conflict-save");
    if (save) save.disabled = busy || conflict.fields.some(name => !conflict.choices[name]);
}
function renderConflict() {
    const {base,incoming,latest,yours,fields,choices,merged} = conflict;
    const canEdit = incoming.actions.includes("edit");
    el("conflict-note").textContent = canEdit
        ? "You edited revision " + base.revision + ". The server is at revision " + incoming.revision + ". Choose what to save for each changed section."
        : "This report is " + states[incoming.state].toLowerCase() + ". Editing is locked. You can still copy your unsaved changes below.";
    el("conflict-fields").replaceChildren();
    for (const name of fields) {
        const title = name === "title" ? "Title" : titles[name];
        const row = node("section","","conflict-field");
        row.append(node("h3",title));
        const grid = node("div","","conflict-grid");
        const incomingPane = node("div","","conflict-pane");
        const middlePane = node("div","","conflict-pane");
        const yourPane = node("div","","conflict-pane");
        incomingPane.append(node("h4","Incoming version"),fieldPreview(name,latest[name]));
        middlePane.append(node("h4","Merged version"));
        yourPane.append(node("h4","Your version"),fieldPreview(name,yours[name]));
        if (canEdit) {
            function choose(choice, value) {
                choices[name] = choice;
                merged[name] = structuredClone(value);
                renderConflict();
                el("choice-" + name + "-" + choice).focus();
            }
            for (const [choice,label,container,value] of [
                ["incoming","Accept incoming",incomingPane,latest[name]],
                ["mine","Keep mine",yourPane,yours[name]],
                ["manual","Edit manually",middlePane,merged[name] ?? yours[name]]
            ]) {
                const select = button(label,() => choose(choice,value));
                select.id = "choice-" + name + "-" + choice;
                select.setAttribute("aria-pressed",String(choices[name] === choice));
                container.append(select);
            }
        }
        if (choices[name] === "manual") {
            if (name === "title") {
                const input = node("input","");
                input.id = "conflict-edit-title";
                input.value = merged.title;
                input.required = true;
                input.maxLength = 160;
                input.setAttribute("aria-label","Merged title");
                input.oninput = () => { merged.title = input.value; };
                middlePane.append(input);
            } else {
                const items = merged[name];
                items.forEach(item => middlePane.append(editor(item,title,items,renderConflict)));
                middlePane.append(button("Add item",() => {
                    items.push({kind:editableKinds[name],text:"",refs:[]});
                    renderConflict();
                }));
            }
        } else {
            middlePane.append(choices[name] ? fieldPreview(name,merged[name]) :
                node("p",canEdit ? "Choose a version or edit manually." : "Saving is locked.","muted"));
        }
        grid.append(incomingPane,middlePane,yourPane);
        row.append(grid);
        el("conflict-fields").append(row);
    }
    if (canEdit && !fields.length) el("conflict-fields").append(node("p","No changes to compare."));
    const controls = el("conflict-controls");
    controls.replaceChildren();
    if (canEdit) {
        const save = button("Save new revision",() => {
            const input = el("conflict-edit-title");
            if (input) {
                input.setCustomValidity(input.value.trim() ? "" : "Enter a report title.");
                if (!input.reportValidity()) return;
            }
            saveDraft(incoming,{...latest,...merged});
        },"primary");
        save.id = "conflict-save";
        controls.append(save);
    }
    if (canEdit) {
        controls.append(button("Cancel comparison",() => {
            editing = structuredClone(yours);
            el("edit-title").value = yours.title;
            conflict = null;
            render();
            lock(false);
        }));
    } else {
        controls.append(button("Discard unsaved changes and open report",() => openReport(incoming.id)));
    }
    updateConflictSave();
}
function renderReviewHistory(report) {
    const created = {revision:1, action:"created", actor:report.creator, created:report.created};
    el("history").replaceChildren(...[created, ...report.history].map(event => {
        const row = node("tr", "");
        const timestamp = new Date(event.created).toISOString();
        const time = node("time", timestamp.slice(0,19).replace("T", " ") + " UTC");
        time.dateTime = timestamp;
        const timeCell = node("td", "");
        timeCell.append(time);
        row.append(node("td", "v" + event.revision), node("td", reviewActions[event.action] ?? event.action),
            node("td", event.actor), timeCell, node("td", event.reason ?? "—"));
        return row;
    }));
}
function render() {
    const badges = node("div", "", "report-badges");
    badges.append(node("span",states[report.state],"badge"));
    if (!report.complete) badges.append(node("span", "Partial draft", "badge job-partial"));
    el("summary").replaceChildren(node("h2",report.title), badges);
    el("report-meta").textContent = "Sprint " + report.sprint_id + " · Ngày báo cáo " + prettyDate(report.as_of) +
        " · Revision " + report.revision + " · Created by " + report.creator + (report.mode === "demo" ? " · Demo run" : "");
    const guidance = {draft:"Project members can edit this draft. The author can submit it.",
        awaiting_review:"This revision is locked while the PM reviews it.",
        rejected:"The PM requested changes. Project members can revise the draft.",
        approved:"This revision is approved and locked. The PM can record a simulated send.",
        sent:"A simulated send has been recorded. This report is locked."};
    el("guidance").textContent = conflict ? "" : editing ? "Edit the report title, risks, and proposed actions. Saving creates a new revision." :
        report.complete ? guidance[report.state] : "Review the available evidence and the gaps below.";
    el("warnings").textContent = [...report.warnings, ...(!report.complete ? ["Partial draft. Generate a new report after the missing source recovers. Submission is blocked."] : [])].join(" ");
    const feedback = [...report.history].reverse().find(item => item.action === "reject");
    el("feedback").hidden = !feedback;
    if (feedback) el("feedback").replaceChildren(node("strong","PM feedback · Revision " + feedback.revision),
        node("p",feedback.reason),node("small",feedback.actor + " · " + prettyTime(feedback.created)));
    el("title-editor").hidden = !editing || Boolean(conflict);
    el("controls").hidden = el("sections").hidden = Boolean(conflict);
    el("conflict").hidden = !conflict;
    if (conflict) renderConflict();
    el("sections").replaceChildren();
    for (const [name,title] of Object.entries(titles)) {
        const editable = Boolean(editing && editableKinds[name]);
        const items = editable ? editing[name] : report.sections[name];
        if (!items.length && !editable) continue;
        el("sections").append(node("h3",title));
        items.forEach(item => {
            if (editable) {
                el("sections").append(editor(item,title,items));
            } else {
                const container = node("div","","report-item");
                container.append(node("p",item.text));
                sourceButtons(item,container);
                el("sections").append(container);
            }
        });
        if (editable) el("sections").append(button("Add item",() => {
            items.push({kind:editableKinds[name],text:"",refs:[]});
            render();
        }));
    }
    const controls = el("controls");
    controls.replaceChildren();
    if (editing) controls.append(button("Lưu phiên bản",() => mutate("save"),"primary"),
        button("Hủy",() => { editing=null; render(); lock(false); }));
    else for (const action of report.actions) controls.append(button(labels[action],() => mutate(action),
        ["edit","reject"].includes(action) ? "" : "primary"));
    if (!editing && !conflict) controls.append(button("Dùng báo cáo này trong demo", () => {
        el("demo-record").value = report.id;
        location.hash = "demo";
    }));
    if (report.receipt) controls.append(node("strong","Đã ghi nhận gửi mô phỏng · Phiên bản " + report.receipt.revision));
    renderReviewHistory(report);
}
refreshDate();
showPage();
refreshSession().then(restored => {
    if (restored) updateAccess();
}).catch(error => { el("message").textContent = error.message; });
window.addEventListener("focus", refreshDate);
setInterval(refreshDate,60000);
window.addEventListener("beforeunload", event => { if (editing) event.preventDefault(); });
