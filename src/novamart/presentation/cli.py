"""Terminal chat with the NovaMart agent."""
from __future__ import annotations

import logging
from pathlib import Path

from dotenv import load_dotenv

from novamart.bootstrap import build_support_service
from novamart.config import ROOT, load_settings

LOG_PATH = ROOT / "logs" / "app.log"
STARTUP_ERROR = ("Can't reach NovaMart support right now. Check that you are signed in (az login), "
                 "that .env is set up, and that you are online, then try again.")


def setup_logging(log_path: Path) -> None:
    """Send all logs (including tracebacks) to a file so the customer only ever sees replies."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)


def main() -> int:
    setup_logging(LOG_PATH)
    load_dotenv()
    try:
        service = build_support_service(load_settings())
        conversation_id = service.start_conversation()
    except Exception:
        logging.getLogger(__name__).exception("CLI startup failed")
        print(STARTUP_ERROR)
        return 1
    print(f"NovaMart support (conversation {conversation_id}). Type 'exit' to quit.\n")
    while True:
        try:
            text = input("You: ")
        except (EOFError, KeyboardInterrupt):
            break
        if text.strip().lower() in {"exit", "quit"}:
            break
        result = service.ask(conversation_id, text)
        print(f"\nNovaMart: {result.reply}")
        if result.sources:
            print(f"Sources: {', '.join(result.sources)}")
        if result.escalated:
            print("[Escalated to a NovaMart support specialist]")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
