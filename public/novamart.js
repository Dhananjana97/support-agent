// NovaMart UI tweaks (loaded via custom_js in .chainlit/config.toml).
// While a reply is running, Chainlit renders #stop-button (hidden by our CSS) instead of #chat-submit.
// Use that as the "busy" signal: disable the message box so a second message can't be sent.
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

  new MutationObserver(sync).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", sync);
})();
