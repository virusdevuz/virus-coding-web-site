"use strict";

const PARENT_ORIGIN = "https://coding.virusdev.uz";
const MAX_CODE_BYTES = 50000;
let busy = false;

window.addEventListener("message", async (event) => {
    if (event.origin !== PARENT_ORIGIN) return;
    if (event.source !== window.parent) return;

    const reply = (data) => {
        window.parent.postMessage(data, PARENT_ORIGIN);
    };

    if (event.data?.type === "ping") {
        reply({ type: "pong" });
        return;
    }

    if (!["worker-test", "run"].includes(event.data?.type) || busy) return;

    if (event.data.type === "run") {
        if (typeof event.data.code !== "string" || new TextEncoder().encode(event.data.code).length > MAX_CODE_BYTES) {
            reply({ type: "worker-error", message: "Invalid code or code too large" });
            return;
        }
    }

    const input = event.data.input ?? "";

    if (
        typeof input !== "string" ||
        new TextEncoder().encode(input).length > 8000
    ) {
        reply({type: "worker-error", message: "Invalid stdin"});
        return;
    }

    const language = event.data.language || "javascript";

    if (!["javascript", "python", "sql"].includes(language)) {
        reply({type: "worker-error", message: "Unsupported language"});
        return;
    }

    const fixture = event.data.fixture ?? "";

    if (
        typeof fixture !== "string" ||
        new TextEncoder().encode(fixture).length > 100000
    ) {
        reply({
            type: "worker-error",
            message: "Invalid SQL fixture"
        });
        return;
    }

    busy = true;
    let worker;
    let url;
    let timer;

    function cleanup() {
        clearTimeout(timer);
        if (worker) worker.terminate();
        if (url) URL.revokeObjectURL(url);
        busy = false;
    }

    try {
        const response = await fetch(
            language === "python"
                ? "https://runner.virusdev.uz/workers/python.js"
                 : language === "sql"
                    ? "https://runner.virusdev.uz/workers/sql.js"
                    : "https://runner.virusdev.uz/workers/javascript.js",
            {
                credentials: "omit",
                cache: "no-store",
                redirect: "error",
                signal: AbortSignal.timeout(5000)
            }
        );

        if (!response.ok) throw new Error("Worker load failed");

        const template = await response.text();

        const code = event.data.type === "run"
            ? event.data.code
            : "console.log(10 + 20);";

        const source = language !== "javascript"
            ? template
            : template.replace(
                /\/\* INPUT_DATA \*\/ ""|\/\* USER_CODE \*\//g,
                (marker) => marker === "/* USER_CODE */"
                    ? code
                    : JSON.stringify(input)
            );

        url = URL.createObjectURL(
            new Blob([source], { type: "application/javascript" })
        );

        worker = new Worker(url);

        timer = setTimeout(() => {
            cleanup();
            reply({ type: "worker-error", message: "Timeout" });
        }, language !== "javascript" ? 60000 : 5000);

        worker.onmessage = (e) => {
            if (e.data?.type === "worker-error") {
                cleanup();
                reply({
                    type: "worker-error",
                    message: String(e.data.message).slice(0, 2000)
                });
                return;
            }

            if (language !== "javascript" && e.data?.type === "ready") {
                clearTimeout(timer);

                timer = setTimeout(() => {
                    cleanup();
                    reply({type: "worker-error", message: "Timeout"});
                }, 5000);

                worker.postMessage({
                    type: "run",
                    code,
                    input,
                    fixture
                });
                return;
            }

            if (e.data?.type !== "result") return;

            cleanup();
            reply(e.data);
        };

        worker.onerror = () => {
            cleanup();
            reply({ type: "worker-error", message: "Worker failed" });
        };



    } catch (error) {
        cleanup();
        reply({ type: "worker-error", message: String(error) });
    }
});
