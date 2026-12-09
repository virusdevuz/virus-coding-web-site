"use strict";

(() => {
    const MAX_OUTPUT = 20000;
    const send = self.postMessage.bind(self);
    const started = performance.now();
    let stdout = "";
    let stderr = "";

    function append(current, args) {
        const text = args.map(String).join(" ") + "\n";
        return current + text.slice(
            0, Math.max(0, MAX_OUTPUT - current.length)
        );
    }

    const output = Object.freeze({
        log: (...args) => {
            stdout = append(stdout, args);
        },
        info: (...args) => {
            stdout = append(stdout, args);
        },
        error: (...args) => {
            stderr = append(stderr, args);
        },
        warn: (...args) => {
            stderr = append(stderr, args);
        }
    });

    const stdin = /* INPUT_DATA */ "";
    const lines = stdin
        .replace(/\r\n/g, "\n")
        .split("\n");

    if (!stdin || stdin.endsWith("\n")) {
        lines.pop();
    }

    let inputIndex = 0;

    const readline = () =>
        inputIndex < lines.length
            ? lines[inputIndex++]
            : undefined;

    const prompt = () => readline() ?? null;

    async function run() {
        let exitCode = 0;

        try {
            await (async function(console, stdin, readline, prompt) {
                /* USER_CODE */
            })(output, stdin, readline, prompt);
        } catch (error) {
            exitCode = 1;
            stderr = append(stderr, [String(error)]);
        }

        send({
            type: "result",
            stdout: stdout.trimEnd(),
            stderr: stderr.trimEnd(),
            exit_code: exitCode,
            duration_ms: Math.round(
                performance.now() - started
            )
        });
    }

    run();
})();
