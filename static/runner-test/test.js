"use strict";

const get = id => document.getElementById(id);
const result = get("result");
const button = get("run");

get("language").onchange = () => {
    get("code").value = {
        sql: "SELECT 25 + 75;",
        python: "print(25 + 75)",
        javascript: "console.log(25 + 75)"
    }[get("language").value];
};

button.onclick = () => {
    button.disabled = true;
    result.textContent = "Working...";

    const frame = document.createElement("iframe");

    frame.setAttribute("sandbox", "allow-scripts");
    frame.hidden = true;

    const cleanup = () => {
        clearTimeout(timer);
        window.removeEventListener("message", receive);
        frame.remove();
        button.disabled = false;
    };

    const receive = event => {
        if (event.source !== frame.contentWindow) return;
        if (event.origin !== "null") return;

        const data = event.data;

        if (data?.type === "worker-error") {
            result.textContent = "ERROR: " + data.message;
            cleanup();
            return;
        }

        if (data?.type !== "result") return;

        result.textContent = [
            "WORKER OK",
            "ORIGIN: " + event.origin,
            "OUTPUT:",
            data.stdout,
            "STDERR: " + data.stderr,
            "EXIT: " + data.exit_code,
            "TIME: " + data.duration_ms + " ms"
        ].join("\n");

        cleanup();
    };

    const timer = setTimeout(() => {
        result.textContent = "TIMEOUT";
        cleanup();
    }, 75000);

    window.addEventListener("message", receive);

    frame.onload = () => {
        frame.contentWindow.postMessage({
            type: "run",
            language: get("language").value,
            code: get("code").value,
            input: get("input").value,
            fixture: get("fixture").value
        }, "*");
    };

    frame.src =
        "https://runner.virusdev.uz/sandbox.html?v=sql1";

    document.body.appendChild(frame);
};
