import { readSession, request, saveSession, showError } from "./session.js";

const signup = document.body.dataset.page === "signup";
const form = document.querySelector("#auth-form");
const submit = document.querySelector("#submit-auth");
const error = document.querySelector("#form-error");
const project = document.querySelector("#project");
let busy = false;

if (readSession()) location.replace("/ask");

async function loadProjects() {
    try {
        const projects = await request("/projects");
        project.replaceChildren(new Option("Select project", ""));
        for (const id of projects) project.add(new Option(id, id));
        project.disabled = projects.length === 0;
        submit.disabled = projects.length === 0;
        if (!projects.length) showError(error, "No projects available.");
    } catch (failure) {
        project.replaceChildren(new Option("Unavailable", ""));
        showError(error, failure.message);
    }
}

if (signup) loadProjects();

form.addEventListener("submit", async event => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    submit.disabled = true;
    showError(error);
    const fields = new FormData(form);
    const body = { user_id: fields.get("user_id").trim(), password: fields.get("password") };
    if (signup) body.project_id = fields.get("project_id");
    try {
        const session = await request(signup ? "/signup" : "/login", { method: "POST", body });
        saveSession(session);
        form.reset();
        location.replace("/ask");
    } catch (failure) {
        form.elements.password.value = "";
        showError(error, failure.message);
        form.elements.password.focus();
    } finally {
        busy = false;
        submit.disabled = false;
    }
});
