const el = id => document.getElementById(id);
let report, editing, epoch = 0, busy = false;
const titles = {progress:"Progress", done:"Done", blockers:"Blockers", risks:"Risks",
    actions:"Proposed actions", gaps:"Missing or uncertain information"};
const labels = {submit:"Submit for review", approve:"Approve", reject:"Reject",
    send:"Simulate send", edit:"Edit draft"};

async function refreshDate() {
    const today = await api("today");
    el("date").value = today.as_of;
    el("date-note").textContent = "Overdue is calculated as of today (server local date). The date updates automatically.";
}
refreshDate().catch(() => { el("date-note").textContent = "Current date unavailable. Retry generating to refresh."; });
setInterval(() => refreshDate().catch(() => {}), 60000);
window.addEventListener("focus", () => refreshDate().catch(() => {}));

function node(tag, text, className = "") {
    const item = document.createElement(tag);
    item.textContent = text;
    item.className = className;
    return item;
}
function button(text, click, style) {
    const item = node("button", text, style);
    item.type = "button";
    item.disabled = busy;
    item.onclick = click;
    return item;
}
function clearReport() {
    report = editing = null;
    for (const id of ["sections","controls","excerpt","recent","history","warnings"]) el(id).replaceChildren();
    el("summary").textContent = "Generate a draft or open a recent report.";
    el("audit").hidden = el("source").hidden = true;
    el("message").textContent = "";
}
function clearAccess() {
    epoch++;
    clearReport();
    el("project").replaceChildren();
    el("workspace").hidden = true;
    lock(false);
}
function lock(value) {
    busy = value;
    document.querySelectorAll("button, input, select, textarea").forEach(control => {
        if (control.id !== "authorize" && control.id !== "actor") control.disabled = value;
    });
    if (editing) document.querySelectorAll("#generate button, #generate select, #recent button").forEach(b => b.disabled = true);
}
async function api(path, method = "GET", data) {
    const headers = {"Content-Type":"application/json"};
    if (el("authorize").checked) headers["X-Demo-User"] = el("actor").value;
    const response = await fetch("/api/" + path, {method, headers, body:JSON.stringify(data)});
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
    el("message").textContent = "Working…";
    try {
        await work(() => current === epoch);
        if (current === epoch) el("message").textContent = "";
    } catch (error) {
        if (current !== epoch) return;
        el("message").textContent = error.message;
        if (error.status === 409 && report) el("message").append(button("Reload", () => openReport(report.id)));
    } finally {
        if (current === epoch) lock(false);
    }
}
async function recent(valid) {
    const rows = await api("reports?project_id=" + el("project").value);
    if (!valid()) return;
    el("recent").replaceChildren(...rows.map(row => button(
        "Sprint " + row.sprint_id + " · " + row.state.replace("_"," ") + " · v" + row.revision +
        " · " + new Date(row.updated).toLocaleTimeString(), () => openReport(row.id))));
    if (!rows.length) el("recent").textContent = "No reports yet.";
}
function updateAccess() {
    clearAccess();
    if (!el("authorize").checked) return;
    task(async valid => {
        const user = await api("me");
        if (!valid()) return;
        if (!user.projects.length) throw new Error("No project access.");
        el("project").replaceChildren(...user.projects.map(p => new Option(p.project_id + " · " + p.role, p.project_id)));
        await recent(valid);
        if (valid()) el("workspace").hidden = false;
    });
}
el("authorize").checked = false;
el("authorize").onchange = updateAccess;
el("actor").onchange = updateAccess;
el("project").onchange = () => { clearReport(); task(recent); };
el("generate").onsubmit = event => {
    event.preventDefault();
    if (editing) return;
    requestReport("reports", "POST", {project_id:el("project").value, sprint_id:Number(el("sprint").value)});
};
function requestReport(path, method, body) {
    task(async valid => {
        if (path === "reports" && method === "POST") await refreshDate();
        const next = await api(path, method, body);
        if (!valid()) return;
        report = next;
        editing = null;
        el("source").hidden = true;
        el("audit").open = false;
        render();
        lock(true);
        await recent(valid);
        if (!valid()) return;
        const run = await api("runs/" + report.run_id);
        if (!valid()) return;
        el("history").append(node("p", run.mode + " · " + run.duration_ms + " ms · " + run.run_id));
        for (const step of run.steps) el("history").append(node("p",step.name + " · " + step.outcome + " · " + step.duration_ms + " ms"));
    });
}
function openReport(id) { requestReport("reports/" + id, "GET"); }
function mutate(action) {
    const body = {expected_revision:report.revision};
    if (action === "edit") {
        editing = structuredClone(report.sections);
        render();
        lock(false);
        return;
    }
    if (action === "save") {
        body.expected_state = report.state;
        body.sections = editing;
        requestReport("reports/" + report.id, "PATCH", body);
        return;
    }
    if (action === "reject") {
        body.reason = prompt("Reason for rejection")?.trim();
        if (!body.reason) return;
    }
    requestReport("reports/" + report.id + "/" + action, "POST", body);
}
function source(ref) {
    el("source").hidden = false;
    el("excerpt").textContent = ref + "\n\n" + Object.entries(report.evidence[ref])
        .filter(([,value]) => value !== null).map(([key,value]) => key + ": " + value).join("\n");
    if (matchMedia("(max-width:800px)").matches) el("source").scrollIntoView();
}
function editor(item, name) {
    const text = node("textarea",item.text);
    text.setAttribute("aria-label",name);
    text.oninput = () => item.text = text.value;
    const refs = node("select","");
    refs.multiple = true;
    refs.setAttribute("aria-label","Supporting sources");
    for (const key of Object.keys(report.evidence)) {
        if (!key.startsWith("step:")) refs.add(new Option(key,key,false,item.refs.includes(key)));
    }
    refs.onchange = () => item.refs = Array.from(refs.selectedOptions,o => o.value);
    el("sections").append(text, node("small","Supporting sources"), refs);
}
function render() {
    el("summary").replaceChildren(node("strong",report.project_id + " · Sprint " + report.sprint_id),
        node("small","As of " + report.as_of + " · v" + report.revision + " · " + report.mode),
        node("span",report.state.replace("_"," "),"badge"));
    el("warnings").textContent = report.warnings.join(". ") + (report.complete ? "" : ". Partial draft. Regenerate before review.");
    el("sections").replaceChildren();
    for (const [name,title] of Object.entries(titles)) {
        const items = (editing || report.sections)[name];
        const editable = editing && ["risks","actions"].includes(name);
        if (!items.length && !editable) continue;
        el("sections").append(node("h3",title));
        for (const item of items) {
            if (editable) editor(item,title);
            else {
                el("sections").append(node("p",item.text),node("small",item.kind + " "));
                for (const ref of item.refs) el("sections").append(button(ref.replace("jira:",""),() => source(ref),"ref"));
            }
        }
        if (editable) el("sections").append(button("Add " + (name==="risks"?"risk":"action"),() => {
            items.push({kind:name==="risks"?"inference":"proposal",text:"",refs:[]});
            render();
        }));
    }
    const controls = el("controls");
    controls.replaceChildren();
    if (editing) controls.append(button("Save revision",() => mutate("save"),"primary"),
        button("Cancel",() => { editing=null; render(); lock(false); }));
    else for (const action of report.actions) controls.append(button(labels[action],() => mutate(action),
        ["edit","reject"].includes(action)?"":"primary"));
    if (report.receipt) controls.append(node("strong","Simulated send recorded · v" + report.receipt.revision));
    else if (!report.actions.length) controls.append(node("small",report.complete?"PM review required.":"Review unavailable."));
    el("audit").hidden = false;
    el("history").replaceChildren(...report.history.map(item => node("p",item.actor + " · " + item.action + " · v" + item.revision + " · " + new Date(item.created).toLocaleString() + (item.reason?" · "+item.reason:""))));
}
