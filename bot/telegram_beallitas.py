"""Telegram beállítása a bothoz (egyszer kell futtatni):

    python bot/telegram_beallitas.py

1. A Telegramban a @BotFather-nél hozz létre egy botot (/newbot) - kapsz egy tokent (123456:ABC...).
2. Írj egy tetszőleges üzenetet az új botodnak (különben a chat-azonosító nem olvasható ki).
3. Ez a szkript bekéri a tokent, a getUpdates-ből kiolvassa a chat-azonosítót, küld egy próbaüzenetet, és elmenti
   mindkettőt a bot/telegram.local.json fájlba (ez a .gitignore-ban van; a token soha nem kerül a gitbe).
"""
import getpass
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import telegram  # noqa: E402


def chat_ids(updates: dict) -> list:
    """A getUpdates válaszából a (chat-azonosító, név) párok, a legutóbbi elöl."""
    out = []
    for u in reversed(updates.get("result") or []):
        msg = u.get("message") or u.get("edited_message") or u.get("channel_post") or {}
        ch = msg.get("chat") or {}
        if "id" in ch and ch["id"] not in [c for c, _ in out]:
            name = ch.get("title") or " ".join(x for x in (ch.get("first_name"), ch.get("last_name")) if x) \
                or ch.get("username") or ""
            out.append((ch["id"], name))
    return out


def main() -> int:
    print(__doc__)
    tok = getpass.getpass("Telegram bot token (nem jelenik meg gépelés közben): ").strip()
    if ":" not in tok:
        print("Ez nem tűnik Telegram-tokennek (formátum: 123456:ABC...).")
        return 1
    try:
        upd = telegram.get_updates(tok)
    except Exception as e:
        print(f"A Telegram nem érhető el, vagy a token hibás: {telegram.mask(f'{type(e).__name__}: {e}', tok)}")
        return 1
    ids = chat_ids(upd)
    if not ids:
        print("Nem találok üzenetet: írj most egy üzenetet a botodnak a Telegramban, és futtasd újra ezt a szkriptet.")
        return 1
    chat_id, name = ids[0]
    if len(ids) > 1:
        for k, (c, n) in enumerate(ids, 1):
            print(f"  {k}) {c} {n}")
        ch = input("Melyik chatbe küldjön a bot? [1]: ").strip() or "1"
        chat_id, name = ids[int(ch) - 1]
    tg = telegram.Telegram({"token": tok, "chat_id": str(chat_id)})
    if not tg.send("IBKR paper bot: a Telegram-értesítés beállítva. ✅"):
        print("A próbaüzenet nem ment el - ellenőrizd a tokent.")
        return 1
    telegram.CONFIG.write_text(json.dumps({"token": tok, "chat_id": str(chat_id)}, indent=2), encoding="utf-8")
    print(f"Kész: chat {chat_id} ({name}). Mentve: {telegram.CONFIG} (a .gitignore-ban van).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
