// NovaMart UI tweaks (loaded via custom_js in .chainlit/config.toml).
// While a reply is running, Chainlit renders #stop-button (hidden by our CSS) instead of #chat-submit.
// Use that as the "busy" signal: disable the message box so a second message can't be sent.
// Also adds the app title to the top bar.
(function () {
  const BUSY_PLACEHOLDER = "NovaMart is replying…";
  let idlePlaceholder = null;

  function sync() {
    const input = document.getElementById("chat-input");
    if (!input) return;
    const busy = Boolean(document.getElementById("stop-button"));
    if (idlePlaceholder === null && !busy) idlePlaceholder = input.placeholder;
    if (input.disabled !== busy) {
      input.disabled = busy;
      input.placeholder = busy ? BUSY_PLACEHOLDER : (idlePlaceholder || input.placeholder);
      if (!busy) input.focus();
    }
  }

  // App title in the top bar (Chainlit 2 shows the configured name only in the browser tab).
  function ensureTitle() {
    if (document.getElementById("novamart-title")) return;
    const anchor = document.getElementById("new-chat-button");
    if (!anchor || !anchor.parentElement) return;
    const title = document.createElement("span");
    title.id = "novamart-title";
    title.textContent = "NovaMart Support";
    anchor.parentElement.insertBefore(title, anchor.nextSibling);
  }

  function onChange() {
    sync();
    ensureTitle();
  }

  new MutationObserver(onChange).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", onChange);
})();
