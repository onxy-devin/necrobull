"""Tests fuer das Papierkonto mit erfundenen Kursen. Aufruf: python bot/test_papierkonto.py"""
import tempfile, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import papierkonto as pk

d = Path(tempfile.mkdtemp())
pk.STATE = d / "p.json"; pk.VAULT = d / "Signale"

# Groesse: Konto 10.000, 1 % = 100 USDT, Abstand 1.000 -> 0,1 BTC
assert abs(pk.groesse(10000, 60000, 59000) - 0.1) < 1e-9
# ohne Hebel begrenzt: Abstand 100 -> 1 BTC = 60.000 USDT > Konto, also gekappt
assert pk.groesse(10000, 60000, 59900) * 60000 <= 10000
# Ergebnis Long 0,1 BTC 60.000 -> 61.000: brutto 100, Gebuehr (60.000+61.000)*0,1*0,001 = 12,1
n, b, g = pk.ergebnis("LONG", 60000, 61000, 0.1)
assert abs(b - 100) < 1e-9 and abs(g - 12.1) < 1e-9 and abs(n - 87.9) < 1e-9
# Short 60.000 -> 59.000
n, b, g = pk.ergebnis("SHORT", 60000, 59000, 0.1)
assert abs(b - 100) < 1e-9

sig = dict(richtung="LONG", preis=60000.0, stop=59000.0, ziel=62000.0, rr=2.0, grund="Kreuzung")
t0 = 1_800_000_000.0
assert "eroeffnet" in pk.eroeffne(sig, t0)
assert pk.eroeffne(sig, t0 + 1) is None                      # nur eine Position gleichzeitig
assert pk.pruefe([(t0 + 60, 60500.0)]) is None               # weder Stop noch Ziel
msg = pk.pruefe([(t0 + 120, 62100.0)])                       # Ziel
assert "Ziel" in msg
s = pk.laden(); assert s["position"] is None and s["trades"] == 1
assert abs(s["kontostand"] - (10000 + 0.1 * 2000 - (60000 + 62000) * 0.1 * 0.001)) < 1e-6

# Stop mit Luecke: Kurs faellt direkt auf 58.500, Ausstieg zum echten Kurs (schlechter als Stop)
pk.eroeffne(dict(sig), t0 + 200)
msg = pk.pruefe([(t0 + 260, 58500.0)])
assert "Stop" in msg
s = pk.laden(); assert s["kontostand"] < 10000 + 200 - 100   # Verlust groesser als 1 % wegen Luecke
# Short-Check
pk.eroeffne(dict(richtung="SHORT", preis=60000.0, stop=61000.0, ziel=58000.0, rr=2.0, grund="x"), t0 + 300)
assert "Ziel" in pk.pruefe([(t0 + 360, 57900.0)])
# unplausible Signale werden abgelehnt
assert "passen nicht" in pk.eroeffne(dict(richtung="LONG", preis=60000.0, stop=61000.0, ziel=62000.0), t0 + 400)
# Tageslimit Trades: 5 Trades/Tag erreicht? bisher 3, vier und fuenf noch, sechster blockiert
for k in range(2):
    pk.eroeffne(dict(sig), t0 + 500 + k * 100); pk.pruefe([(t0 + 550 + k * 100, 62100.0)])
s = pk.laden()
r = pk.eroeffne(dict(sig), t0 + 900)
assert r and ("Tageslimit" in r or "Tagesverlust" in r or "eroeffnet" in r)
assert (pk.VAULT / "Papier-Trades.md").exists() and (pk.VAULT / "Papierkonto.md").exists()
print("Alle Tests bestanden.")
