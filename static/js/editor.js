(() => {
  "use strict";
  const configEl = document.getElementById("editor-config");
  if (!configEl) return;
  const config = JSON.parse(configEl.textContent);
  const shell = document.getElementById("editor-shell");
  const container = document.getElementById("monaco-editor");
  const fallback = document.getElementById("code-fallback");
  const output = document.getElementById("console-output");
  const testPanel = document.getElementById("test-results");
  const meta = document.getElementById("execution-meta");
  const tabBar = document.getElementById("editor-tabs");
  const addTabButton = document.getElementById("add-tab");
  const runButton = document.getElementById("run-btn");
  const submitButton = document.getElementById("submit-btn");
  const resetButton = document.getElementById("reset-btn");
  const formatButton = document.getElementById("format-btn");
  const previewButton = document.getElementById("preview-btn");
  const fullscreenButton = document.getElementById("fullscreen-btn");
  const clearButton = document.getElementById("clear-console");
  const languageSelect = document.getElementById("language-select");
  const languageBadge = document.getElementById("editor-language-badge");
  const autosaveStatus = document.getElementById("autosave-status");
  const stdinInput = document.getElementById("stdin-input");
  const previewFrame = document.getElementById("preview-frame");
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const extensions = { javascript: "js", python: "py", sql: "sql", html: "html", css: "css" };
  const starterFor = (language) => config.starters?.[language] || "";
  const browserJsCompat = `(function () {
    if (typeof globalThis.require === "function") return;
    const stdinText = typeof stdin === "string" ? stdin : "";
    const isStdinTarget = (target) => target === 0 || target === "/dev/stdin" || target === "/proc/self/fd/0";
    const fsModule = {
      readFileSync(target) {
        if (isStdinTarget(target)) return stdinText;
        throw new Error("ENOENT: no such file or directory, open '" + target + "'");
      },
      existsSync(target) {
        return isStdinTarget(target);
      }
    };
    const fsPromises = {
      readFile(target) {
        if (isStdinTarget(target)) return Promise.resolve(stdinText);
        return Promise.reject(new Error("ENOENT: no such file or directory, open '" + target + "'"));
      }
    };
    globalThis.require = function require(name) {
      if (name === "fs" || name === "node:fs") return fsModule;
      if (name === "fs/promises" || name === "node:fs/promises") return fsPromises;
      throw new Error("Cannot find module '" + name + "' in browser runner");
    };
  })();\n`;
  const storageKey = `virus-editor:${config.mode}:${config.taskId || "playground"}:${document.body.dataset.userUuid || "guest"}`;
  let editor = null;
  let monaco = null;
  let usingFallback = false;
  let saveTimer = null;
  let activeTabId = null;
  let tabs = [];

  const safeStorage = {
    get() {
      try {
        return JSON.parse(localStorage.getItem(storageKey) || "null");
      } catch {
        return null;
      }
    },
    set(value) {
      try {
        localStorage.setItem(storageKey, JSON.stringify(value));
      } catch {
        /* noop */
      }
    },
  };

  const currentTab = () => tabs.find((tab) => tab.id === activeTabId) || tabs[0];
  const codeOf = (tab) => {
    if (!tab) return "";
    if (editor && editor.getModel() && tab.id === activeTabId) return editor.getValue();
    if (usingFallback && tab.id === activeTabId) return fallback.value;
    return tab.code || "";
  };
  const syncActiveCode = () => {
    const tab = currentTab();
    if (!tab) return;
    if (editor) tab.code = editor.getValue();
    else if (usingFallback) tab.code = fallback.value;
  };
  const saveState = () => {
    syncActiveCode();
    safeStorage.set({ tabs, activeTabId });
    autosaveStatus.textContent = "Saqlandi ✓";
    window.setTimeout(() => {
      autosaveStatus.textContent = "Autosave yoqilgan";
    }, 1400);
  };
  const debounceSave = () => {
    window.clearTimeout(saveTimer);
    saveTimer = window.setTimeout(saveState, 500);
    autosaveStatus.textContent = "Saqlanmoqda…";
  };

  const buildDefaultTabs = () => {
    if (config.mode === "task") {
      return [{ id: "main", name: `main.${extensions[config.language] || "txt"}`, language: config.language, code: config.starter || "" }];
    }
    return [
      { id: "javascript", name: "main.js", language: "javascript", code: starterFor("javascript") },
      { id: "python", name: "main.py", language: "python", code: starterFor("python") },
      { id: "sql", name: "query.sql", language: "sql", code: starterFor("sql") },
      { id: "html", name: "preview.html", language: "html", code: starterFor("html") },
      { id: "css", name: "styles.css", language: "css", code: starterFor("css") },
    ];
  };

  const savedState = safeStorage.get();
  if (savedState && Array.isArray(savedState.tabs) && savedState.tabs.length) {
    tabs = savedState.tabs.filter((tab) => tab && tab.id && tab.language);
    activeTabId = tabs.some((tab) => tab.id === savedState.activeTabId) ? savedState.activeTabId : tabs[0].id;
  }
  if (!tabs.length) {
    tabs = buildDefaultTabs();
    activeTabId = tabs[0].id;
  }

  const setLanguageUi = () => {
    const tab = currentTab();
    if (!tab) return;
    if (languageBadge) languageBadge.textContent = tab.language.charAt(0).toUpperCase() + tab.language.slice(1);
    if (languageSelect) languageSelect.value = tab.language;
  };

  const renderTabs = () => {
    tabBar.querySelectorAll("[data-tab-id]").forEach((node) => node.remove());
    tabs.forEach((tab) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `editor-tab ${tab.id === activeTabId ? "active" : ""}`;
      button.dataset.tabId = tab.id;
      const label = document.createElement("span");
      label.textContent = tab.name;
      button.append(label);
      if (tabs.length > 1) {
        const close = document.createElement("span");
        close.textContent = "×";
        close.style.marginLeft = ".2rem";
        close.setAttribute("aria-label", "Tabni yopish");
        close.addEventListener("click", (event) => {
          event.stopPropagation();
          closeTab(tab.id);
        });
        button.append(close);
      }
      button.addEventListener("click", () => activateTab(tab.id));
      tabBar.insertBefore(button, addTabButton);
    });
    if (addTabButton) {
      tabBar.append(addTabButton);
    } else {
      tabBar.append(addTabButton);
    }
  };

  const activateTab = (id) => {
    if (id === activeTabId) return;
    syncActiveCode();
    activeTabId = id;
    const tab = currentTab();
    if (editor && tab) {
      const model = editor.getModel();
      if (model) {
        monaco.editor.setModelLanguage(model, tab.language);
      }
      editor.setValue(tab.code || "");
    }
    if (fallback) fallback.value = tab?.code || "";
    renderTabs();
    setLanguageUi();
    saveState();
  };

  const closeTab = (id) => {
    if (tabs.length <= 1) return;
    tabs = tabs.filter((tab) => tab.id !== id);
    if (activeTabId === id) activeTabId = tabs[0].id;
    const tab = currentTab();
    if (editor && tab) {
      if (editor.getModel()) monaco.editor.setModelLanguage(editor.getModel(), tab.language);
      editor.setValue(tab.code || "");
    }
    if (fallback) fallback.value = tab?.code || "";
    renderTabs();
    setLanguageUi();
    saveState();
  };

  const addTab = () => {
    syncActiveCode();
    const active = currentTab();
    const language = active?.language || config.language;
    const number = tabs.filter((tab) => tab.id.startsWith("scratch")).length + 1;
    const tab = {
      id: `scratch-${Date.now()}`,
      name: `scratch-${number}.${extensions[language] || "txt"}`,
      language,
      code: "",
    };
    tabs.push(tab);
    activeTabId = tab.id;
    if (editor && editor.getModel()) monaco.editor.setModelLanguage(editor.getModel(), tab.language);
    if (editor) editor.setValue("");
    if (fallback) fallback.value = "";
    renderTabs();
    setLanguageUi();
    saveState();
  };

  if (addTabButton) addTabButton.addEventListener("click", addTab);
  if (languageSelect) {
    languageSelect.addEventListener("change", () => {
      const language = languageSelect.value;
      const existing = tabs.find((tab) => tab.language === language);
      if (existing) {
        activateTab(existing.id);
        return;
      }
      syncActiveCode();
      const tab = { id: `lang-${language}`, name: `main.${extensions[language] || "txt"}`, language, code: starterFor(language) };
      tabs.push(tab);
      activeTabId = tab.id;
      if (editor && editor.getModel()) monaco.editor.setModelLanguage(editor.getModel(), language);
      if (editor) editor.setValue(tab.code);
      if (fallback) fallback.value = tab.code;
      renderTabs();
      setLanguageUi();
      saveState();
    });
  }

  renderTabs();
  setLanguageUi();

  /* --------------------------------------------------------------- Monaco */
  const setTheme = () => {
    if (!monaco) return;
    const theme = document.documentElement.dataset.theme === "light" ? "virus-light" : "virus-dark";
    monaco.editor.setTheme(theme);
  };

  const initEditor = () => {
    if (!window.require) {
      useFallback();
      return;
    }
    try {
      window.MonacoEnvironment = {
        getWorkerUrl(moduleId, label) {
          const base = "https://cdn.jsdelivr.net/npm/monaco-editor@0.52.2/min/";
          const worker = `${base}vs/base/worker/workerMain.js`;
          const proxy = `self.MonacoEnvironment = { baseUrl: '${base}' }; importScripts('${worker}');`;
          return URL.createObjectURL(new Blob([proxy], { type: "text/javascript" }));
        },
      };
      window.require.config({ paths: { vs: "https://cdn.jsdelivr.net/npm/monaco-editor@0.52.2/min/vs" } });
      window.require(["vs/editor/editor.main"], () => {
        monaco = window.monaco;
        monaco.editor.defineTheme("virus-dark", {
          base: "vs-dark",
          inherit: true,
          rules: [],
          colors: {
            "editor.background": "#060a17",
            "editor.lineHighlightBackground": "#0d1428",
            "editorLineNumber.foreground": "#475569",
            "editorCursor.foreground": "#22d3ee",
            "editor.selectionBackground": "#8b5cf64d",
            "editorIndentGuide.background1": "#1e293b",
          },
        });
        monaco.editor.defineTheme("virus-light", {
          base: "vs",
          inherit: true,
          rules: [],
          colors: {
            "editor.background": "#f8faff",
            "editor.lineHighlightBackground": "#eef2ff",
            "editorCursor.foreground": "#6d28d9",
            "editor.selectionBackground": "#8b5cf633",
          },
        });
        const tab = currentTab();
        editor = monaco.editor.create(container, {
          value: tab?.code || "",
          language: tab?.language || config.language,
          theme: document.documentElement.dataset.theme === "light" ? "virus-light" : "virus-dark",
          automaticLayout: true,
          minimap: { enabled: false },
          fontFamily: "JetBrains Mono, Consolas, monospace",
          fontSize: 13,
          lineHeight: 22,
          padding: { top: 14 },
          scrollBeyondLastLine: false,
          smoothScrolling: true,
          cursorBlinking: "smooth",
          tabSize: 2,
          wordWrap: "on",
          roundedSelection: true,
          renderWhitespace: "selection",
        });
        editor.onDidChangeModelContent(debounceSave);
        editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => runCode());
        fallback.hidden = true;
        try {
          editor.getAction("editor.action.formatDocument")?.run();
        } catch {
          /* noop */
        }
      });
    } catch {
      useFallback();
    }
  };

  const useFallback = () => {
    if (usingFallback) return;
    usingFallback = true;
    container.hidden = true;
    fallback.hidden = false;
    fallback.value = currentTab()?.code || "";
    fallback.addEventListener("input", debounceSave);
    fallback.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        runCode();
      }
    });
  };

  const timer = window.setTimeout(() => {
    if (!monaco) useFallback();
  }, 9000);
  initEditor();
  window.setTimeout(() => {
    if (monaco) window.clearTimeout(timer);
  }, 9000);
  window.addEventListener("virus:themechange", setTheme);

  /* ------------------------------------------------------------------ Output */
  const clearOutput = () => {
    output.textContent = "";
  };
  const line = (text, className = "") => {
    const span = document.createElement("span");
    if (className) span.className = className;
    span.textContent = text.endsWith("\n") ? text : `${text}\n`;
    output.append(span);
  };
  const writeResult = (result) => {
    clearOutput();
    if (result.stdout) line(result.stdout);
    if (result.stderr) line(result.stderr, "err");
    if (!result.stdout && !result.stderr) line("(no output)", "muted");
    if (result.visible_test_passed === true) line("\n✓ Namuna test o‘tdi", "ok");
    else if (result.visible_test_passed === false) line("\n✗ Namuna test natijasi mos emas", "err");
    if (result.timed_out) line("\n⏱ Vaqt limiti oshib ketdi", "err");
    meta.textContent = `${result.duration_ms || 0} ms · ${result.memory_kb || 0} KB`;
  };

  const setBusy = (busy, button = runButton) => {
    if (!button) return;
    button.disabled = busy;
    if (busy) {
      button.dataset.original = button.innerHTML;
      button.innerHTML = '<span class="spinner" style="width:14px;height:14px;"></span>';
    } else if (button.dataset.original) {
      button.innerHTML = button.dataset.original;
      delete button.dataset.original;
    }
  };

  const getCode = () => {
    if (editor) return editor.getValue();
    return fallback.value;
  };

  const previewNonce = () => {
    // The srcdoc iframe inherits the parent CSP, so inline preview scripts must
    // carry the same per-request nonce as the page shell.
    return document.querySelector("script[nonce]")?.nonce || "";
  };

  const authorizeInlineScripts = (html, nonce) => {
    if (!nonce) return html;
    return html.replace(/<script\b([^>]*)>/gi, (match, attrs) => {
      const cleaned = attrs.replace(/\snonce\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, "");
      return `<script nonce="${nonce}"${cleaned}>`;
    });
  };

  const updatePreview = () => {
    if (!previewFrame) return;
    const tab = currentTab();
    if (!tab) return;
    const nonce = previewNonce();
    let html = "";
    if (tab.language === "html") {
      html = authorizeInlineScripts(tab.code || "", nonce);
    } else if (tab.language === "css") {
      html = `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{font-family:system-ui;margin:0;padding:1rem}${tab.code}</style></head><body><main class="preview"><h1>CSS Preview</h1><p>CSS kodingiz shu yerda qo‘llanadi.</p><button>Boshlash</button></main></body></html>`;
    } else if (tab.language === "javascript") {
      const escaped = (tab.code || "").replace(/<\/script/gi, "<\\/script");
      html = `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{font-family:ui-monospace,monospace;background:#050816;color:#f8fafc;padding:1.2rem}</style></head><body><div id="app"></div><script nonce="${nonce}">${escaped}<\/script></body></html>`;
    } else {
      window.Virus.toast("Preview faqat HTML, CSS yoki JavaScript uchun mavjud.", "warning");
      return;
    }
    previewFrame.hidden = false;
    previewFrame.srcdoc = html;
  };

  /* --------------------------------------------------------------------- Run */

  let browserRunning = false;

  const browserRun = (language, code, input) => new Promise((resolve, reject) => {
    const runnerCode = language === "javascript" ? browserJsCompat + code : code;
    const frame = document.createElement("iframe");
    frame.setAttribute("sandbox", "allow-scripts");
    frame.hidden = true;

    let timer;

    const cleanup = () => {
      clearTimeout(timer);
      window.removeEventListener("message", receive);
      frame.remove();
    };

    const receive = event => {
      if (event.source !== frame.contentWindow) return;
      if (event.origin !== "null") return;

      const data = event.data;

      if (data?.type === "worker-error") {
        cleanup();
        reject(new Error(String(data.message).slice(0, 2000)));
        return;
      }

      if (data?.type !== "result") return;

      if (
        typeof data.stdout !== "string" ||
        typeof data.stderr !== "string" ||
        ![0, 1].includes(data.exit_code) ||
        !Number.isFinite(data.duration_ms) ||
        data.duration_ms < 0
      ) {
        cleanup();
        reject(new Error("Runner natijasi noto'g'ri."));
        return;
      }

      cleanup();

      resolve({
        stdout: data.stdout.slice(0, 20000),
        stderr: data.stderr.slice(0, 20000),
        exit_code: data.exit_code,
        duration_ms: data.duration_ms
      });
    };

    timer = setTimeout(() => {
      cleanup();
      reject(new Error("Timeout"));
    }, 75000);

    window.addEventListener("message", receive);

    frame.onload = () => {
      frame.contentWindow.postMessage({
        type: "run",
        language,
        code: runnerCode,
        input,
        fixture: language === "sql"
          ? (config.sqlFixture || "")
          : ""
      }, "*");
    };

    frame.src = "https://runner.virusdev.uz/sandbox.html?v=sql1";
    document.body.appendChild(frame);
  });

  const normalizeOutput = value =>
    value.replace(/\r\n/g, "\n")
      .trim()
      .split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/)
      .map(line => line.trimEnd())
      .join("\n");

  const matchesOutput = (expected, actual, type) => {
    if (type === "exact") {
      return actual.trimEnd() === expected.trimEnd();
    }
    if (type === "contains") {
      return actual.includes(expected.trim());
    }
    return normalizeOutput(expected) === normalizeOutput(actual);
  };

  const runBrowserTests = async (language, code) => {
    const tests = config.browserTests || [];
    const results = [];

    clearOutput();

    for (const test of tests) {
      line(`Test: ${test.name}`, "muted");

      try {
        const result = await browserRun(
          language, code, test.input
        );

        const passed =
          result.exit_code === 0 &&
          result.stdout.length < 20000 &&
          matchesOutput(
            test.expected,
            result.stdout,
            test.matchType
          );

        results.push({
          name: test.name,
          status: passed ? "passed" : "failed",
          message: passed
            ? "Namuna test o'tdi."
            : "Natija mos emas yoki kodda xatolik bor.",
          duration_ms: result.duration_ms
        });

        line(`Expected: ${test.expected}`);
        line(`Actual: ${result.stdout}`);

        if (result.stderr) {
          line(result.stderr, "err");
        }

      } catch (error) {
        results.push({
          name: test.name,
          status: "error",
          message: error.message,
          duration_ms: 0
        });
      }

      renderTests(results);
    }

    const passed = results.filter(
      test => test.status === "passed"
    ).length;

    meta.textContent =
      `${passed}/${results.length} | Browser practice`;

    line(
      `Namuna testlari: ${passed}/${results.length}`,
      passed === results.length ? "ok" : "err"
    );

    line("Bu sinov XP bermaydi.", "muted");
  };

  const runCode = async () => {
    const tab = currentTab();
    if (!tab || browserRunning) return;

    if (["html", "css"].includes(tab.language)) {
      syncActiveCode();
      updatePreview();
      clearOutput();
      line("Preview yangilandi.", "ok");
      return;
    }

    if (!["python", "javascript", "sql"].includes(tab.language)) {
      clearOutput();
      line("Bu til vaqtincha mavjud emas.", "err");
      return;
    }

    const input = stdinInput?.value || "";

    if (new TextEncoder().encode(input).length > 8000) {
      clearOutput();
      line("stdin hajmi limitdan oshdi.", "err");
      return;
    }

    const code = getCode();

    if (new TextEncoder().encode(code).length > 50000) {
      clearOutput();
      line("Kod hajmi limitdan oshdi.", "err");
      return;
    }

    testPanel.hidden = true;
    browserRunning = true;
    setBusy(true);
    clearOutput();
    line("Working...", "muted");

    try {
      if (
        config.mode === "task" &&
        config.language === tab.language &&
        ["python", "javascript", "sql"].includes(tab.language) &&
        !input &&
        config.browserTests?.length
      ) {
        await runBrowserTests(tab.language, code);
        return;
      }

      const result = await browserRun(tab.language, code, input);

      writeResult(result);

      meta.textContent =
        `${result.duration_ms} ms | Browser | Exit: ${result.exit_code}`;

    } catch (error) {
      clearOutput();
      line(`Xatolik: ${error.message}`, "err");
      meta.textContent = "Browser execution failed";
    } finally {
      browserRunning = false;
      setBusy(false);
    }
  };

  /* ------------------------------------------------------------------ Submit */
  const renderTests = (results) => {
    testPanel.hidden = false;
    testPanel.innerHTML = "";
    results.forEach((test) => {
      const row = document.createElement("div");
      row.className = "test-case";
      const icon = document.createElement("span");
      icon.className = `status-icon ${test.status === "passed" ? "passed" : "failed"}`;
      icon.textContent = test.status === "passed" ? "✓" : "×";
      const name = document.createElement("span");
      name.textContent = test.name;
      const message = document.createElement("small");
      message.textContent = test.message;
      message.style.color = "var(--muted)";
      message.style.fontSize = ".62rem";
      const time = document.createElement("span");
      time.className = "time";
      time.textContent = `${test.duration_ms || 0} ms`;
      row.append(icon, name, message, time);
      testPanel.append(row);
    });
  };

  let taskFinishing = false;

  const showTaskSuccess = (submission) => {
    const overlay = document.createElement("div");
    overlay.className = "editor-success-overlay";
    overlay.setAttribute("role", "status");

    const card = document.createElement("div");
    card.className = "editor-success-card";

    const check = document.createElement("div");
    check.className = "editor-success-check";
    check.textContent = "✓";

    const title = document.createElement("strong");
    title.textContent = config.successTitle || "Vazifa yakunlandi!";

    const message = document.createElement("span");
    message.textContent = config.successMessage || "Barcha testlar o‘tdi. Orqaga qaytilmoqda…";

    card.append(check, title, message);
    overlay.append(card);
    document.body.append(overlay);

    const target = submission.next_url || config.backUrl;
    window.setTimeout(() => {
      if (target) window.location.assign(target);
      else if (window.history.length > 1) window.history.back();
      else window.location.assign("/");
    }, 1500);
  };

  let submitPending = false;

  const submitCode = async () => {
    if (config.mode !== "task" || !config.taskId || taskFinishing || submitPending) return;
    submitPending = true;
    try {
      const confirmed = await window.Virus.confirm(
        "Kodni topshirish",
        "Kodingiz OnlineCompiler.io xizmatiga yuboriladi va 365 kungacha saqlanishi mumkin. Davom etasizmi?"
      );
      if (!confirmed) return;

      setBusy(true, submitButton);
      clearOutput();
      const response = await fetch(config.submitUrl, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        body: JSON.stringify({ task_id: config.taskId, code: getCode(), language: currentTab()?.language }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.ok) throw new Error(data.error || "Topshirilmadi.");
      const submission = data.submission;
      renderTests(submission.results || []);
      if (submission.status === "passed") {
        line(`✓ Barcha ${submission.total} test o‘tdi.`, "ok");
        window.Virus.toast("Barcha testlar o‘tdi! XP hisoblandi.", "success", 3000);
        taskFinishing = true;
        if (submitButton) submitButton.disabled = true;
        showTaskSuccess(submission);
        return;
      } else {
        line(`✗ ${submission.passed}/${submission.total} test o‘tdi.`, "err");
        window.Virus.toast("Ba’zi testlar o‘tmadi. Natijani tahlil qiling.", "warning", 8000);
      }
      if (submission.stdout) line(`\n${submission.stdout}`);
      if (submission.stderr) line(submission.stderr, "err");
      meta.textContent = `${submission.execution_time_ms || 0} ms · ${submission.memory_kb || 0} KB`;
    } catch (error) {
      line(`Xatolik: ${error.message}`, "err");
      window.Virus.toast(error.message, "error");
    } finally {
      submitPending = false;
      setBusy(false, submitButton);
      if (taskFinishing && submitButton) submitButton.disabled = true;
    }
  };

  const resetCode = async () => {
    const tab = currentTab();
    if (!tab) return;
    const ok = await window.Virus.confirm("Kodni tiklash", "Joriy tabdagi o‘zgarishlar boshlang‘ich kod bilan almashtiriladi.", true);
    if (!ok) return;
    const value = config.mode === "task" ? config.starter : starterFor(tab.language);
    if (editor) editor.setValue(value);
    else fallback.value = value;
    tab.code = value;
    saveState();
  };

  const formatCode = async () => {
    try {
      if (editor) await editor.getAction("editor.action.formatDocument")?.run();
    } catch {
      window.Virus.toast("Bu tilda formatter mavjud emas.", "warning");
    }
  };

  runButton?.addEventListener("click", runCode);
  submitButton?.addEventListener("click", submitCode);
  resetButton?.addEventListener("click", resetCode);
  formatButton?.addEventListener("click", formatCode);
  previewButton?.addEventListener("click", updatePreview);
  clearButton?.addEventListener("click", clearOutput);
  fullscreenButton?.addEventListener("click", () => {
    shell.classList.toggle("fullscreen");
    window.setTimeout(() => editor?.layout(), 120);
  });
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && shell.classList.contains("fullscreen")) {
      shell.classList.remove("fullscreen");
      window.setTimeout(() => editor?.layout(), 120);
    }
  });
  saveState();
})();
