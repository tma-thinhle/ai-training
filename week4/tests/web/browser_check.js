// Run with playwright-cli run-code --filename=week4/tests/web/browser_check.js.
// Serve the app at 127.0.0.1:8014. All JSON APIs are intercepted with dummy data.
async page => {
    const base = "http://127.0.0.1:8014";
    const key = "week4.session";
    const token = "A".repeat(43);
    const checks = [];
    const requests = [];
    let askMode = "answered";
    let releaseAnswer;
    let rejectLogout = false;
    let rejectMe = false;
    const browserErrors = [];
    page.on("pageerror", error => browserErrors.push(error.message));
    const check = (condition, label) => {
        if (!condition) throw new Error(label);
        checks.push(label);
    };
    const session = () => ({
        user_id: "demo", project_ids: ["ALPHA"], access_token: token,
        token_type: "bearer", expires_at: new Date(Date.now() + 21600000).toISOString(),
    });
    const claim = {
        text: "UAT is due December 3. <img src=x onerror=alert(1)>",
        citations: [{ source_id: "S1", doc_id: "REQ-02", title: "UAT plan", document_version: 1,
            start_char: 10, end_char: 50, passage: "UAT sign-off: December 3. <script>alert(1)</script>" }],
    };
    await page.unroute("**/*");
    await page.route("**/*", async route => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.origin !== base) return route.abort();
        if (request.resourceType() === "document" || url.pathname.startsWith("/assets/")) return route.continue();
        requests.push({ path: url.pathname, method: request.method(),
            body: request.postDataJSON(), authorization: request.headers().authorization });
        let status = 200;
        let body;
        if (url.pathname === "/projects") body = ["ALPHA", "BETA"];
        else if (url.pathname === "/signup") {
            if (request.postDataJSON().user_id === "taken") {
                status = 409; body = { detail: "User ID already exists." };
            } else { status = 201; body = session(); }
        } else if (url.pathname === "/login") {
            if (request.postDataJSON().password === "wrong-password") {
                status = 401; body = { detail: "Invalid user ID or password." };
            } else body = session();
        } else if (url.pathname === "/me") {
            status = rejectMe ? 401 : 200;
            body = rejectMe ? { detail: "Invalid or inactive token." } : { user_id: "demo" };
        } else if (url.pathname === "/logout") {
            if (!rejectLogout) return route.fulfill({ status: 204 });
            status = 503; body = { detail: "Authentication service is unavailable." };
        } else if (url.pathname === "/ask") {
            if (askMode === "pending") await new Promise(resolve => { releaseAnswer = resolve; });
            if (askMode === "failure") {
                status = 503; body = { detail: "Question answering is unavailable." };
            } else if (askMode === "unauthorized") {
                status = 401; body = { detail: "Invalid or inactive token." };
            } else if (askMode === "denied") {
                status = 403; body = { detail: "Project access denied." };
            } else {
                body = { project_id: "ALPHA", status: askMode === "pending" ? "answered" : askMode,
                    claims: askMode === "unanswerable" ? [] : askMode === "conflict" ? [claim, { ...claim, text: "Another version says December 5." }] : [claim] };
            }
        } else throw new Error("Unexpected API path");
        await route.fulfill({ status, json: body });
    });

    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(base + "/login");
    await page.evaluate(() => localStorage.clear());
    await page.reload();
    await page.screenshot({ path: "week4/docs/ui-login-desktop.png" });
    await page.getByLabel("User ID", { exact: true }).fill("demo");
    await page.getByLabel("Password", { exact: true }).fill("wrong-password");
    await page.getByRole("button", { name: "Login", exact: true }).click();
    await page.getByRole("alert").waitFor();
    check((await page.getByRole("alert").textContent()).includes("Invalid user ID"), "invalid login shown");
    check(await page.getByLabel("Password", { exact: true }).inputValue() === "", "failed password cleared");

    await page.getByRole("link", { name: "Signup" }).click();
    await page.getByLabel("Project", { exact: true }).selectOption("ALPHA");
    await page.getByLabel("User ID", { exact: true }).fill("taken");
    await page.getByLabel("Password", { exact: true }).fill("public-test-password");
    await page.getByRole("button", { name: "Signup", exact: true }).click();
    await page.getByRole("alert").waitFor();
    check((await page.getByRole("alert").textContent()).includes("already exists"), "duplicate signup shown");
    await page.getByLabel("User ID", { exact: true }).fill("demo");
    await page.getByLabel("Password", { exact: true }).fill("public-test-password");
    await page.getByRole("button", { name: "Signup", exact: true }).click();
    await page.waitForURL(base + "/ask");
    await page.locator("#question").waitFor({ state: "visible" });
    await page.waitForFunction(() => !document.querySelector("#question").disabled);
    const stored = await page.evaluate(key => JSON.parse(localStorage.getItem(key)), key);
    check(stored.access_token === token && !JSON.stringify(stored).includes("password"), "session saved without password");
    check(await page.locator("#current-user").textContent() === "demo", "trusted user displayed");
    check(await page.getByLabel("Project", { exact: true }).inputValue() === "ALPHA", "chosen project displayed");
    check(await page.getByRole("button", { name: "Send", exact: true }).isDisabled(), "blank question disabled");

    askMode = "pending";
    await page.getByLabel("Question", { exact: true }).fill("When is UAT?");
    await page.getByRole("button", { name: "Send", exact: true }).click();
    await page.getByText("Answering…", { exact: true }).waitFor();
    check(await page.getByRole("button", { name: "Send", exact: true }).isDisabled(), "pending send disabled");
    check(await page.getByLabel("Project", { exact: true }).isDisabled(), "pending project switch disabled");
    await page.locator("#ask-form").evaluate(form => form.requestSubmit());
    await page.waitForFunction(() => document.querySelector("#send").disabled);
    check(requests.filter(item => item.path === "/ask").length === 1, "duplicate submit blocked");
    releaseAnswer();
    await page.locator(".claim").first().waitFor();
    const asked = requests.find(item => item.path === "/ask");
    check(asked.authorization === `Bearer ${token}` && JSON.stringify(asked.body) === JSON.stringify({ project_id: "ALPHA", question: "When is UAT?" }), "bearer and standalone payload");
    check(await page.locator(".claim img, .claim script").count() === 0, "model text cannot create HTML");
    await page.locator("summary").first().click();
    check((await page.locator("blockquote").first().textContent()).includes("<script>"), "exact citation passage is plain text");
    check((await page.locator(".source-meta").first().textContent()).includes("REQ-02 · v1 · 10–50"), "citation identity and offsets shown");
    await page.screenshot({ path: "week4/docs/ui-ask-desktop.png" });

    const ask = async (mode, text) => {
        askMode = mode;
        await page.getByLabel("Question", { exact: true }).fill(text);
        await page.getByRole("button", { name: "Send", exact: true }).click();
        if (mode === "unauthorized") await page.waitForURL(base + "/login");
        else await page.waitForFunction(() => !document.querySelector("#question").disabled);
    };
    await ask("unanswerable", "What is unknown?");
    check(await page.getByText("I don’t have enough evidence to answer.", { exact: true }).count() === 1, "abstention distinguished");
    await ask("conflict", "Which date is correct?");
    check(await page.getByText("Conflicting sources", { exact: true }).count() === 1, "conflict distinguished");
    const beforeFailure = requests.filter(item => item.path === "/ask").length;
    await ask("failure", "Unavailable question");
    check((await page.getByRole("alert").textContent()).includes("unavailable"), "service failure shown");
    check(await page.getByLabel("Question", { exact: true }).inputValue() === "Unavailable question", "failed input retained");
    check(requests.filter(item => item.path === "/ask").length === beforeFailure + 1, "no automatic retry");
    await ask("denied", "Other project");
    check((await page.getByRole("alert").textContent()).includes("denied"), "permission denial shown");

    await page.setViewportSize({ width: 375, height: 812 });
    check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "mobile has no horizontal overflow");
    await page.screenshot({ path: "week4/docs/ui-ask-mobile.png" });
    rejectLogout = true;
    await page.getByRole("button", { name: "Logout", exact: true }).click();
    await page.waitForFunction(() => !document.querySelector("#logout").disabled);
    check(await page.evaluate(key => !!localStorage.getItem(key), key), "failed logout retains credential for retry");
    rejectLogout = false;
    await page.getByRole("button", { name: "Logout", exact: true }).click();
    await page.waitForURL(base + "/login");
    check(await page.evaluate(key => localStorage.getItem(key), key) === null, "successful logout clears session");

    // Normal login, revoked-token redirect, expired browser session and no-session guard.
    await page.getByLabel("User ID", { exact: true }).fill("demo");
    await page.getByLabel("Password", { exact: true }).fill("public-test-password");
    await page.getByRole("button", { name: "Login", exact: true }).click();
    await page.waitForURL(base + "/ask");
    await page.waitForFunction(() => !document.querySelector("#question").disabled);
    await ask("unauthorized", "Revoked question");
    await page.waitForURL(base + "/login");
    check(await page.evaluate(key => localStorage.getItem(key), key) === null, "401 clears session and redirects");
    await page.evaluate(({ key, data }) => localStorage.setItem(key, JSON.stringify(data)), {
        key, data: { ...session(), expires_at: new Date(Date.now() - 1000).toISOString() },
    });
    await page.goto(base + "/ask");
    await page.waitForURL(base + "/login");
    check(await page.evaluate(key => localStorage.getItem(key), key) === null, "expired browser session cleared");
    await page.goto(base + "/ask");
    await page.waitForURL(base + "/login");
    check(true, "missing session redirected");
    rejectMe = true;
    await page.evaluate(({ key, data }) => localStorage.setItem(key, JSON.stringify(data)), { key, data: session() });
    await page.goto(base + "/ask");
    await page.waitForURL(base + "/login");
    check(true, "revoked token rejected on page load");
    check(browserErrors.length === 0, "no browser runtime errors");
    return { mode: "mocked", checks, paid_calls: 0 };
}
