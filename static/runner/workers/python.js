"use strict";

const BASE = "https://runner.virusdev.uz/vendor/pyodide/";
const MAX_OUTPUT = 20000;

let stdout = "";
let stderr = "";

function append(current, text) {
    return current + (String(text) + "\n").slice(
        0, Math.max(0, MAX_OUTPUT - current.length)
    );
}

async function initialize() {
    try {
        importScripts(BASE + "pyodide.js");

        const pyodide = await loadPyodide({
            indexURL: BASE
        });

        pyodide.setStdout({
            batched: text => {
                stdout = append(stdout, text);
            }
        });

        pyodide.setStderr({
            batched: text => {
                stderr = append(stderr, text);
            }
        });

        self.onmessage = async event => {
            if (event.data?.type !== "run") return;

            const started = performance.now();
            let exitCode = 0;

            stdout = "";
            stderr = "";

            try {
                const input = String(event.data.input ?? "");

                const normalized = input.replace(/\r\n/g, "\n");
                const text = normalized && !normalized.endsWith("\n")
                    ? normalized + "\n"
                    : normalized;

                const bytes = new TextEncoder().encode(text);
                let index = 0;

                pyodide.setStdin({
                    stdin: () => index < bytes.length
                        ? bytes[index++]
                        : null
                });

                await pyodide.runPythonAsync(event.data.code);
            } catch (error) {
                exitCode = 1;
                stderr = append(stderr, String(error));
            }

            self.postMessage({
                type: "result",
                stdout: stdout.trimEnd(),
                stderr: stderr.trimEnd(),
                exit_code: exitCode,
                duration_ms: Math.round(
                    performance.now() - started
                )
            });
        };

        self.postMessage({type: "ready"});

    } catch (error) {
        self.postMessage({
            type: "worker-error",
            message: String(error)
        });
    }
}

initialize();
