(() => {
  "use strict";

  const root = document.documentElement;
  const body = document.body;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";

  const getCookie = (name) => {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return decodeURIComponent(parts.pop().split(";").shift());
    return "";
  };

  const fetchJSON = async (url, options = {}) => {
    const response = await fetch(url, {
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken || getCookie("csrftoken"),
        ...(options.headers || {}),
      },
      ...options,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || data.detail || `HTTP ${response.status}`);
    return data;
  };

  /* ------------------------------------------------------------------ Theme */
  const settingStorageKey = "virus-theme";
  const serverTheme = root.dataset.userTheme || "dark";
  let themeSetting = root.dataset.authenticated === "true" ? serverTheme : (localStorage.getItem(settingStorageKey) || root.dataset.themeSetting || "dark");
  const media = window.matchMedia("(prefers-color-scheme: light)");
  const resolveTheme = () => (themeSetting === "system" ? (media.matches ? "light" : "dark") : themeSetting);

  const updateThemeIcon = () => {
    document.querySelectorAll("[data-theme-icon]").forEach((icon) => {
      icon.hidden = icon.dataset.themeIcon !== themeSetting;
    });
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
      const labels = { dark: "Light rejimga o‘tish", light: "System rejimga o‘tish", system: "Dark rejimga o‘tish" };
      button.setAttribute("aria-label", labels[themeSetting] || "Mavzuni almashtirish");
      button.title = labels[themeSetting] || "Mavzu";
    });
  };

  const applyTheme = (next, persist = true) => {
    themeSetting = next;
    const resolved = resolveTheme();
    root.dataset.theme = resolved;
    root.dataset.themeSetting = themeSetting;
    root.style.colorScheme = resolved;
    if (persist) {
      localStorage.setItem(settingStorageKey, themeSetting);
      if (body.dataset.authenticated === "true") {
        fetchJSON("/theme/", { method: "POST", body: JSON.stringify({ theme: themeSetting }) }).catch(() => {});
      }
    }
    updateThemeIcon();
    window.dispatchEvent(new CustomEvent("virus:themechange", { detail: { theme: resolved, setting: themeSetting } }));
  };

  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
      const order = ["dark", "light", "system"];
      const next = order[(order.indexOf(themeSetting) + 1) % order.length];
      applyTheme(next);
    });
  });
  media.addEventListener("change", () => {
    if (themeSetting === "system") applyTheme("system", false);
  });
  applyTheme(themeSetting, false);

  /* ------------------------------------------------------------------ Toasts */
  const stack = document.getElementById("toast-stack");
  const iconFor = (type) => {
    if (type === "success") return "check-circle";
    if (type === "error" || type === "danger") return "alert-triangle";
    if (type === "warning") return "alert-triangle";
    return "info";
  };
  window.Virus = window.Virus || {};
  window.Virus.toast = (message, type = "info", timeout = 6000) => {
    if (!stack) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.setAttribute("role", "status");
    const icon = document.createElement("span");
    icon.className = "toast-icon";
    icon.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${type === "success" ? '<path d="M22 11.1V12a10 10 0 1 1-5.9-9.1"/><polyline points="22 4 12 14 9 11"/>' : type === "error" || type === "danger" || type === "warning" ? '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><line x1="12" y1="9" x2="12" y2="13"/>' : '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>'}</svg>`;
    const text = document.createElement("div");
    const strong = document.createElement("strong");
    strong.textContent = message;
    text.append(strong);
    const close = document.createElement("button");
    close.className = "toast-close";
    close.type = "button";
    close.setAttribute("aria-label", "Yopish");
    close.textContent = "×";
    close.addEventListener("click", () => toast.remove());
    toast.append(icon, text, close);
    stack.append(toast);
    if (timeout) window.setTimeout(() => toast.remove(), timeout);
  };
  window.Virus.fetchJSON = fetchJSON;
  document.querySelectorAll(".toast[data-autohide]").forEach((toast) => {
    const close = toast.querySelector(".toast-close");
    close?.addEventListener("click", () => toast.remove());
    window.setTimeout(() => toast.remove(), 6500);
  });

  /* --------------------------------------------------------------- Modal API */
  window.Virus.openModal = ({ title, description = "", input = null, confirmText = "Tasdiqlash", danger = false }) =>
    new Promise((resolve) => {
      const overlay = document.createElement("div");
      overlay.className = "modal-overlay";
      overlay.innerHTML = "";
      const card = document.createElement("div");
      card.className = "modal-card";
      card.setAttribute("role", "dialog");
      card.setAttribute("aria-modal", "true");
      const heading = document.createElement("h3");
      heading.textContent = title;
      heading.style.marginBottom = ".5rem";
      const copy = document.createElement("p");
      copy.textContent = description;
      copy.style.fontSize = ".82rem";
      const field = input !== null ? document.createElement("input") : null;
      if (field) {
        field.className = "glass-input";
        field.value = input;
        field.style.marginTop = ".5rem";
      }
      const actions = document.createElement("div");
      actions.className = "form-actions";
      const cancel = document.createElement("button");
      cancel.type = "button";
      cancel.className = "btn btn-ghost";
      cancel.textContent = "Bekor qilish";
      const confirm = document.createElement("button");
      confirm.type = "button";
      confirm.className = `btn ${danger ? "btn-danger" : "btn-primary"}`;
      confirm.textContent = confirmText;
      actions.append(cancel, confirm);
      card.append(heading, copy);
      if (field) card.append(field);
      card.append(actions);
      overlay.append(card);
      body.append(overlay);
      const close = (value) => {
        overlay.remove();
        document.removeEventListener("keydown", onKey);
        resolve(value);
      };
      const onKey = (event) => {
        if (event.key === "Escape") close(field ? null : false);
        if (event.key === "Enter" && field) close(field.value.trim() || null);
      };
      cancel.addEventListener("click", () => close(field ? null : false));
      confirm.addEventListener("click", () => close(field ? field.value.trim() : true));
      overlay.addEventListener("click", (event) => {
        if (event.target === overlay) close(field ? null : false);
      });
      document.addEventListener("keydown", onKey);
      (field || confirm).focus();
    });
  window.Virus.confirm = (title, description = "", danger = false) =>
    window.Virus.openModal({ title, description, confirmText: danger ? "O‘chirish" : "Tasdiqlash", danger });
  window.Virus.prompt = (title, value = "", description = "") =>
    window.Virus.openModal({ title, description, input: value, confirmText: "Saqlash" });

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", async (event) => {
      if (form.dataset.confirmed === "true") return;
      event.preventDefault();
      const ok = await window.Virus.confirm("Tasdiqlaysizmi?", form.dataset.confirm, form.dataset.danger === "true");
      if (ok) {
        form.dataset.confirmed = "true";
        form.requestSubmit();
      }
    });
  });

  /* ---------------------------------------------------------------- Search */
  const searchModal = document.getElementById("search-modal");
  const searchInput = searchModal?.querySelector("input[name='q']");
  const closeSearch = () => {
    if (searchModal) searchModal.hidden = true;
    body.style.overflow = "";
  };
  const openSearch = () => {
    if (!searchModal) return;
    searchModal.hidden = false;
    body.style.overflow = "hidden";
    window.setTimeout(() => searchInput?.focus(), 50);
  };
  document.querySelectorAll("[data-open-search]").forEach((el) => el.addEventListener("click", openSearch));
  searchModal?.querySelectorAll("[data-close-search]").forEach((el) => el.addEventListener("click", closeSearch));
  searchModal?.addEventListener("click", (event) => {
    if (event.target === searchModal) closeSearch();
  });
  document.addEventListener("keydown", (event) => {
    const active = document.activeElement;
    const isTyping = active && ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName);
    if (event.key === "/" && !isTyping) {
      event.preventDefault();
      openSearch();
    }
    if (event.key === "Escape" && searchModal && !searchModal.hidden) closeSearch();
  });

  /* --------------------------------------------------------- Language switch */
  document.querySelectorAll("[data-language-switcher]").forEach((select) => {
    select.addEventListener("change", () => select.closest("form")?.submit());
  });

  /* ------------------------------------------------------------- Password UI */
  document.querySelectorAll("[data-password-toggle]").forEach((button) => {
    const wrapper = button.closest(".password-wrap");
    const input = wrapper?.querySelector("input");
    if (!input) return;
    button.addEventListener("click", () => {
      const isPassword = input.type === "password";
      input.type = isPassword ? "text" : "password";
      button.setAttribute("aria-label", isPassword ? "Parolni yashirish" : "Parolni ko‘rsatish");
      button.classList.toggle("is-visible", isPassword);
    });
  });
  document.querySelectorAll("[data-password-strength]").forEach((input) => {
    const container = input.closest(".form-group") || input.parentElement;
    const meter = container?.querySelector(".strength-meter span");
    const label = container?.querySelector(".strength-label");
    const rules = container?.querySelectorAll("[data-password-rule]") || [];
    const form = input.closest("form");
    const usernameInput = form?.querySelector('[name="username"]');
    const emailInput = form?.querySelector('[name="email"]');
    if (!meter) return;
    const ruleState = (value) => {
      const username = (usernameInput?.value || "").trim().toLowerCase();
      const email = (emailInput?.value || "").trim().toLowerCase();
      const emailLocal = email.split("@")[0];
      const password = value.trim().toLowerCase();
      return {
        length: value.length >= 10,
        upper: value.toLowerCase() !== value,
        lower: value.toUpperCase() !== value,
        number: /\p{N}/u.test(value),
        symbol: /[^\p{L}\p{N}\s]/u.test(value),
        not_numeric: value.length > 0 && !/^\p{N}+$/u.test(value),
        not_similar:
          value.length > 0 &&
          (!username || !password.includes(username)) &&
          (!email || !password.includes(email)) &&
          (!emailLocal || !password.includes(emailLocal)),
      };
    };
    const sync = () => {
      const value = input.value;
      const state = ruleState(value);
      rules.forEach((rule) => {
        const met = state[rule.dataset.passwordRule] === true;
        rule.classList.toggle("met", met);
        rule.dataset.met = met ? "true" : "false";
      });
      let score = 0;
      if (state.length) score += 1;
      if (state.upper) score += 1;
      if (state.lower) score += 1;
      if (state.number) score += 1;
      if (state.symbol) score += 1;
      const levels = ["Juda zaif", "Zaif", "O‘rtacha", "Yaxshi", "Kuchli", "Juda kuchli"];
      const colors = ["#ef4444", "#f97316", "#eab308", "#84cc16", "#22c55e", "#22d3ee"];
      meter.style.width = value ? `${Math.max(8, (score / 5) * 100)}%` : "0%";
      meter.style.background = colors[score] || colors[0];
      if (label) label.textContent = value ? levels[score] : "Parol mustahkamligi";
    };
    input.addEventListener("input", sync);
    usernameInput?.addEventListener("input", sync);
    emailInput?.addEventListener("input", sync);
    sync();
  });

  /* ------------------------------------------------------------- Copy buttons */
  document.querySelectorAll("[data-copy]").forEach((button) => {
    button.addEventListener("click", async () => {
      const target = button.dataset.copyTarget ? document.querySelector(button.dataset.copyTarget) : button.closest("pre") || button.parentElement?.querySelector("code");
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent || "");
        window.Virus.toast("Nusxalandi", "success", 2500);
      } catch {
        window.Virus.toast("Nusxalab bo‘lmadi", "error");
      }
    });
  });

  /* ---------------------------------------------------------------- Reveal */
  if (!reduceMotion && "IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => entries.forEach((entry) => entry.isIntersecting && entry.target.classList.add("visible")),
      { threshold: 0.08 }
    );
    document.querySelectorAll(".reveal").forEach((el) => observer.observe(el));
  } else {
    document.querySelectorAll(".reveal").forEach((el) => el.classList.add("visible"));
  }

  /* --------------------------------------------------------------- Particles */
  const canvas = document.getElementById("particles");
  if (canvas && !reduceMotion) {
    const ctx = canvas.getContext("2d");
    let particles = [];
    let frame = 0;
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(window.innerWidth * dpr);
      canvas.height = Math.floor(window.innerHeight * dpr);
      canvas.style.width = `${window.innerWidth}px`;
      canvas.style.height = `${window.innerHeight}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = Math.min(58, Math.floor((window.innerWidth * window.innerHeight) / 28000));
      particles = Array.from({ length: count }, () => ({
        x: Math.random() * window.innerWidth,
        y: Math.random() * window.innerHeight,
        vx: (Math.random() - 0.5) * 0.22,
        vy: (Math.random() - 0.5) * 0.22,
        r: Math.random() * 1.6 + 0.5,
        hue: Math.random() > 0.5 ? "139, 92, 246" : "34, 211, 238",
      }));
    };
    const draw = () => {
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > window.innerWidth) p.vx *= -1;
        if (p.y < 0 || p.y > window.innerHeight) p.vy *= -1;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${p.hue}, .55)`;
        ctx.fill();
        for (let j = i + 1; j < particles.length; j++) {
          const q = particles[j];
          const dx = p.x - q.x;
          const dy = p.y - q.y;
          const dist = Math.sqrt(dx * dx + dy * dy);
          if (dist < 120) {
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(q.x, q.y);
            ctx.strokeStyle = `rgba(139, 92, 246, ${0.07 * (1 - dist / 120)})`;
            ctx.lineWidth = 0.6;
            ctx.stroke();
          }
        }
      }
      frame = requestAnimationFrame(draw);
    };
    resize();
    draw();
    let resizeTimer;
    window.addEventListener("resize", () => {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(resize, 200);
    });
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) {
        cancelAnimationFrame(frame);
      } else {
        frame = requestAnimationFrame(draw);
      }
    });
  }

  /* -------------------------------------------------------- Syntax highlight */
  const highlight = () => {
    if (!window.hljs) return;
    document.querySelectorAll(".markdown-body pre code, .chat-code code, .prose pre code").forEach((block) => {
      if (!block.dataset.highlighted) {
        try {
          window.hljs.highlightElement(block);
        } catch {
          /* noop */
        }
      }
    });
  };
  window.addEventListener("load", highlight);
  document.body.addEventListener("htmx:afterSwap", highlight);

  /* ------------------------------------------------------------ Local times */
  const uiLocale = document.documentElement.lang || "uz";
  const dateFormatter = (() => {
    const options = {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    };
    try {
      return new Intl.DateTimeFormat(uiLocale, options);
    } catch (error) {
      return new Intl.DateTimeFormat("uz", options);
    }
  })();
  document.querySelectorAll("[data-local-time]").forEach((el) => {
    const date = new Date(el.dataset.localTime);
    if (!Number.isNaN(date.getTime())) {
      el.textContent = dateFormatter.format(date);
    }
  });

  document.querySelectorAll("[data-mute-countdown]").forEach((el) => {
    const until = new Date(el.dataset.muteUntil).getTime();
    if (Number.isNaN(until)) return;
    const tick = () => {
      const remaining = Math.max(0, Math.floor((until - Date.now()) / 1000));
      if (remaining <= 0) {
        el.textContent = "0:00";
        window.location.reload();
        return;
      }
      const hours = Math.floor(remaining / 3600);
      const minutes = Math.floor((remaining % 3600) / 60);
      const seconds = remaining % 60;
      el.textContent = hours
        ? `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`
        : `${minutes}:${String(seconds).padStart(2, "0")}`;
    };
    tick();
    window.setInterval(tick, 1000);
  });

  /* ----------------------------------------------------------- Notifications */
  const notificationSocketUrl = body.dataset.notificationsWs;
  if (body.dataset.authenticated === "true" && notificationSocketUrl && "WebSocket" in window) {
    let retries = 0;
    let socket;
    const updateBadge = (delta) => {
      document.querySelectorAll("[data-notification-count]").forEach((badge) => {
        const current = Number.parseInt(badge.textContent || "0", 10) || 0;
        const next = Math.max(0, current + delta);
        badge.textContent = String(next);
        badge.hidden = next === 0;
      });
    };
    const connectNotifications = () => {
      const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      socket = new WebSocket(`${protocol}//${window.location.host}${notificationSocketUrl}`);
      socket.addEventListener("open", () => {
        retries = 0;
      });
      socket.addEventListener("message", (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.event === "notification") {
            updateBadge(1);
            window.Virus.toast(data.title || "Yangi bildirishnoma", "info", 7000);
          }
        } catch {
          /* noop */
        }
      });
      socket.addEventListener("close", () => {
        retries += 1;
        window.setTimeout(connectNotifications, Math.min(30000, 1000 * 2 ** retries));
      });
    };
    connectNotifications();
  }

  /* --------------------------------------------------------------- Presence */
  const presenceSocketUrl = body.dataset.presenceWs;
  if (presenceSocketUrl && "WebSocket" in window) {
    const guestStorageKey = "virus-presence-guest";
    const makeGuestId = () => {
      try {
        const bytes = new Uint8Array(16);
        window.crypto.getRandomValues(bytes);
        return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");
      } catch {
        return `${Date.now().toString(16)}${Math.random().toString(16).slice(2, 18)}`.slice(0, 32);
      }
    };
    let guestId = "";
    try {
      guestId = localStorage.getItem(guestStorageKey) || "";
    } catch {
      guestId = "";
    }
    if (!/^[a-f0-9]{16,64}$/.test(guestId)) {
      guestId = makeGuestId();
      try {
        localStorage.setItem(guestStorageKey, guestId);
      } catch {
        /* private mode */
      }
    }

    let presenceSocket = null;
    let presenceRetries = 0;
    let heartbeatTimer = null;
    const sendHeartbeat = () => {
      if (presenceSocket?.readyState === WebSocket.OPEN) {
        presenceSocket.send(JSON.stringify({ type: "heartbeat" }));
      }
    };
    const connectPresence = () => {
      const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      const query = body.dataset.authenticated === "true" ? "" : `?guest_id=${encodeURIComponent(guestId)}`;
      presenceSocket = new WebSocket(`${protocol}//${window.location.host}${presenceSocketUrl}${query}`);
      presenceSocket.addEventListener("open", () => {
        presenceRetries = 0;
        window.clearInterval(heartbeatTimer);
        sendHeartbeat();
        heartbeatTimer = window.setInterval(sendHeartbeat, 10000);
      });
      presenceSocket.addEventListener("close", () => {
        window.clearInterval(heartbeatTimer);
        heartbeatTimer = null;
        presenceRetries += 1;
        window.setTimeout(connectPresence, Math.min(30000, 1000 * 2 ** presenceRetries));
      });
    };
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) sendHeartbeat();
    });
    window.addEventListener("online", () => {
      if (!presenceSocket || presenceSocket.readyState > WebSocket.OPEN) connectPresence();
    });
    window.addEventListener("pagehide", () => {
      window.clearInterval(heartbeatTimer);
      heartbeatTimer = null;
      presenceSocket?.close();
    });
    connectPresence();
  }

  /* --------------------------------------------------------------- HTMX UX */
  document.body.addEventListener("htmx:responseError", (event) => {
    window.Virus.toast(`Xatolik: ${event.detail.xhr.status}`, "error");
  });
  document.body.addEventListener("htmx:sendError", () => {
    window.Virus.toast("Server bilan aloqa uzildi.", "error");
  });

  /* --------------------------------------------------------------- Textareas */
  document.querySelectorAll("[data-autogrow]").forEach((textarea) => {
    const grow = () => {
      textarea.style.height = "auto";
      textarea.style.height = `${Math.min(140, textarea.scrollHeight)}px`;
    };
    textarea.addEventListener("input", grow);
    grow();
  });

  /* ------------------------------------------------------------------- PWA */
  const offlineLessonButton = document.querySelector("[data-offline-lesson]");
  offlineLessonButton?.addEventListener("click", () => {
    const article = document.querySelector(".lesson-content");
    if (!article) return;
    const clone = article.cloneNode(true);
    clone.querySelectorAll("form, script, button, input, textarea, select, details").forEach((node) => node.remove());
    try {
      localStorage.setItem(
        "virus-offline-lesson",
        JSON.stringify({
          title: offlineLessonButton.dataset.offlineTitle || document.title,
          url: offlineLessonButton.dataset.offlineUrl || location.pathname,
          html: clone.innerHTML,
          savedAt: new Date().toISOString(),
        }),
      );
      window.Virus?.toast("Dars offline saqlandi.", "success");
    } catch {
      window.Virus?.toast("Offline saqlash imkoni yo‘q.", "warning");
    }
  });
  const installButton = document.querySelector("[data-install-app]");
  let installPrompt = null;
  const trackPwa = (eventName) => {
    const token = document.querySelector('meta[name="csrf-token"]')?.content;
    if (!token) return;
    fetch("/api/analytics/pwa/", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": token },
      body: JSON.stringify({ event: eventName }),
      credentials: "same-origin",
      keepalive: true,
    }).catch(() => {});
  };
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    installPrompt = event;
    if (installButton) installButton.hidden = false;
    try {
      if (!sessionStorage.getItem("virus-pwa-prompt-tracked")) {
        sessionStorage.setItem("virus-pwa-prompt-tracked", "1");
        trackPwa("prompt");
      }
    } catch {
      /* storage can be disabled */
    }
  });
  installButton?.addEventListener("click", async () => {
    if (!installPrompt) return;
    installPrompt.prompt();
    try {
      const choice = await installPrompt.userChoice;
      trackPwa(choice?.outcome === "accepted" ? "installed" : "dismissed");
    } catch {
      /* noop */
    }
    installPrompt = null;
    installButton.hidden = true;
  });
  window.addEventListener("appinstalled", () => {
    if (installButton) installButton.hidden = true;
    trackPwa("installed");
  });
  if ("serviceWorker" in navigator && (location.protocol === "https:" || ["localhost", "127.0.0.1"].includes(location.hostname))) {
    let refreshing = false;
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (refreshing) return;
      refreshing = true;
      window.location.reload();
    });
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/service-worker.js", { scope: "/" }).then((registration) => {
        registration.addEventListener("updatefound", () => {
          const worker = registration.installing;
          if (!worker) return;
          worker.addEventListener("statechange", () => {
            if (worker.state === "installed" && navigator.serviceWorker.controller) {
              worker.postMessage({ type: "SKIP_WAITING" });
            }
          });
        });
      }).catch(() => {});
    });
  }
  document.querySelectorAll('a[href*="/auth/logout/"], form[action*="/auth/logout/"]').forEach((element) => {
    element.addEventListener("click", () => {
      navigator.serviceWorker?.controller?.postMessage({ type: "CLEAR_PRIVATE_CACHES" });
    });
    if (element.tagName === "FORM") {
      element.addEventListener("submit", () => {
        navigator.serviceWorker?.controller?.postMessage({ type: "CLEAR_PRIVATE_CACHES" });
      });
    }
  });
})();
