"""Terminal chat with the NovaMart agent."""
from __future__ import annotations

from dotenv import load_dotenv

from novamart.bootstrap import build_support_service
from novamart.config import load_settings


def main() -> None:
    load_dotenv()
    service = build_support_service(load_settings())
    conversation_id = service.start_conversation()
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


if __name__ == "__main__":
    main()
