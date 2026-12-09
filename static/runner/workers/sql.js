"use strict";

const BASE =
    "https://runner.virusdev.uz/vendor/sqljs/";

const MAX_OUTPUT = 20000;
const MAX_ROWS = 1000;

async function initialize() {
    try {
        importScripts(BASE + "sql-wasm.js");

        const SQL = await initSqlJs({
            locateFile: file => BASE + file
        });

        self.onmessage = event => {
            if (event.data?.type !== "run") return;

            const started = performance.now();
            let db;
            let stmt;
            let stdout = "";
            let stderr = "";
            let exitCode = 0;

            try {
                const code = String(event.data.code).trim();

                if (!/^(SELECT|WITH)\b/i.test(code)) {
                    throw new Error(
                        "Faqat SELECT yoki WITH so'rovlari."
                    );
                }

                if (code.replace(/;+\s*$/, "").includes(";")
                    || code.includes("\0")) {
                    throw new Error(
                        "Bitta SQL so'rovi yuboring."
                    );
                }

                db = new SQL.Database();

                const fixture = String(
                    event.data.fixture ?? ""
                );

                if (fixture) db.run(fixture);

                db.run("PRAGMA query_only = ON");

                stmt = db.prepare(code);

                const rows = [];

                for (let i = 0; i < MAX_ROWS; i++) {
                    if (!stmt.step()) break;

                    const row = stmt.get().map(
                        value => value === null
                            ? "NULL"
                            : String(value)
                    ).join("|");

                    rows.push(row);

                    if (rows.join("\n").length >= MAX_OUTPUT) {
                        break;
                    }
                }

                stdout = rows.join("\n").slice(0, MAX_OUTPUT);

            } catch (error) {
                exitCode = 1;
                stderr = String(error).slice(0, 2000);
            } finally {
                if (stmt) stmt.free();
                if (db) db.close();
            }

            self.postMessage({
                type: "result",
                stdout,
                stderr,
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
