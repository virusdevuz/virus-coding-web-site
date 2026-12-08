(() => {
  "use strict";
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  document.querySelectorAll("[data-vote]").forEach((button) => {
    button.addEventListener("click", async () => {
      if (button.disabled) return;
      button.disabled = true;
      try {
        const body = new URLSearchParams({
          target_type: button.dataset.targetType,
          target_id: button.dataset.targetId,
          value: button.dataset.value,
        });
        const response = await fetch("/community/vote/", {
          method: "POST",
          credentials: "same-origin",
          headers: { "X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest" },
          body,
        });
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.error || "Ovoz berilmadi.");
        const count = document.querySelectorAll(`[data-vote-count="${button.dataset.targetId}"]`);
        count.forEach((el) => (el.textContent = data.count));
        const parent = button.closest(".vote-box") || button.closest(".answer-score");
        parent?.querySelectorAll("[data-vote]").forEach((node) => node.classList.remove("active"));
        if (data.my_vote) button.classList.add("active");
      } catch (error) {
        window.Virus.toast(error.message, "warning");
      } finally {
        button.disabled = false;
      }
    });
  });
})();
