(() => {
  "use strict";
  const configEl = document.getElementById("chat-config");
  if (!configEl) return;
  const config = JSON.parse(configEl.textContent);
  const messagesEl = document.getElementById("chat-messages");
  const form = document.getElementById("message-form");
  const input = document.getElementById("message-content");
  const replyInput = document.getElementById("reply-to-input");
  const replyPreview = document.getElementById("reply-preview");
  const messageTypeInput = document.getElementById("message-type-input");
  const codeLanguageInput = document.getElementById("code-language-input");
  const codeModeButton = document.getElementById("code-mode-toggle");
  const codeModeBar = document.getElementById("code-mode-bar");
  const codeLanguageSelect = document.getElementById("code-language-select");
  const typingIndicator = document.getElementById("typing-indicator");
  const errorBox = document.getElementById("message-error");
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  let socket = null;
  let socketOpen = false;
  let reconnectAttempts = 0;
  let typingTimer = null;
  let lastTypingSent = 0;

  const initials = (value) => (value || "?").slice(0, 2).toUpperCase();
  const scrollToBottom = () => {
    if (messagesEl) messagesEl.scrollTop = messagesEl.scrollHeight;
  };
  const icon = (name) => {
    const paths = {
      edit: '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.1 2.1 0 0 1 3 3L12 15l-4 1 1-4z"/>',
      trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>',
      reply: '<polyline points="9 17 4 12 9 7"/><path d="M20 18v-2a4 4 0 0 0-4-4H4"/>',
      flag: '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" y1="22" x2="4" y2="15"/>',
    };
    return `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || ""}</svg>`;
  };

  const formatTime = (iso) => {
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "";
    const locale = document.documentElement.lang || "uz";
    try {
      return new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit" }).format(date);
    } catch (error) {
      return new Intl.DateTimeFormat("uz", { hour: "2-digit", minute: "2-digit" }).format(date);
    }
  };

  const renderReactions = (container, reactions) => {
    container.innerHTML = "";
    Object.entries(reactions || {}).forEach(([emoji, count]) => {
      if (!count) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "reaction-pill";
      button.dataset.action = "react";
      button.dataset.emoji = emoji;
      button.textContent = `${emoji} ${count}`;
      container.append(button);
    });
  };

  const buildMessage = (data) => {
    const wrapper = document.createElement("div");
    wrapper.className = `message ${data.sender_uuid === config.userUuid ? "mine" : ""}`;
    wrapper.dataset.messageId = data.id;
    wrapper.dataset.sender = data.sender_uuid || "";
    const avatar = document.createElement("span");
    avatar.className = "avatar sm";
    avatar.textContent = initials(data.sender_username);
    const body = document.createElement("div");
    body.className = "message-body";
    const head = document.createElement("div");
    head.className = "message-head";
    const name = document.createElement("strong");
    name.textContent = data.sender_username || "System";
    const time = document.createElement("span");
    time.textContent = formatTime(data.created_at);
    head.append(name, time);
    if (data.edited) {
      const edited = document.createElement("span");
      edited.textContent = "tahrirlangan";
      head.append(edited);
    }
    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    if (data.reply_to) {
      const quote = document.createElement("div");
      quote.className = "reply-quote";
      const qName = document.createElement("strong");
      qName.textContent = `${data.reply_to.username}: `;
      quote.append(qName, document.createTextNode(data.reply_to.content));
      bubble.append(quote);
    }
    if (data.message_type === "code") {
      const code = document.createElement("div");
      code.className = "chat-code";
      const label = document.createElement("span");
      label.className = "lang-label";
      label.textContent = data.code_language || "code";
      const pre = document.createElement("pre");
      pre.style.cssText = "border:0;padding:0;margin:0;background:none;";
      const codeEl = document.createElement("code");
      codeEl.className = `language-${data.code_language || ""}`;
      codeEl.textContent = data.content || "";
      pre.append(codeEl);
      code.append(label, pre);
      bubble.append(code);
      window.setTimeout(() => {
        try {
          window.hljs?.highlightElement(codeEl);
        } catch {
          /* noop */
        }
      }, 0);
    } else {
      const text = (data.content || "").split("\n");
      text.forEach((line, index) => {
        if (index) bubble.append(document.createElement("br"));
        bubble.append(document.createTextNode(line));
      });
    }
    if (data.is_deleted) {
      bubble.textContent = "[deleted]";
    }
    (data.attachments || []).forEach((attachment) => {
      const link = document.createElement("a");
      link.className = "chat-attachment";
      link.href = attachment.url;
      link.rel = "nofollow";
      link.textContent = `📎 ${attachment.name}`;
      bubble.append(document.createElement("br"), link);
    });
    const reactions = document.createElement("div");
    reactions.className = "message-reactions";
    reactions.dataset.reactions = "true";
    renderReactions(reactions, data.reactions || {});
    const actions = document.createElement("div");
    actions.className = "message-actions";
    ["👍", "❤️", "🔥"].forEach((emoji) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "message-action";
      button.dataset.action = "react";
      button.dataset.emoji = emoji;
      button.title = "Reaction";
      button.textContent = emoji;
      actions.append(button);
    });
    if (data.sender_uuid === config.userUuid) {
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "message-action";
      edit.dataset.action = "edit";
      edit.title = "Edit";
      edit.innerHTML = icon("edit");
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "message-action";
      remove.dataset.action = "delete";
      remove.title = "Delete";
      remove.innerHTML = icon("trash");
      actions.append(edit, remove);
    }
    const reply = document.createElement("button");
    reply.type = "button";
    reply.className = "message-action";
    reply.dataset.action = "reply";
    reply.title = "Reply";
    reply.innerHTML = icon("reply");
    actions.append(reply);
    if (data.sender_uuid !== config.userUuid) {
      const report = document.createElement("button");
      report.type = "button";
      report.className = "message-action";
      report.dataset.action = "report";
      report.title = "Report";
      report.innerHTML = icon("flag");
      actions.append(report);
    }
    body.append(head, bubble, reactions, actions);
    wrapper.append(avatar, body);
    return wrapper;
  };

  const appendMessage = (data) => {
    const placeholder = messagesEl.querySelector(".empty-state");
    if (placeholder) placeholder.remove();
    messagesEl.append(buildMessage(data));
    scrollToBottom();
  };

  const updateMessage = (data) => {
    const node = messagesEl.querySelector(`[data-message-id="${data.id}"]`);
    if (!node) return;
    const replacement = buildMessage(data);
    node.replaceWith(replacement);
  };

  const connect = () => {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    socket = new WebSocket(`${protocol}//${window.location.host}${config.wsUrl}`);
    socket.addEventListener("open", () => {
      socketOpen = true;
      reconnectAttempts = 0;
      if (typingIndicator) typingIndicator.textContent = "";
    });
    socket.addEventListener("message", (event) => {
      let data;
      try {
        data = JSON.parse(event.data);
      } catch {
        return;
      }
      if (data.event === "message") {
        appendMessage(data);
      } else if (data.event === "typing") {
        if (typingIndicator) typingIndicator.textContent = data.is_typing ? `${data.username} yozmoqda…` : "";
      } else if (data.event === "reaction") {
        const node = messagesEl.querySelector(`[data-message-id="${data.message_id}"] [data-reactions]`);
        if (node) renderReactions(node, data.reactions);
      } else if (data.event === "message_updated") {
        updateMessage(data.message);
      } else if (data.event === "message_deleted") {
        const node = messagesEl.querySelector(`[data-message-id="${data.message_id}"] .message-bubble`);
        if (node) node.textContent = "[deleted]";
      } else if (data.event === "error") {
        if (errorBox) errorBox.textContent = data.message;
        window.Virus.toast(data.message, "warning");
      }
    });
    socket.addEventListener("close", () => {
      socketOpen = false;
      reconnectAttempts += 1;
      if (reconnectAttempts < 6) {
        window.setTimeout(connect, Math.min(20000, 1000 * 2 ** reconnectAttempts));
      } else if (typingIndicator) {
        typingIndicator.textContent = "Ulanish uzildi. Sahifani yangilang.";
      }
    });
    socket.addEventListener("error", () => {
      socketOpen = false;
    });
  };

  if (form && input) {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (errorBox) errorBox.textContent = "";
      const content = input.value.trim();
      if (!content) {
        if (errorBox) errorBox.textContent = "Xabar bo‘sh.";
        return;
      }
      const payload = {
        type: "message",
        content,
        message_type: messageTypeInput?.value || "text",
        code_language: codeLanguageInput?.value || "",
        reply_to: replyInput?.value || null,
      };
      if (socketOpen && socket) {
        socket.send(JSON.stringify(payload));
        input.value = "";
        input.style.height = "auto";
        replyInput.value = "";
        replyPreview.hidden = true;
        clearTimeout(typingTimer);
        socket.send(JSON.stringify({ type: "typing", is_typing: false }));
      } else {
        form.submit();
      }
    });
    input.addEventListener("input", () => {
      if (!socketOpen) return;
      const now = Date.now();
      if (now - lastTypingSent > 1200) {
        socket.send(JSON.stringify({ type: "typing", is_typing: input.value.trim().length > 0 }));
        lastTypingSent = now;
      }
      clearTimeout(typingTimer);
      typingTimer = window.setTimeout(() => {
        if (socketOpen) socket.send(JSON.stringify({ type: "typing", is_typing: false }));
      }, 1800);
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        form.requestSubmit();
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && socketOpen) socket.send(JSON.stringify({ type: "read" }));
    });
  }

  if (codeModeButton) {
    codeModeButton.addEventListener("click", () => {
      const codeMode = codeModeBar.hidden;
      codeModeBar.hidden = !codeMode;
      messageTypeInput.value = codeMode ? "code" : "text";
      codeModeButton.classList.toggle("active", codeMode);
      codeLanguageInput.value = codeMode ? codeLanguageSelect?.value || "javascript" : "";
    });
  }
  if (codeLanguageSelect) {
    codeLanguageSelect.addEventListener("change", () => {
      codeLanguageInput.value = codeLanguageSelect.value;
    });
  }

  const fetchAction = async (url, payload = {}) => {
    const response = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest" },
      body: JSON.stringify(payload),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.ok) throw new Error(data.error || "Amalni bajarib bo‘lmadi.");
    return data;
  };

  messagesEl?.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const messageNode = button.closest("[data-message-id]");
    if (!messageNode) return;
    const messageId = messageNode.dataset.messageId;
    const action = button.dataset.action;
    if (action === "reply") {
      replyInput.value = messageId;
      const text = messageNode.querySelector(".message-bubble")?.textContent?.trim().slice(0, 100) || "";
      replyPreview.textContent = `↩ ${text}`;
      replyPreview.hidden = false;
      input?.focus();
      return;
    }
    if (action === "react") {
      try {
        await fetchAction(config.reactUrlTemplate.replace("{id}", messageId), { emoji: button.dataset.emoji });
      } catch (error) {
        window.Virus.toast(error.message, "error");
      }
      return;
    }
    if (action === "edit") {
      const current = messageNode.querySelector(".message-bubble")?.textContent?.trim() || "";
      const next = await window.Virus.prompt("Xabarni tahrirlash", current);
      if (!next) return;
      try {
        await fetchAction(config.editUrlTemplate.replace("{id}", messageId), { content: next });
      } catch (error) {
        window.Virus.toast(error.message, "error");
      }
      return;
    }
    if (action === "delete") {
      const ok = await window.Virus.confirm("Xabarni o‘chirish", "Xabar barcha foydalanuvchilar uchun o‘chirilgan deb belgilanadi.", true);
      if (!ok) return;
      try {
        await fetchAction(config.deleteUrlTemplate.replace("{id}", messageId));
      } catch (error) {
        window.Virus.toast(error.message, "error");
      }
      return;
    }
    if (action === "report") {
      const modal = document.getElementById("report-modal");
      const reportForm = document.getElementById("report-form");
      if (!modal || !reportForm) return;
      reportForm.dataset.messageId = messageId;
      modal.hidden = false;
    }
  });

  const reportModal = document.getElementById("report-modal");
  const reportForm = document.getElementById("report-form");
  reportModal?.querySelectorAll("[data-close-report]").forEach((button) =>
    button.addEventListener("click", () => (reportModal.hidden = true))
  );
  reportModal?.addEventListener("click", (event) => {
    if (event.target === reportModal) reportModal.hidden = true;
  });
  reportForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const messageId = reportForm.dataset.messageId;
    const formData = new FormData(reportForm);
    try {
      const response = await fetch(config.reportUrlTemplate.replace("{id}", messageId), {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest" },
        body: formData,
      });
      if (!response.ok) throw new Error("Report yuborilmadi.");
      reportModal.hidden = true;
      window.Virus.toast("Xabar moderatsiyaga yuborildi.", "success");
    } catch (error) {
      window.Virus.toast(error.message, "error");
    }
  });

  scrollToBottom();
  connect();
})();
