import asyncio
# Létrehozunk egy háttérfolyamatot a legújabb Python verziókhoz, MIKELŐTT betöltjük az IBKR csomagot:
asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import *

ib = IB()

try:
    print("Próbálok csatlakozni a TWS-hez...")
    # Csatlakozunk a saját gépedhez (127.0.0.1) a papírszámla portján (7497)
    ib.connect('127.0.0.1', 7497, clientId=1)
    
    print("SIKERES CSATLAKOZÁS! A Python látja az IBKR szoftvert.")
    
except Exception as e:
    print(f"Hiba történt: {e}")
    print("Ellenőrizd: Fut a TWS? Papírszámlán vagy? A port be van állítva 7497-re?")
finally:
    # A végén illedelmesen lezárjuk a kapcsolatot
    ib.disconnect()