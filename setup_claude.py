import os
import json
import sys

# Megkeressük a Claude rejtett beállítási mappáját
config_dir = os.path.join(os.environ['APPDATA'], 'Claude')
os.makedirs(config_dir, exist_ok=True)
config_path = os.path.join(config_dir, 'claude_desktop_config.json')

# sys.executable megadja a Python pontos, teljes elérési útját a gépeden
python_path = sys.executable
# Automatikusan lekérjük a jelenlegi mappa útvonalát
script_path = os.path.join(os.getcwd(), 'ibkr_mcp.py')

# Létrehozzuk a kapcsolatot a pontos útvonalakkal
config = {
    "mcpServers": {
        "ibkr-local": {
            "command": python_path,
            "args": [script_path]
        }
    }
}

# Elmentjük a fájlt
with open(config_path, 'w', encoding='utf-8') as f:
    json.dump(config, f, indent=4)

print(f"SIKERES BEÁLLÍTÁS!")
print(f"Python útvonal: {python_path}")