"""Telegram-értesítés a bothoz. A token és a chat-azonosító a bot/telegram.local.json fájlban van (a .gitignore-ban);
a token soha nem kerül naplóba vagy hibaüzenetbe (mask)."""
import json
import logging
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "telegram.local.json"
API = "https://api.telegram.org"
MAX_LEN = 4000                    # a Telegram-üzenet felső korlátja 4096 karakter
log = logging.getLogger("ibkr_bot")


def load_config(path: Path = CONFIG) -> Optional[dict]:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not d.get("token") or not d.get("chat_id"):
        return None
    return {"token": str(d["token"]).strip(), "chat_id": str(d["chat_id"]).strip()}


def mask(text: str, token: Optional[str]) -> str:
    """A token (és a bot-azonosító utáni titkos rész) kitakarása bármilyen szövegből."""
    s = str(text)
    if token:
        s = s.replace(token, "***")
        if ":" in token:
            s = s.replace(token.split(":", 1)[1], "***")
    return s


def split(text: str, n: int = MAX_LEN):
    """Hosszú üzenet darabolása sorhatáron."""
    out, cur = [], ""
    for line in str(text).splitlines():
        while len(line) > n:
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:n])
            line = line[n:]
        if len(cur) + len(line) + 1 > n:
            out.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        out.append(cur)
    return out or [""]


def _post(token: str, method: str, data: dict, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(f"{API}/bot{token}/{method}", data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def get_updates(token: str, timeout: float = 15.0) -> dict:
    with urllib.request.urlopen(f"{API}/bot{token}/getUpdates", timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


class Telegram:
    """send(): sosem dob kivételt (az értesítés hibája ne állítsa le a kereskedést); False, ha nem ment el."""

    def __init__(self, cfg: Optional[dict] = None, sender=None):
        self.cfg = cfg if cfg is not None else load_config()
        self.sender = sender or _post
        self.sent = []                    # a tesztekhez és a naplóhoz: az elküldött szövegek

    @property
    def ok(self) -> bool:
        return bool(self.cfg)

    def send(self, text: str) -> bool:
        self.sent.append(text)
        if not self.cfg:
            log.warning("Telegram nincs beállítva (bot/telegram.local.json) - az üzenet csak a naplóba kerül")
            return False
        tok = self.cfg["token"]
        okall = True
        for part in split(text):
            try:
                r = self.sender(tok, "sendMessage", {"chat_id": self.cfg["chat_id"], "text": part,
                                                     "disable_web_page_preview": "true"})
                if not r.get("ok", False):
                    okall = False
                    log.warning("Telegram-hiba: %s", mask(r.get("description", r), tok))
            except Exception as e:
                okall = False
                log.warning("Telegram-küldés sikertelen: %s", mask(f"{type(e).__name__}: {e}", tok))
        return okall
