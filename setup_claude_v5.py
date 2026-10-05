"""Az 'ibkr-local' MCP szervert átállítja az új verzióra (ibkr_mcp_v5.py) a Claude Desktop beállításában.

Használat (ebben a mappában):   python setup_claude_v5.py
Visszaállítás a régire (v4.1):  python setup_claude_v5.py vissza

Csak az 'ibkr-local' bejegyzés fájlútvonalát cseréli, a többi MCP szervert nem érinti, és a régi beállításról
másolatot ment (claude_desktop_config.json.<dátum>.bak). Utána a Claude Desktopot újra kell indítani.
"""
import json
import os
import shutil
import sys
import time

here = os.path.dirname(os.path.abspath(__file__))
back = len(sys.argv) > 1 and sys.argv[1].strip().lower() in ("vissza", "back", "v4", "regi")
target = os.path.join(here, "ibkr_mcp.py" if back else "ibkr_mcp_v5.py")
if not os.path.exists(target):
    sys.exit(f"Nem találom: {target}")
cfg_path = os.path.join(os.environ.get("APPDATA", ""), "Claude", "claude_desktop_config.json")
if not os.path.exists(cfg_path):
    sys.exit(f"Nem találom a Claude Desktop beállítását: {cfg_path}\nFuttasd előbb a setup_claude.py-t.")
with open(cfg_path, encoding="utf-8") as f:
    cfg = json.load(f)
srv = (cfg.get("mcpServers") or {}).get("ibkr-local")
if not srv:
    sys.exit("A beállításban nincs 'ibkr-local' szerver. Futtasd előbb a setup_claude.py-t.")
args = list(srv.get("args") or [])
hit = [k for k, a in enumerate(args) if os.path.basename(str(a)).lower().startswith("ibkr_mcp") and str(a).lower().endswith(".py")]
if not hit:
    sys.exit(f"Az 'ibkr-local' indítási parancsában nem találom az ibkr_mcp*.py fájlt: {args}")
old = args[hit[0]]
if os.path.normcase(os.path.abspath(old)) == os.path.normcase(target):
    print(f"Már ez van beállítva: {target}\nHa a Claude Desktop azóta nem indult újra, indítsd újra.")
    sys.exit(0)
bak = cfg_path + time.strftime(".%Y%m%d-%H%M%S.bak")
shutil.copy2(cfg_path, bak)
args[hit[0]] = target
srv["args"] = args
with open(cfg_path, "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=4, ensure_ascii=False)
print("KÉSZ.")
print(f"  eddig: {old}")
print(f"  most:  {target}")
print(f"  a régi beállítás másolata: {bak}")
print("Most lépj ki teljesen a Claude Desktopból (a tálcaikonnál is: Kilépés), majd indítsd újra.")
