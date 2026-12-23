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

    const isStdinTarget = target =>
        target === 0 ||
        target === "/dev/stdin" ||
        target === "/proc/self/fd/0";

    const stdinFs = Object.freeze({
        readFileSync(target) {
            if (isStdinTarget(target)) return stdin;
            throw new Error(
                `ENOENT: no such file or directory, open '${target}'`
            );
        },
        existsSync(target) {
            return isStdinTarget(target);
        }
    });

    const stdinFsPromises = Object.freeze({
        readFile(target) {
            if (isStdinTarget(target)) return Promise.resolve(stdin);
            return Promise.reject(
                new Error(
                    `ENOENT: no such file or directory, open '${target}'`
                )
            );
        }
    });

    globalThis.require = function require(name) {
        if (name === "fs" || name === "node:fs") return stdinFs;
        if (name === "fs/promises" || name === "node:fs/promises") {
            return stdinFsPromises;
        }
        throw new Error(
            `Cannot find module '${name}' in browser runner`
        );
    };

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
