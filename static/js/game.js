(() => {
  "use strict";
  const configEl = document.getElementById("game-config");
  if (!configEl) return;
  const config = JSON.parse(configEl.textContent);
  const stage = document.getElementById("game-stage");
  const resultBox = document.getElementById("game-result");
  const submitButton = document.getElementById("game-submit");
  const resetButton = document.getElementById("game-reset");
  const nextWrap = document.getElementById("game-next-wrap");
  const timerEl = document.getElementById("game-timer");
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const engine = config.engine;
  const challenge = config.challenge || {};
  let answer = null;
  let items = [];
  let pairs = {};
  let submitted = false;
  const startedAt = Date.now();

  if (config.timeLimit && timerEl) {
    const end = Date.now() + config.timeLimit * 1000;
    const tick = () => {
      const remaining = Math.max(0, Math.floor((end - Date.now()) / 1000));
      timerEl.querySelector("span:last-child").textContent = `${String(Math.floor(remaining / 60)).padStart(2, "0")}:${String(remaining % 60).padStart(2, "0")}`;
      if (remaining <= 0) {
        timerEl.classList.add("text-danger");
        submitButton.click();
      } else {
        window.setTimeout(tick, 1000);
      }
    };
    tick();
  }

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  const renderChoice = () => {
    const grid = el("div", "option-grid");
    (challenge.options || []).forEach((option, index) => {
      const button = el("button", "option-button", `${String.fromCharCode(65 + index)}. ${option}`);
      button.type = "button";
      button.addEventListener("click", () => {
        if (submitted) return;
        grid.querySelectorAll(".option-button").forEach((node) => node.classList.remove("selected"));
        button.classList.add("selected");
        answer = { value: option };
      });
      grid.append(button);
    });
    stage.append(grid);
  };

  const renderCode = () => {
    if (challenge.code) {
      const pre = el("pre", "code-block", challenge.code);
      pre.style.marginBottom = "1rem";
      stage.append(pre);
    }
    const grid = el("div", "option-grid");
    (challenge.options || []).forEach((option, index) => {
      const button = el("button", "option-button", `${String.fromCharCode(65 + index)}. ${option}`);
      button.type = "button";
      button.addEventListener("click", () => {
        if (submitted) return;
        grid.querySelectorAll(".option-button").forEach((node) => node.classList.remove("selected"));
        button.classList.add("selected");
        answer = { value: option };
      });
      grid.append(button);
    });
    stage.append(grid);
  };

  const renderFill = () => {
    const wrapper = el("div", "surface-soft");
    wrapper.style.padding = "1rem";
    const formula = el("div");
    formula.style.cssText = "font-family:var(--font-mono);font-size:.85rem;margin-bottom:.7rem;color:var(--text-soft);white-space:pre-wrap;";
    formula.textContent = `${challenge.before || ""} ____________ ${challenge.after || ""}`;
    const input = document.createElement("input");
    input.className = "glass-input";
    input.placeholder = "Javobni kiriting";
    input.autocomplete = "off";
    input.addEventListener("input", () => {
      answer = { value: input.value };
    });
    wrapper.append(formula, input);
    stage.append(wrapper);
    input.focus();
  };

  const renderOrder = () => {
    items = [...(challenge.items || [])];
    const list = el("div", "order-list");
    const draw = () => {
      list.innerHTML = "";
      items.forEach((item, index) => {
        const row = el("div", "order-item");
        const number = el("span", "mono", String(index + 1).padStart(2, "0"));
        number.style.color = "var(--cyan)";
        const label = el("span", "", item);
        const move = el("div", "move-group");
        const up = el("button", "", "↑");
        up.type = "button";
        up.setAttribute("aria-label", "Yuqoriga");
        up.disabled = index === 0;
        up.addEventListener("click", () => {
          [items[index - 1], items[index]] = [items[index], items[index - 1]];
          draw();
        });
        const down = el("button", "", "↓");
        down.type = "button";
        down.setAttribute("aria-label", "Pastga");
        down.disabled = index === items.length - 1;
        down.addEventListener("click", () => {
          [items[index + 1], items[index]] = [items[index], items[index + 1]];
          draw();
        });
        move.append(up, down);
        row.append(number, label, move);
        list.append(row);
      });
      answer = { value: [...items] };
    };
    draw();
    stage.append(list);
  };

  const renderMatch = () => {
    const left = challenge.left || [];
    const right = challenge.right || [];
    pairs = {};
    const grid = el("div", "match-grid");
    const leftCol = el("div", "match-col");
    const rightCol = el("div", "match-col");
    left.forEach((item) => {
      const row = el("div", "match-row");
      row.append(el("span", "match-item", item.text));
      const select = document.createElement("select");
      select.className = "glass-input glass-select";
      select.innerHTML = '<option value="">Tanlang…</option>';
      right.forEach((option) => {
        const node = document.createElement("option");
        node.value = option.id;
        node.textContent = option.text;
        select.append(node);
      });
      select.addEventListener("change", () => {
        pairs[item.id] = select.value;
        answer = { value: { ...pairs } };
      });
      row.append(select);
      leftCol.append(row);
    });
    leftCol.prepend(el("strong", "small-meta", "Chap tomon"));
    rightCol.prepend(el("strong", "small-meta", "O‘ng tomon"));
    right.forEach((item) => rightCol.append(el("div", "match-item", item.text)));
    grid.append(leftCol, rightCol);
    stage.append(grid);
  };

  const render = () => {
    stage.innerHTML = "";
    answer = null;
    submitted = false;
    resultBox.hidden = true;
    nextWrap.style.display = "none";
    submitButton.disabled = false;
    if (engine === "choice") renderChoice();
    else if (engine === "code_pick") renderCode();
    else if (engine === "fill") renderFill();
    else if (engine === "order") renderOrder();
    else if (engine === "match") renderMatch();
    else stage.append(el("p", "text-danger", "Noma’lum o‘yin engine."));
  };

  const renderResult = (result) => {
    submitted = true;
    resultBox.hidden = false;
    resultBox.className = `game-result-box ${result.passed ? "success" : "error"}`;
    resultBox.innerHTML = "";
    const title = el("strong", "", result.passed ? "✓ To‘g‘ri javob!" : result.timed_out ? "⏱ Vaqt tugadi" : "✗ Noto‘g‘ri javob");
    resultBox.append(title);
    if (result.explanation) {
      const explanation = el("p", "", result.explanation);
      explanation.style.fontSize = ".78rem";
      explanation.style.margin = ".35rem 0";
      resultBox.append(explanation);
    }
    if (!result.passed) {
      const hint = el("p", "", "Qayta urinib ko‘ring yoki hintdan foydalaning.");
      hint.style.fontSize = ".7rem";
      hint.style.color = "var(--muted)";
      resultBox.append(hint);
    }
    const score = el("div", "score-breakdown");
    score.append(el("span", "score-pill", `Score: ${result.score}/${result.max_score}`));
    score.append(el("span", "score-pill", `Progress: ${result.progress.completed_levels}/${result.progress.total_levels}`));
    if (result.xp_awarded) score.append(el("span", "score-pill", `+${result.xp_awarded} XP`));
    resultBox.append(score);
    if (result.passed) {
      submitButton.disabled = true;
      stage.querySelectorAll("button, input, select").forEach((node) => (node.disabled = true));
      nextWrap.style.display = "block";
      if (result.game_completed) {
        const done = el("div", "alert success mt-2");
        done.innerHTML = '<strong>O‘yin yakunlandi!</strong> Barcha levellar bajarildi.';
        resultBox.append(done);
        window.Virus.toast(`O‘yin yakunlandi! ${result.xp_awarded ? `+${result.xp_awarded} XP` : ""}`, "success", 9000);
      } else if (result.xp_awarded) {
        window.Virus.toast(`+${result.xp_awarded} XP`, "success", 7000);
      }
    }
    resultBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  submitButton?.addEventListener("click", async () => {
    if (submitted) return;
    if (engine === "order") answer = { value: [...items] };
    if (engine === "match") answer = { value: { ...pairs } };
    if (!answer || (engine !== "order" && engine !== "match" && answer.value === "")) {
      window.Virus.toast("Avval javobni tanlang yoki kiriting.", "warning");
      return;
    }
    submitButton.disabled = true;
    submitButton.dataset.original = submitButton.innerHTML;
    submitButton.innerHTML = '<span class="spinner" style="width:14px;height:14px;"></span>';
    try {
      const response = await fetch(config.submitUrl, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        body: JSON.stringify({ answer, duration_seconds: Math.floor((Date.now() - startedAt) / 1000) }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.ok) throw new Error(data.error || "Natija saqlanmadi.");
      renderResult(data.result);
    } catch (error) {
      window.Virus.toast(error.message, "error");
      submitButton.disabled = false;
    } finally {
      submitButton.innerHTML = submitButton.dataset.original || "Javobni yuborish";
      delete submitButton.dataset.original;
    }
  });

  resetButton?.addEventListener("click", render);
  render();
})();
