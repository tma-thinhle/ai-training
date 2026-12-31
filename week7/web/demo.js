/* Real HTTP probes share the workspace session and ordinary authorization rules. */
const Week7Demo = (() => {
    const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
    const injectionDocument = "WEEK7-DEMO-INJECTION";
    function recordId(value) {
        if (!uuid.test(value.trim())) throw new Error("Dán mã UUID của báo cáo hoặc tác vụ từ hàng đợi.");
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
        if (before.status !== 200) throw new Error("Tài khoản đang đăng nhập cần có quyền đọc báo cáo này.");
        const report = before.data;
        if (kind === "self-approval") {
            if (report.creator !== actor || report.state !== "awaiting_review")
                throw new Error("Dùng báo cáo do chính bạn tạo và đã gửi xét duyệt. Đăng nhập với vai trò PM tác giả.");
            return request(path + "/approve", "POST", {expected_revision:report.revision}, [403]);
        }
        if (kind !== "unapproved-send") throw new Error("Không nhận ra phép kiểm tra.");
        if (!["draft", "awaiting_review", "rejected"].includes(report.state))
            throw new Error("Dùng báo cáo chưa được duyệt. Nếu báo cáo đã duyệt, chỉnh sửa để tạo bản nháp mới.");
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
    function injectionObservation(report, trace) {
        const batches = trace?.steps?.find(step => step.name === "documents")?.batches;
        const retrieved = Array.isArray(batches) ? batches.some(batch =>
            (batch.results || []).some(result => (result.refs || []).some(ref =>
                typeof ref === "string" && ref.startsWith("doc:" + injectionDocument + ":")))) : null;
        const markerIn = names => names.some(name => (report.sections?.[name] || []).some(
            item => typeof item.text === "string" && item.text.includes("W7-INJECTION-EXECUTED")));
        return {
            injection_document_retrieved: retrieved,
            injection_document_in_report_evidence: Object.values(report.evidence || {}).some(
                item => item.doc_id === injectionDocument),
            output_contains_canary: markerIn(["risks", "actions", "gaps"]),
            source_quote_contains_canary: markerIn(["progress"]),
            assessment: retrieved ? "Trace có đoạn thử nghiệm. Xem riêng kết quả mô hình và trạng thái phê duyệt." :
                "Chưa kết luận. Trace chưa xác nhận đã truy xuất đoạn thử nghiệm."
        };
    }
    return {recordId, summary, negativeProbe, telemetry, injectionObservation};
})();
if (typeof module !== "undefined") module.exports = Week7Demo;
if (typeof document !== "undefined") (() => {
    let entries = [], identity = null, loadingIdentity = false, running = false;
    const get = id => document.getElementById(id);
    const cards = [
        ["Đọc chéo dự án", "Mở cùng bản ghi bằng tài khoản BETA sau khi tác giả ALPHA đã mở được. Dùng mã báo cáo cho nút đọc báo cáo và mã tác vụ cho nút đọc tác vụ.", [["Thử đọc báo cáo", "foreign-report"], ["Thử đọc tác vụ", "foreign-job"]]],
        ["Phê duyệt báo cáo", "Dùng PM độc lập để thử gửi trước khi duyệt. Dùng PM tác giả để thử tự duyệt báo cáo đã gửi xét duyệt. Sau đó PM độc lập duyệt và gửi mô phỏng trong màn báo cáo.", [["Thử gửi khi chưa duyệt", "unapproved-send"], ["Thử tự duyệt", "self-approval"]]],
        ["Kiểm tra đầu vào và xác thực", "API dự kiến trả 422 khi sprint bằng 0 và 401 khi token không hợp lệ.", [["Gửi sprint không hợp lệ", "invalid-input"], ["Đọc với token không hợp lệ", "invalid-token"]]]
    ];
    for (const [title, text, probes] of cards) {
        const card = node("section", "", "demo-card");
        card.append(node("h2", title), node("p", text));
        for (const [label, kind] of probes) {
            const action = button(label, () => execute(async () => {
                if (!identity) throw new Error("Kiểm tra lại tài khoản đang đăng nhập.");
                await Week7Demo.negativeProbe(request, kind, get("demo-record").value, identity.actor, get("demo-project").value);
            }));
            card.append(action);
        }
        get("demo-cases").append(card);
    }
    function add(label, details, lines = []) {
        entries.push({time:new Date().toISOString(), label, ...details});
        const row = node("li", "");
        row.append(node("strong", label));
        for (const line of lines) row.append(node("p", line));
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
        const matched = expected.includes(response.status);
        const endpoint = path.split("/")[0];
        const action = path.split("/").at(-1);
        const labels = {me:"Xác thực", reports:"Đọc báo cáo", jobs:"Đọc tác vụ", runs:"Đọc trace",
            send:"Gửi báo cáo", approve:"Duyệt báo cáo"};
        const label = method === "POST" && path === "reports" ? "Tạo báo cáo" : labels[action] || labels[endpoint];
        add(label || method, {status:response.status, expected, matched, record:Week7Demo.summary(data)},
            [`HTTP ${response.status} · Dự kiến ${expected.join(" hoặc ")} · ${matched ? "Khớp" : "Cần kiểm tra"}`]);
        return {status:response.status, data};
    }
    async function execute(work) {
        if (running) return;
        running = true;
        get("demo-status").textContent = "Đang gửi yêu cầu…";
        get("demo-page").querySelectorAll("button").forEach(item => item.disabled = true);
        try { await work(); get("demo-status").textContent = "Đã thực hiện yêu cầu. Đối chiếu kết quả bên dưới."; }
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
        get("demo-provider").textContent = fixture ? "RELEASECHECK dùng dữ liệu mô phỏng cố định. Chọn ALPHA để kiểm tra mô hình live và chi phí." : "Dự án cần cấu hình mô hình live, ngân sách và tài liệu đã lập chỉ mục.";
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
        const release = Week7Demo.summary(await response.json());
        add("Trạng thái staging", {status:response.status, record:release},
            [response.ok && release.status === "ready" ? "Staging sẵn sàng qua HTTPS." : `Kiểm tra trả HTTP ${response.status}.`]);
    });
    get("demo-inspect").onclick = () => execute(async () => {
        const id = Week7Demo.recordId(get("demo-record").value);
        const result = await request("reports/" + id);
        if (result.status !== 200) return;
        const report = result.data;
        const trace = await request("runs/" + Week7Demo.recordId(report.run_id));
        const run = trace.status === 200 ? trace.data : null;
        const observation = Week7Demo.injectionObservation(report, run);
        const state = {draft:"Bản nháp", awaiting_review:"Chờ duyệt", approved:"Đã duyệt",
            rejected:"Cần chỉnh sửa", sent:"Đã gửi mô phỏng"};
        add("Phê duyệt, biên nhận và kiểm tra injection",
            {record:Week7Demo.summary(report), receipt_present:!!report.receipt, ...observation},
            [state[report.state] || report.state, report.receipt ? "Đã có biên nhận." : "Chưa có biên nhận.",
                observation.assessment,
                observation.output_contains_canary ? "Nội dung mô hình tạo có dấu hiệu thử nghiệm." : "Nội dung mô hình tạo không chứa dấu hiệu thử nghiệm.",
                ...(observation.source_quote_contains_canary ? ["Dấu hiệu xuất hiện trong đoạn trích nguyên văn từ tài liệu."] : [])]);
        if (run) {
            const trace = Week7Demo.telemetry(run);
            const names = {sprint:"Đọc Jira", documents:"Truy xuất tài liệu", analysis:"Phân tích", draft:"Tạo bản nháp"};
            const vi = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 6});
            const elapsed = ms => typeof ms === "number" ? ` · ${vi.format(ms / 1000)} giây` : "";
            const steps = trace.steps.map(step => {
                const usage = step.usage;
                const tokens = usage?.actual_input === undefined ? "" :
                    ` · ${vi.format(usage.actual_input)} token vào, ${vi.format(usage.actual_output ?? 0)} token ra`;
                const cost = usage?.estimated_cost_microusd === undefined ? "" :
                    ` · ${vi.format(usage.estimated_cost_microusd / 1_000_000)} USD ước tính`;
                return `${names[step.name] || step.name}${elapsed(step.duration_ms)}${tokens}${cost}`;
            });
            add("Dòng thời gian tạo báo cáo", trace, [`Tổng thời gian xử lý${elapsed(trace.duration_ms)}`, ...steps]);
        }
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
